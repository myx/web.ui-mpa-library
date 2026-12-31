#!/usr/bin/env python3
## build-application.test.py -- builds the example for two hosts, serves what came out with its headers, and opens it in the WebKit of macOS.
## Run by run-tests.py. The first line is PASS or FAIL, then comes a line a case. `BUILD_APPLICATION=<file>` and `PREPARE_APPLICATION=<file>` run the cases on another copy of the build and of its prepare script.

import base64
import functools
import hashlib
import html.parser
import http.server
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading

testFolder = os.path.dirname(os.path.abspath(__file__))
projectFolder = os.path.dirname(testFolder)
webFolder = os.path.dirname(projectFolder)
buildFile = os.environ.get("BUILD_APPLICATION", os.path.join(projectFolder, "build-application.py"))
prepareFile = os.environ.get("PREPARE_APPLICATION", os.path.join(projectFolder, "host/scripts/prepare-application.txt"))
## `*.tmp` is in no repository
workFolder = os.path.join(testFolder, "build-application.tmp")
reportLines = []


def check_equal(actualValue, expectedValue, checkedMatter):
    if actualValue != expectedValue:
        raise AssertionError("%s: expected %r, got %r" % (checkedMatter, expectedValue, actualValue))


## a picture is written and read as text too, with its bytes as they are
def write_text(filePath, fileText):
    os.makedirs(os.path.dirname(filePath), exist_ok=True)
    with open(filePath, "w", encoding="utf-8", errors="surrogateescape", newline="") as writtenFile:
        writtenFile.write(fileText)


def read_text(filePath):
    with open(filePath, encoding="utf-8", errors="surrogateescape", newline="") as readFile:
        return readFile.read()


## the head of a PNG, which says its size
def png_text(pictureWidth, pictureHeight):
    return (b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", pictureWidth, pictureHeight)).decode("utf-8", "surrogateescape")


def hash_of(fileBytes):
    return "sha256-" + base64.b64encode(hashlib.sha256(fileBytes).digest()).decode()


def names_under(folderPath):
    return sorted(os.path.relpath(os.path.join(innerPath, fileName), folderPath) for innerPath, _, fileNames in os.walk(folderPath) for fileName in fileNames)


## A small application of its own, for what the example does not have. Gives the run of its build.
def build_small(caseName, fileTexts={}, settingParts={}, hostParts={}, siteVariables={}):
    smallFolder = os.path.join(workFolder, caseName, "shop")
    shutil.rmtree(os.path.join(workFolder, caseName, "shop"), ignore_errors=True)
    smallTexts = {
        "index.html": '<!doctype html><title>Shop</title><link rel="manifest" href="shop.webmanifest"><link rel="icon" href="i/shop.svg"><script type="module" src="shop.js"></script>',
        "shop.js": 'import { el } from "./lib261/index.js";\nimport "./parts/cart.js";\n',
        "parts/cart.js": 'import { el } from "../lib261/index.js";\n',
        "shop.css": ".logo { background: url(i/shop.svg); }\n",
        "i/shop.svg": "<svg/>", "i/shop-192.png": "png",
        "shop.webmanifest": '{ "id": "/shop/", "icons": [{ "src": "i/shop-192.png" }] }',
        "lib261/index.js": "export const el = 1;\n", "lib261/README.md": "words", "lib262/index.js": "",
        **fileTexts
    }
    for fileName, fileText in smallTexts.items():
        fileText is None or write_text(os.path.join(smallFolder, fileName), fileText)
    write_text(os.path.join(smallFolder, "lib261/library-files.txt"), "".join("%s %s\n" % (hash_of(smallTexts[fileName].encode()), fileName) for fileName in ("lib261/index.js", "lib261/README.md", "lib262/index.js")) if "lib261/library-files.txt" not in fileTexts else fileTexts["lib261/library-files.txt"])
    write_text(os.path.join(smallFolder, "application-build.json"), json.dumps({"name": "shop", "libraries": ["."], "hosts": {"shop.example": hostParts}, **settingParts}))
    shutil.copy(os.path.join(projectFolder, "src/mpa261/mpa-worker.js"), os.path.join(smallFolder, "shop-worker.js"))
    buildRun = subprocess.run([sys.executable, "-B", buildFile, os.path.join(smallFolder, "application-build.json"), os.path.join(workFolder, caseName, "out")], capture_output=True, text=True, env={**os.environ, **siteVariables})
    return buildRun, os.path.join(workFolder, caseName, "out", "shop.example")


def read_files(hostFolder, workerName):
    return json.loads(re.search(r"^const APP_FILES = (.*);$", read_text(os.path.join(hostFolder, "www", workerName)), re.M).group(1))


## the content of each `<meta>` of a page, by its name, as a browser reads it
def read_metas(pageText):
    metaContents = {}
    pageParser = html.parser.HTMLParser()
    pageParser.handle_starttag = lambda tagName, tagParts: tagName == "meta" and metaContents.update({dict(tagParts).get("name"): dict(tagParts).get("content")})
    pageParser.feed(pageText)
    return metaContents


class HostHandler(http.server.SimpleHTTPRequestHandler):
    ## what the policy refused, as the browser tells it
    refusedMatters = []
    hostHeaders = {}
    statusPages = {}

    ## a host shows the page of a status with the headers of that page
    def send_error(self, statusCode, *errorParts):
        if str(int(statusCode)) not in self.statusPages:
            return super().send_error(statusCode, *errorParts)
        self.path = self.statusPages[str(int(statusCode))]
        pageBytes = read_text(self.directory + self.path).encode()
        self.send_response(statusCode)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(pageBytes)))
        self.end_headers()
        self.wfile.write(pageBytes)

    def end_headers(self):
        askedName = self.path.split("?")[0].lstrip("/") or "./"
        fittingNames = [headerName for headerName in self.hostHeaders if askedName == headerName or headerName.endswith("/") and headerName != "./" and askedName.startswith(headerName)]
        for headerName, headerValue in (self.hostHeaders[max(fittingNames, key=len)] if fittingNames else {}).items():
            self.send_header(headerName, headerValue + ("; report-uri /refused" if headerName == "Content-Security-Policy" else ""))
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def do_POST(self):
        refusedReport = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["csp-report"]
        self.refusedMatters.append("%s %s" % (refusedReport.get("effective-directive") or refusedReport.get("violated-directive"), refusedReport.get("blocked-uri")))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *messageParts):
        pass


class HostServer(http.server.ThreadingHTTPServer):
    request_queue_size = 128


def start_server(servedFolder, hostHeaders={}, statusPages={}):
    ownHandler = type("OwnHandler", (HostHandler,), {"hostHeaders": hostHeaders, "refusedMatters": [], "statusPages": statusPages})
    hostServer = HostServer(("127.0.0.1", 0), functools.partial(ownHandler, directory=servedFolder))
    threading.Thread(target=hostServer.serve_forever, daemon=True).start()
    return hostServer.server_port, ownHandler.refusedMatters


## The page of the check stands on the same host. It opens the application in a frame, and takes each file as the worker does.
CHECK_PAGE = """<!doctype html><ul id="testReport"></ul><iframe src="./" width="900" height="700"></iframe><script type="module">
const waitFor = async (isReady) => { for (const lastMoment = Date.now() + 15000 ; Date.now() < lastMoment ;) { if (await isReady()) { return true; } await new Promise((resolve) => setTimeout(resolve, 50)); } return false; };
const pageDocument = () => document.querySelector("iframe").contentDocument;
const tellCase = (isRight, caseText) => { document.getElementById("testReport").insertAdjacentHTML("beforeend", "<li>"); document.getElementById("testReport").lastChild.textContent = `${isRight ? "PASS" : "FAIL"} ${caseText}`; return isRight; };
const appFiles = new Function(`${(await (await fetch("lamps-worker.js")).text()).match(/^const APP_FILES = .*;$/m)[0]} return APP_FILES;`)();
const unfitNames = (await Promise.all(Object.entries(appFiles.files).map(([fileAddress, fileHash]) => fetch(fileAddress, { integrity: fileHash, cache: "reload" }).then((fileAnswer) => fileAnswer.ok ? null : fileAddress, () => fileAddress)))).filter(Boolean);
const areRight = [
	tellCase(unfitNames.length === 0, `each file of the list has its hash ${unfitNames}`),
	tellCase(await waitFor(() => pageDocument()?.querySelector("modal-screen form")), "the application starts and shows its sign-in"),
	tellCase(await waitFor(() => { const formNode = pageDocument()?.querySelector("modal-screen form-commands button"); return formNode && pageDocument().defaultView.getComputedStyle(formNode, "::after").content.length > 4; }), "its words are there")
];
document.documentElement.dataset.testResult = areRight.every(Boolean) ? "pass" : "fail";
</script>"""


## An address that is not there, below folders that are not there either.
STATUS_CHECK_PAGE = """<!doctype html><ul id="testReport"></ul><iframe src="/no/such/address"></iframe><script type="module">
const shownColour = () => { const logoNode = document.querySelector("iframe").contentDocument?.querySelector(".logo"); return logoNode ? getComputedStyle(logoNode).color : "no page"; };
for (const lastMoment = Date.now() + 10000 ; shownColour() !== "rgb(1, 2, 3)" && Date.now() < lastMoment ;) { await new Promise((resolve) => setTimeout(resolve, 50)); }
const isRight = shownColour() === "rgb(1, 2, 3)";
document.getElementById("testReport").innerHTML = "<li></li>";
document.querySelector("li").textContent = `${isRight ? "PASS" : "FAIL"} the page of the status stands in its style, ${shownColour()}`;
document.documentElement.dataset.testResult = isRight ? "pass" : "fail";
</script>"""


## A frame that may run no script shows what the page has for that. The logo of the site is 37 wide, and that of the application 12.
LOGO_CHECK_PAGE = """<!doctype html><ul id="testReport"></ul><iframe sandbox="allow-same-origin" src="/"></iframe><iframe sandbox="allow-same-origin" src="/no/such/address"></iframe><script type="module">
const logoWidths = () => [...document.querySelectorAll("iframe")].map((frameNode) => frameNode.contentDocument?.querySelector("img.logo")?.naturalWidth || 0).join(" ");
for (const lastMoment = Date.now() + 10000 ; logoWidths() !== "37 37" && Date.now() < lastMoment ;) { await new Promise((resolve) => setTimeout(resolve, 50)); }
const isRight = logoWidths() === "37 37";
document.getElementById("testReport").innerHTML = "<li></li>";
document.querySelector("li").textContent = `${isRight ? "PASS" : "FAIL"} the logo with no script and at an unknown address, ${logoWidths()}`;
document.documentElement.dataset.testResult = isRight ? "pass" : "fail";
</script>"""
## The font counts as loaded only where the browser took the file and could read it.
## the frame may run no script, so what it shows is of the page and its style alone
BRAND_CHECK_PAGE = """<!doctype html><ul id="testReport"></ul><iframe sandbox="allow-same-origin" src="/"></iframe><script type="module">
const firstColours = () => { const [bodyNode, rootNode] = [document.querySelector("iframe").contentDocument?.body, document.querySelector("iframe").contentDocument?.documentElement]; return bodyNode ? `${getComputedStyle(bodyNode).backgroundColor} ${getComputedStyle(bodyNode).borderTopColor} ${getComputedStyle(rootNode).colorScheme}` : "none"; };
const wantedColours = "rgb(16, 32, 48) rgb(255, 204, 0) dark";
for (const lastMoment = Date.now() + 10000 ; firstColours() !== wantedColours && Date.now() < lastMoment ;) { await new Promise((resolve) => setTimeout(resolve, 50)); }
const isRight = firstColours() === wantedColours;
document.getElementById("testReport").innerHTML = "<li></li>";
document.querySelector("li").textContent = `${isRight ? "PASS" : "FAIL"} the first colours with no script, ${firstColours()}`;
document.documentElement.dataset.testResult = isRight ? "pass" : "fail";
</script>"""
FONT_CHECK_PAGE = """<!doctype html><ul id="testReport"></ul><iframe src="/"></iframe><script type="module">
const pageFrame = document.querySelector("iframe");
await new Promise((resolve) => { pageFrame.contentDocument.readyState === "complete" && pageFrame.contentWindow.location.href !== "about:blank" ? resolve() : pageFrame.addEventListener("load", resolve, { once: true }); });
const fontState = await pageFrame.contentDocument.fonts.load('16px "Site font"').then((fontFaces) => fontFaces.map(({ status: faceState }) => faceState).join(" ") || "no such font", (loadError) => loadError.name);
document.getElementById("testReport").innerHTML = "<li></li>";
document.querySelector("li").textContent = `${fontState === "loaded" ? "PASS" : "FAIL"} the font of the site, ${fontState}`;
document.documentElement.dataset.testResult = fontState === "loaded" ? "pass" : "fail";
</script>"""
## a sign-in service sends a frame back to such a page, and its script has to come from the folder of the version
FIXED_CHECK_PAGE = """<!doctype html><ul id="testReport"></ul><iframe src="/sign-in/silent.html"></iframe><script type="module">
const frameWord = () => document.querySelector("iframe").contentDocument?.documentElement.dataset.silent;
for (const lastMoment = Date.now() + 10000 ; !frameWord() && Date.now() < lastMoment ;) { await new Promise((resolve) => setTimeout(resolve, 50)); }
const isRight = frameWord() === "wss://api.example";
document.getElementById("testReport").innerHTML = "<li></li>";
document.querySelector("li").textContent = `${isRight ? "PASS" : "FAIL"} the page at its fixed address, ${frameWord()}`;
document.documentElement.dataset.testResult = isRight ? "pass" : "fail";
</script>"""
OWN_LOGO = '<svg xmlns="http://www.w3.org/2000/svg" width="37" height="20"><rect width="37" height="20"/></svg>'


def open_built(hostFolder, checkPage=CHECK_PAGE):
    write_text(os.path.join(hostFolder, "www", "check.html"), checkPage)
    statusPath = os.path.join(hostFolder, "status-pages.json")
    hostPort, refusedMatters = start_server(os.path.join(hostFolder, "www"), json.loads(read_text(os.path.join(hostFolder, "headers.json"))), json.loads(read_text(statusPath)) if os.path.isfile(statusPath) else {})
    pageRun = subprocess.run(["osascript", "-l", "JavaScript", os.path.join(testFolder, "run-page.js"), "http://127.0.0.1:%d/check.html" % hostPort], capture_output=True, text=True)
    return pageRun.stdout.splitlines(), refusedMatters


def the_example_for_two_hosts():
    exampleSettings = json.loads(read_text(os.path.join(projectFolder, "example/application-build.json")))
    exampleSettings["folder"] = os.path.join(projectFolder, "example")
    exampleSettings["libraries"] = [os.path.join(projectFolder, "src"), os.path.join(webFolder, "ui-mlt-library/src")]
    ## the CDN of the test holds both libraries
    cdnFolder = os.path.join(workFolder, "cdn")
    shutil.copytree(os.path.join(webFolder, "ui-mlt-library/src"), cdnFolder)
    shutil.copytree(os.path.join(projectFolder, "src/mpa261"), os.path.join(cdnFolder, "mpa261"))
    cdnPort, _ = start_server(cdnFolder)
    exampleSettings["hosts"] = {"own.example": {}, "shared.example": {"libraries": "http://127.0.0.1:%d/" % cdnPort}, "away.example": {"cdn": "http://127.0.0.1:%d/" % cdnPort}}
    write_text(os.path.join(workFolder, "example.json"), json.dumps(exampleSettings))
    buildRun = subprocess.run([sys.executable, "-B", buildFile, os.path.join(workFolder, "example.json"), os.path.join(workFolder, "example")], capture_output=True, text=True)
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    ## the third host has no file of its version, so each one has to come from the CDN
    awayFolder = os.path.join(workFolder, "example/away.example")
    shutil.move(os.path.join(awayFolder, "www", read_files(awayFolder, "lamps-worker.js")["version"]), cdnFolder)
    for hostName in exampleSettings["hosts"]:
        pageLines, refusedMatters = open_built(os.path.join(workFolder, "example", hostName))
        check_equal(pageLines, ["PASS", "PASS each file of the list has its hash ", "PASS the application starts and shows its sign-in", "PASS its words are there"], hostName)
        check_equal(refusedMatters, [], "what the policy refused at " + hostName)
    sharedNames = names_under(os.path.join(workFolder, "example/shared.example/www"))
    check_equal([sharedName for sharedName in sharedNames if re.search("/m(lt|pa)261", sharedName)], [], "no library is copied where a CDN has it")
    check_equal(len([1 for fileAddress in read_files(os.path.join(workFolder, "example/shared.example"), "lamps-worker.js")["files"] if fileAddress.startswith("http://127.0.0.1:%d/mlt261/" % cdnPort)]) > 50, True, "its files are in the list")
    check_equal(re.findall(r"<script[^>]*mlt-check[^>]*>", read_text(os.path.join(workFolder, "example/shared.example/www/index.html")))[0].count("integrity=\"sha256-"), 1, "a script of another host has its hash in the page")


def a_policy_that_refuses_is_heard():
    ## the control of the case above: an inline script that the build has not seen
    hostFolder = os.path.join(workFolder, "example/own.example")
    pagePath = os.path.join(hostFolder, "www/index.html")
    pageText = read_text(pagePath)
    write_text(pagePath, pageText.replace("</body>", "<script>window.isPlanted = true;</script></body>"))
    try:
        _, refusedMatters = open_built(hostFolder)
    finally:
        write_text(pagePath, pageText)
    check_equal(any(refusedMatter.startswith("script-src") for refusedMatter in refusedMatters), True, "the browser tells what it refused, %r" % refusedMatters)


def what_stands_where():
    buildRun, hostFolder = build_small("places", {"notes.md": "words", ".hidden": "x", "words.map": "m"}, {"leaveOut": ["*.map"]})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    appFiles = read_files(hostFolder, "shop-worker.js")
    versionName = appFiles["version"]
    check_equal(names_under(os.path.join(hostFolder, "www")), sorted(["index.html", "shop-worker.js", "shop.webmanifest", "i/shop-192.png", *("%s/%s" % (versionName, fileName) for fileName in ("shop.js", "parts/cart.js", "shop.css", "i/shop.svg", "i/shop-192.png", "lib261/index.js"))]), "the files: a picture of the manifest keeps its address, and a library that nobody uses stays out")
    check_equal((appFiles["name"], sorted(appFiles["files"])), ("shop", sorted(["./", "./shop.webmanifest", *("./%s/%s" % (versionName, fileName) for fileName in ("shop.js", "parts/cart.js", "shop.css", "i/shop.svg", "i/shop-192.png", "lib261/index.js"))])), "the list of the worker")
    pageText = read_text(os.path.join(hostFolder, "www/index.html"))
    check_equal(re.findall(r'(?:href|src)="([^"]*)"', pageText), ["shop.webmanifest", "./%s/i/shop.svg" % versionName, "./%s/shop.js" % versionName], "the addresses of the page")
    check_equal(appFiles["files"]["./"], hash_of(pageText.encode()), "the hash of the page as it is served")
    hostHeaders = json.loads(read_text(os.path.join(hostFolder, "headers.json")))
    check_equal([(addressName, sentHeaders["Cache-Control"]) for addressName, sentHeaders in hostHeaders.items()], [("./", "no-cache"), ("index.html", "no-cache"), ("shop-worker.js", "no-cache"), ("shop.webmanifest", "no-cache"), (versionName + "/", "public, max-age=31536000, immutable")], "what is kept for how long")


def the_version_is_of_the_content():
    firstRun, hostFolder = build_small("version")
    firstVersion = read_files(hostFolder, "shop-worker.js")["version"]
    secondRun, _ = build_small("version")
    check_equal((secondRun.returncode, read_files(hostFolder, "shop-worker.js")["version"]), (0, firstVersion), "the same files give the same version, over an older build")
    for changedFile, changedText in (("shop.css", ".logo { color: red; }\n"), ("index.html", '<!doctype html><title>Shop 2</title><link rel="manifest" href="shop.webmanifest"><script type="module" src="shop.js"></script>'), ("lib261/index.js", "export const el = 2;\n"), ("shop.webmanifest", '{ "id": "/shop/" }')):
        build_small("version", {changedFile: changedText})
        check_equal(read_files(hostFolder, "shop-worker.js")["version"] != firstVersion, True, "another version with another " + changedFile)


def the_policy_of_a_host():
    buildRun, hostFolder = build_small("policy", {}, {}, {"service": ["wss://api.example"], "libraries": "https://cdn.example/", "allow": {"img-src": ["https://photo.example"], "media-src": ["'self'"]}})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    hostHeaders = json.loads(read_text(os.path.join(hostFolder, "headers.json")))
    pagePolicy = dict(policyPart.split(" ", 1) for policyPart in hostHeaders["./"]["Content-Security-Policy"].split("; "))
    check_equal((pagePolicy["default-src"], pagePolicy["connect-src"], pagePolicy["img-src"], pagePolicy["media-src"], pagePolicy["script-src"]), ("'none'", "'self' https://cdn.example/ wss://api.example", "'self' https://cdn.example/ https://photo.example", "'self'", "'self' https://cdn.example/"), "the page")
    check_equal("unsafe" in json.dumps(hostHeaders), False, "nothing unsafe")
    check_equal("https://cdn.example/" in hostHeaders["shop-worker.js"]["Content-Security-Policy"], True, "the worker may read the files of the CDN")
    check_equal(read_text(os.path.join(hostFolder, "www", read_files(hostFolder, "shop-worker.js")["version"], "parts/cart.js")), 'import { el } from "https://cdn.example/lib261/index.js";\n', "a script names the library at the CDN")


GONE_PAGE = '<!doctype html><title>Gone</title><meta name="service"><link rel="manifest" href="shop.webmanifest"><link rel="stylesheet" href="shop.css"><script src="lib261/index.js"></script><p class="logo">Gone</p><a href="/">Shop</a>'


def a_page_for_a_status():
    goneFiles, goneSettings = {"errors/gone.html": GONE_PAGE.replace('="shop', '="../shop').replace('="lib', '="../lib'), "shop.css": ".logo { color: rgb(1, 2, 3); }\n"}, {"statusPages": {"404": "errors/gone.html", "410": "errors/gone.html"}}
    buildRun, hostFolder = build_small("status", goneFiles, goneSettings)
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    versionName = read_files(hostFolder, "shop-worker.js")["version"]
    check_equal(re.findall(r'(?:href|src)="([^"]*)"', read_text(os.path.join(hostFolder, "www/errors/gone.html"))), ["/shop.webmanifest", "/%s/shop.css" % versionName, "/%s/lib261/index.js" % versionName, "/"], "its addresses begin at the root of the host")
    check_equal([fileName for fileName in names_under(os.path.join(hostFolder, "www")) if fileName.endswith("gone.html")], ["errors/gone.html"], "it keeps its address")
    check_equal([fileAddress for fileAddress in read_files(hostFolder, "shop-worker.js")["files"] if "gone" in fileAddress], [], "the worker does not keep it")
    check_equal(json.loads(read_text(os.path.join(hostFolder, "status-pages.json"))), {"404": "/errors/gone.html", "410": "/errors/gone.html"}, "what the server is told")
    hostHeaders = json.loads(read_text(os.path.join(hostFolder, "headers.json")))
    check_equal(hostHeaders["errors/gone.html"], hostHeaders["index.html"], "it has the headers of the page")
    pageLines, refusedMatters = open_built(hostFolder, STATUS_CHECK_PAGE)
    check_equal((pageLines, refusedMatters), (["PASS", "PASS the page of the status stands in its style, rgb(1, 2, 3)"], []), "in the browser")
    build_small("status", {**goneFiles, "errors/gone.html": goneFiles["errors/gone.html"].replace("Gone", "Away")}, goneSettings)
    check_equal(read_files(hostFolder, "shop-worker.js")["version"] != versionName, True, "another version with another text of it")
    build_small("status", goneFiles, goneSettings, {"libraries": "https://cdn.example/"})
    check_equal(re.findall(r'<script src="([^"]*)" integrity="sha256-', read_text(os.path.join(hostFolder, "www/errors/gone.html"))), ["https://cdn.example/lib261/index.js"], "a script of the CDN has its hash")
    build_small("status")
    check_equal(os.path.exists(os.path.join(hostFolder, "status-pages.json")), False, "nothing is told where no page is named")


CODE_PAGE = '<!doctype html><html data-status="404"><title>404 - Shop</title><meta name="service" content="/api"><link rel="stylesheet" href="shop.css"><h1 id="404">Error 404</h1><img src="i/shop.svg" alt="404"><p>Call 14041 or 404-1</p><a href="/">Shop</a>'


def one_page_for_many_statuses():
    codeFiles, codeSettings = {"index.html": SERVICE_PAGE, "fault.html": CODE_PAGE, "gone.html": GONE_PAGE}, {"prefix": "SHOP", "statusPages": {"403": "fault.html", "404": "fault.html", "410": "gone.html", "502": "fault.html"}}
    buildRun, otherFolder = build_small("codes", codeFiles, codeSettings, {}, {"SHOP_DOMAIN": "site.example", "SHOP_NAME": "Lamps 404", "SHOP_SERVICE": "https://api.example/404"})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    hostFolder = os.path.join(os.path.dirname(otherFolder), "site.example")
    check_equal(json.loads(read_text(os.path.join(hostFolder, "status-pages.json"))), {"403": "/fault-403.html", "404": "/fault-404.html", "410": "/gone.html", "502": "/fault-502.html"}, "what the server is told")
    check_equal([fileName for fileName in names_under(os.path.join(hostFolder, "www")) if fileName.endswith(".html")], ["fault-403.html", "fault-404.html", "fault-502.html", "gone.html", "index.html"], "a page for each status")
    versionName, pageText = read_files(hostFolder, "shop-worker.js")["version"], read_text(os.path.join(hostFolder, "www/fault-502.html"))
    check_equal(pageText, '<!doctype html><html data-status="502"><title>502 - Lamps 404</title><meta content="https://api.example/404" name="service"><link rel="stylesheet" href="/%s/shop.css"><h1 id="404">Error 502</h1><img src="/%s/i/shop.svg" alt="502"><p>Call 14041 or 502-1</p><a href="/">Lamps 404</a>' % (versionName, versionName), "it says its own status, and nothing else changes")
    hostHeaders = json.loads(read_text(os.path.join(hostFolder, "headers.json")))
    check_equal([hostHeaders.get(fileName) == hostHeaders["index.html"] for fileName in ("fault-403.html", "fault-404.html", "fault-502.html", "fault.html")], [True, True, True, False], "each has the headers of the page")


def the_versions_before():
    beforeFolder = os.path.join(workFolder, "sources/site/before")
    write_text(os.path.join(beforeFolder, "v0123456789ab/shop.js"), "old")
    write_text(os.path.join(beforeFolder, "2025-1/i/shop.svg"), "older")
    write_text(os.path.join(beforeFolder, "README.md"), "words")
    write_text(os.path.join(beforeFolder, ".gitignore"), "")
    siteVariables = {"SHOP_DOMAIN": "site.example", "MDSC_SOURCE": os.path.join(workFolder, "sources")}
    build_small("before", {}, {"prefix": "SHOP"}, {}, siteVariables)
    hostFolder = os.path.join(workFolder, "before/out/site.example")
    versionName = read_files(hostFolder, "shop-worker.js")["version"]
    write_text(os.path.join(beforeFolder, versionName, "shop.js"), "another")
    buildRun, _ = build_small("before", {}, {"prefix": "SHOP"}, {}, {**siteVariables, "SHOP_VERSIONS": "site/before"})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    check_equal([read_text(os.path.join(hostFolder, "www", fileName)) for fileName in ("v0123456789ab/shop.js", "2025-1/i/shop.svg")], ["old", "older"], "they are served beside the new one")
    check_equal([fileName for fileName in names_under(os.path.join(hostFolder, "www")) if "README" in fileName or "gitignore" in fileName], [], "and nothing else of that folder")
    check_equal((read_files(hostFolder, "shop-worker.js")["version"], read_text(os.path.join(hostFolder, "www", versionName, "shop.js")) == "another"), (versionName, False), "the version is not made of them, and is itself never taken from there")
    hostHeaders = json.loads(read_text(os.path.join(hostFolder, "headers.json")))
    check_equal([hostHeaders.get(folderName) == hostHeaders[versionName + "/"] for folderName in ("v0123456789ab/", "2025-1/")], [True, True], "they are kept as long")
    buildRun, hostFolder = build_small("before-inside", {"old/v1/shop.js": "old"}, {}, {"versions": "old"})
    check_equal((buildRun.returncode, [fileName for fileName in names_under(os.path.join(hostFolder, "www")) if "v1" in fileName]), (0, ["v1/shop.js"]), "a folder inside the application is no part of it")
    buildRun, _ = build_small("before-host", {}, {}, {"versions": "../before-of-host"})
    check_equal((buildRun.returncode, "before-of-host" in buildRun.stderr), (1, True), "a folder that is not there")
    for folderName, fileName in (("i", "shop.svg"), ("", "shop.js"), ("v 1", "shop.js")):
        shutil.rmtree(beforeFolder)
        write_text(os.path.join(beforeFolder, folderName, fileName), "old")
        buildRun, _ = build_small("before-refused", {}, {"prefix": "SHOP"}, {}, {**siteVariables, "SHOP_VERSIONS": "site/before"})
        check_equal((buildRun.returncode, (folderName or fileName) in buildRun.stderr, "Traceback" in buildRun.stderr, os.path.exists(os.path.join(workFolder, "before-refused/out"))), (1, True, False, False), "%r %r, %r" % (folderName, fileName, buildRun.stderr))


def one_site_that_is_built_twice():
    siteVariables = {**BRAND_VARIABLES, "SHOP_CDN": "https://cdn.example/shop/"}
    write_text(os.path.join(workFolder, "sources/site/brand/own.svg"), OWN_LOGO)
    builtFolders = [os.path.join(os.path.dirname(build_small(caseName, BRAND_FILES, {"prefix": "SHOP", "statusPages": {"404": "gone.html"}}, {}, siteVariables)[1]), "site.example") for caseName in ("static-host", "name-server")]
    check_equal(len(names_under(builtFolders[0])) > 9, True, "something is built")
    check_equal(*([(fileName, read_text(os.path.join(builtFolder, fileName))) for fileName in names_under(builtFolder)] for builtFolder in builtFolders), "every file is the same, wherever it is built")


def the_values_of_a_host():
    metaPage = '<!doctype html><title>Shop</title><meta name="viewport" content="width=device-width"><meta name="service" content="wss://dev.example"><meta content=\'none\' name=\'brand\'><meta name="menu-side"><script type="module" src="shop.js"></script>'
    hostValues = {"service": "wss://api.example/?a=1&b=2", "brand": "Shop \"North\" <1> \\1", "menu-side": "right"}
    buildRun, hostFolder = build_small("values", {"index.html": metaPage, "gone.html": GONE_PAGE}, {"statusPages": {"404": "gone.html"}, "hosts": {"shop.example": {"values": hostValues}, "other.example": {}}})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    check_equal(read_metas(read_text(os.path.join(hostFolder, "www/index.html"))), {"viewport": "width=device-width", **hostValues}, "the page of the host")
    check_equal(read_metas(read_text(os.path.join(hostFolder, "www/gone.html"))), {"service": hostValues["service"]}, "the page of a status")
    otherFolder = os.path.join(os.path.dirname(hostFolder), "other.example")
    check_equal(read_metas(read_text(os.path.join(otherFolder, "www/index.html"))), {"viewport": "width=device-width", "service": "wss://dev.example", "brand": "none", "menu-side": None}, "a host with no values keeps what the page says")
    check_equal(read_files(hostFolder, "shop-worker.js")["version"] != read_files(otherFolder, "shop-worker.js")["version"], True, "other values are another version")


SERVICE_PAGE = '<!doctype html><title>Shop</title><meta name="service" content="/api"><script type="module" src="shop.js"></script>'


def a_site_from_its_variables():
    siteVariables = {
        "SHOP_DOMAIN": "site.example", "SHOP_LIBRARIES": "https://cdn.example/", "SHOP_SERVICE": "wss://api.example:8443/rig?a=1", "SHOP_PAGE": "shop", "SHOP_FRAMES": "https://help.example",
        "SHOP_IMAGES": "https://photo.example,https://map.example:444\nhttps://photo.example", "SHOP_CONNECTS": "wss://events.example", "SHOP_STYLES": "", "SHOPS_DOMAIN": "neighbour.example"
    }
    buildRun, otherFolder = build_small("site", {"index.html": SERVICE_PAGE}, {"prefix": "SHOP"}, {}, siteVariables)
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    hostFolder = os.path.join(os.path.dirname(otherFolder), "site.example")
    check_equal(os.listdir(os.path.dirname(otherFolder)), ["site.example"], "the build is for the site alone")
    check_equal(read_metas(read_text(os.path.join(hostFolder, "www/index.html"))), {"service": "wss://api.example:8443/rig?a=1"}, "the page knows its service")
    pagePolicy = dict(policyPart.split(" ", 1) for policyPart in json.loads(read_text(os.path.join(hostFolder, "headers.json")))["./"]["Content-Security-Policy"].split("; "))
    check_equal([pagePolicy.get(directiveName) for directiveName in ("connect-src", "img-src", "frame-src", "script-src", "style-src")], ["'self' https://cdn.example/ wss://api.example:8443 wss://events.example", "'self' https://cdn.example/ https://photo.example https://map.example:444", "https://help.example", "'self' https://cdn.example/", "'self' https://cdn.example/"], "the policy, each origin once")
    buildRun, otherFolder = build_small("site", {}, {"prefix": "SHOP", "hosts": {}}, {}, {"SHOP_DOMAIN": "site.example", "SHOP_SCRIPTS": "https://map.example", "SHOP_LOKO": "soft"})
    check_equal((buildRun.returncode, sorted(buildRun.stderr.splitlines())), (0, ["build-application.py: SHOP_LOKO is no setting of a site, and changes nothing", "build-application.py: SHOP_SCRIPTS lets the page run scripts of https://map.example"]), "what the one who builds is told")
    valuePage = SERVICE_PAGE.replace("<script", '<meta name="sign-in-address" content="none"><meta name="back" content="#ffffff"><script', 1)
    buildRun, otherFolder = build_small("site", {"index.html": valuePage}, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", "SHOP_SERVICE": "https://api.example", "SHOP_VALUE_SIGN_IN_ADDRESS": "https://id.example/realms/shop?a=1", "SHOP_VALUE_BACK": "#102030"})
    check_equal((buildRun.returncode, buildRun.stderr, read_metas(read_text(os.path.join(hostFolder, "www/index.html")))), (0, "", {"service": "https://api.example", "sign-in-address": "https://id.example/realms/shop?a=1", "back": "#102030"}), "texts of its own, by the name of their place")
    buildRun, hostFolder = build_small("unnamed", {}, {"prefix": "SHOP"})
    check_equal((buildRun.returncode, buildRun.stderr, os.path.isdir(hostFolder)), (0, "", True), "with no variable the hosts of the settings file are built")


BRAND_FILES = {
    "index.html": '<!doctype html><html lang="en"><title>Shop</title><meta name="theme-color" content="#111111"><meta name="description" content="All of the Shop"><meta name="apple-mobile-web-app-title" content="Shop"><link rel="manifest" href="shop.webmanifest"><link rel="icon" href="i/shop.svg"><link rel="apple-touch-icon" href="i/shop-180.png"><link rel="stylesheet" href="css/mlt-style-baseline.css"><link rel="stylesheet" href="shop-lang-en.css"><script type="module" src="shop.js"></script><noscript><img class="logo" src="i/shop.svg" alt="Shop"><p id="Shop">The Shop needs JavaScript, says the Shopkeeper</p></noscript>',
    "gone.html": '<!doctype html><html lang="en"><title>Gone - Shop</title><link rel="stylesheet" href="css/mlt-style-baseline.css"><img class="logo" src="i/shop.svg" alt="Shop"><a href="/">Shop</a>',
    "i/shop.svg": OWN_LOGO.replace("37", "12"), "css/mlt-style-baseline.css": "", "css/mlt-style-soft.css": "", "shop-lang-en.css": "", "shop-lang-de.css": "", "i/shop-180.png": "png", "i/shop-192.png": png_text(192, 192), "i/shop-512.png": "png",
    "shop.webmanifest": '{ "id": "/shop/", "name": "Shop", "short_name": "Shop", "start_url": "./", "icons": [{ "src": "i/shop-192.png", "sizes": "192x192" }, { "src": "i/shop-512.png" }, { "src": "i/shop.svg" }] }'
}
BRAND_VARIABLES = {
    "SHOP_DOMAIN": "site.example", "SHOP_NAME": "Größe und Co", "SHOP_SHORT": "Größe", "SHOP_ABOUT": "Lamps, by the piece.", "SHOP_COLOUR": "#0a5CFF", "SHOP_BACKGROUND": "#fafafa",
    "SHOP_LANGUAGE": "de", "SHOP_LOOK": "soft", "SHOP_MARK": "site/brand/own.svg", "MDSC_SOURCE": os.path.join(workFolder, "sources")
}


def all_files_from_a_cdn():
    cdnFiles, cdnSettings = {"index.html": SERVICE_PAGE.replace("<script", '<link rel="manifest" href="shop.webmanifest"><link rel="stylesheet" href="shop.css"><img src="i/shop.svg" alt=""><script'), "gone.html": GONE_PAGE}, {"prefix": "SHOP", "statusPages": {"404": "gone.html"}}
    buildRun, otherFolder = build_small("away", cdnFiles, cdnSettings, {}, {"SHOP_DOMAIN": "site.example", "SHOP_CDN": "https://cdn.example/shop/"})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    hostFolder = os.path.join(os.path.dirname(otherFolder), "site.example")
    appFiles = read_files(hostFolder, "shop-worker.js")
    versionName, awayAddress = appFiles["version"], "https://cdn.example/shop/%s/" % appFiles["version"]
    pageText, goneText = (read_text(os.path.join(hostFolder, "www", pageName)) for pageName in ("index.html", "gone.html"))
    check_equal(re.findall(r'(?:href|src)="([^"]*)"', pageText), ["shop.webmanifest", awayAddress + "shop.css", awayAddress + "i/shop.svg", awayAddress + "shop.js"], "the page takes all from the CDN, and the manifest from its host")
    check_equal(re.findall(r'(?:href|src)="([^"]*)"', goneText), ["/shop.webmanifest", awayAddress + "shop.css", awayAddress + "lib261/index.js", "/"], "so does the page of a status")
    check_equal(sorted(appFiles["files"]), sorted(["./", "./shop.webmanifest", *(awayAddress + fileName for fileName in ("shop.js", "parts/cart.js", "shop.css", "i/shop.svg", "i/shop-192.png", "lib261/index.js"))]), "the list of the worker")
    check_equal([re.search(r'%s" integrity="([^"]*)" crossorigin="anonymous"' % re.escape(awayAddress + fileName), pageText).group(1) for fileName in ("shop.css", "shop.js")], [hash_of(read_text(os.path.join(hostFolder, "www", versionName, fileName)).encode()) for fileName in ("shop.css", "shop.js")], "the hash of each, as the host has it to publish")
    check_equal(read_text(os.path.join(hostFolder, "www", versionName, "parts/cart.js")), 'import { el } from "../lib261/index.js";\n', "the files of the version find each other wherever it stands")
    hostHeaders = json.loads(read_text(os.path.join(hostFolder, "headers.json")))
    check_equal([re.search(r"(?:script-src|connect-src) ([^;]*)", hostHeaders[addressName]["Content-Security-Policy"].replace("script-src 'self'; ", "")).group(1) for addressName in ("./", "shop-worker.js")], ["'self' https://cdn.example/shop/"] * 2, "the policy of the page and of the worker")
    for testAddress in ("http://127.0.0.1:8265/shop/", "http://localhost/"):
        testRun, testFolder = build_small("away", cdnFiles, cdnSettings, {}, {"SHOP_DOMAIN": "site.example", "SHOP_CDN": testAddress})
        check_equal((testRun.returncode, testRun.stderr, testAddress in read_text(os.path.join(os.path.dirname(testFolder), "site.example/www/index.html"))), (0, "", True), "an address of this machine is taken for a test")
    build_small("away", cdnFiles, cdnSettings, {}, {"SHOP_DOMAIN": "site.example", "SHOP_CDN": "https://cdn.example/shop/", "SHOP_LIBRARIES": "https://libraries.example/"})
    appFiles = read_files(hostFolder, "shop-worker.js")
    check_equal(sorted(fileAddress for fileAddress in appFiles["files"] if "lib261" in fileAddress or "cart" in fileAddress), ["https://cdn.example/shop/%s/parts/cart.js" % appFiles["version"], "https://libraries.example/lib261/index.js"], "LIBRARIES counts for the libraries")
    check_equal([fileName for fileName in names_under(os.path.join(hostFolder, "www")) if "lib261" in fileName], [], "and they are not copied")
    check_equal(re.search(r"script-src ([^;]*)", json.loads(read_text(os.path.join(hostFolder, "headers.json")))["./"]["Content-Security-Policy"]).group(1), "'self' https://cdn.example/shop/ https://libraries.example/", "the policy has both")


def the_name_and_the_logo_of_a_site():
    for fileName, fileText in (("own.svg", OWN_LOGO), ("own-192.png", png_text(192, 192) + "own"), ("own-180.png", "own180")):
        write_text(os.path.join(workFolder, "sources/site/brand", fileName), fileText)
    buildRun, otherFolder = build_small("brand", BRAND_FILES, {"prefix": "SHOP", "statusPages": {"404": "gone.html"}}, {}, BRAND_VARIABLES)
    check_equal((buildRun.returncode, buildRun.stderr), (0, "build-application.py: SHOP_MARK has no own-512.png beside it, and that icon is left out\n"), "the build")
    hostFolder = os.path.join(os.path.dirname(otherFolder), "site.example")
    versionName = read_files(hostFolder, "shop-worker.js")["version"]
    pageText, goneText = (read_text(os.path.join(hostFolder, "www", pageName)) for pageName in ("index.html", "gone.html"))
    check_equal(read_metas(pageText), {"theme-color": "#0a5CFF", "description": "Lamps, by the piece.", "apple-mobile-web-app-title": "Größe"}, "what the page says of itself")
    check_equal([re.findall(textShape, pageText + goneText) for textShape in ("<title>(.*?)</title>", ' lang="(.*?)"', ' alt="(.*?)"', "<p .*?</p>", "<a .*?</a>")], [["Größe und Co", "Gone - Größe und Co"], ["de", "de"], ["Größe und Co", "Größe und Co"], ['<p id="Shop">The Größe und Co needs JavaScript, says the Shopkeeper</p>'], ['<a href="/">Größe und Co</a>']], "the name, the language, and no other word")
    check_equal(re.findall(r'(?:href|src)="([^"]*)"', pageText), ["shop.webmanifest", "./%s/i/shop.svg" % versionName, "./%s/i/shop-180.png" % versionName, "./%s/css/mlt-style-soft.css" % versionName, "./%s/shop-lang-de.css" % versionName, "./%s/shop.js" % versionName, "./%s/i/shop.svg" % versionName], "the addresses")
    check_equal([read_text(os.path.join(hostFolder, "www", fileName)) for fileName in ("i/shop.svg", versionName + "/i/shop.svg", "i/shop-192.png", versionName + "/i/shop-180.png")], [OWN_LOGO] * 2 + [png_text(192, 192) + "own", "own180"], "the pictures of the site under the names of the application")
    check_equal([fileName for fileName in names_under(os.path.join(hostFolder, "www")) if "512" in fileName], [], "no picture of the application is left")
    check_equal(json.loads(read_text(os.path.join(hostFolder, "www/shop.webmanifest"))), {"id": "/shop/", "name": "Größe und Co", "short_name": "Größe", "start_url": "./", "icons": [{"src": "i/shop-192.png", "sizes": "192x192"}, {"src": "i/shop.svg"}], "description": "Lamps, by the piece.", "theme_color": "#0a5CFF", "background_color": "#fafafa", "lang": "de"}, "the manifest")
    check_equal(read_files(hostFolder, "shop-worker.js")["files"]["./shop.webmanifest"], hash_of(read_text(os.path.join(hostFolder, "www/shop.webmanifest")).encode()), "the hash of the manifest as it is served")
    check_equal(open_built(hostFolder, LOGO_CHECK_PAGE), (["PASS", "PASS the logo with no script and at an unknown address, 37 37"], []), "in the browser")
    build_small("brand", BRAND_FILES, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", "SHOP_NAME": "Lamps"})
    check_equal([json.loads(read_text(os.path.join(hostFolder, "www/shop.webmanifest")))[keyName] for keyName in ("name", "short_name")], ["Lamps", "Lamps"], "with no short name the whole name serves")
    for variableName, variableText in (("SHOP_NAME", "a" * 41), ("SHOP_NAME", "A <b>"), ("SHOP_SHORT", "a" * 13), ("SHOP_ABOUT", "one\ntwo"), ("SHOP_COLOUR", "blue"), ("SHOP_BACKGROUND", "#fff"), ("SHOP_LANGUAGE", "fr"), ("SHOP_LANGUAGE", "../de"), ("SHOP_LOOK", "loud"), ("SHOP_MARK", "site/brand/own.png"), ("SHOP_MARK", "site/brand/gone.svg")):
        buildRun, _ = build_small("refused-brand", BRAND_FILES, {"prefix": "SHOP"}, {}, {**BRAND_VARIABLES, variableName: variableText})
        check_equal((buildRun.returncode, variableName + " " in buildRun.stderr, "Traceback" in buildRun.stderr, os.path.exists(os.path.join(workFolder, "refused-brand/out"))), (1, True, False, False), "%s=%s, %r" % (variableName, variableText, buildRun.stderr))
    for variableName in ("SHOP_LOOK", "SHOP_MARK"):
        buildRun, _ = build_small("refused-brand", {"index.html": SERVICE_PAGE}, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", "MDSC_SOURCE": BRAND_VARIABLES["MDSC_SOURCE"], variableName: BRAND_VARIABLES[variableName]})
        check_equal((buildRun.returncode, variableName + " " in buildRun.stderr), (1, True), "%s has no place in the page, %r" % (variableName, buildRun.stderr))


def the_font_and_the_colours_of_a_site():
    for fileName, fileText in (("OFL.txt", "licence"), ("empty.css", ""), (".hidden", "x")):
        write_text(os.path.join(workFolder, "sources/site/own-font", fileName), fileText)
    shutil.copy("/System/Library/Fonts/Supplemental/Arial.ttf", os.path.join(workFolder, "sources/site/own-font/Own-wght.ttf"))
    write_text(os.path.join(workFolder, "tone/styles/saturate-style.awk"), read_text(os.path.join(webFolder, "ui-mlt-library/styles/saturate-style.awk")))
    redStyle, greyStyle = ("body { color: #ff0000; background-color: %s; }\n" % groundColour for groundColour in ("#ff0000", "#7f7f7f"))
    ownFiles = {**BRAND_FILES, "errors/gone.html": BRAND_FILES["gone.html"].replace('"css/', '"../css/').replace('"i/', '"../i/'), "css/mlt-style-soft.css": redStyle, "css/mlt-style-baseline.css": redStyle}
    toneVariables = {"SHOP_DOMAIN": "site.example", "SHOP_FONT": "site/own-font/Own-wght.ttf", "SHOP_SATURATION": "0", "MDSC_SOURCE": BRAND_VARIABLES["MDSC_SOURCE"]}
    buildRun, otherFolder = build_small("tone", ownFiles, {"prefix": "SHOP", "statusPages": {"404": "errors/gone.html"}}, {}, toneVariables)
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    hostFolder = os.path.join(os.path.dirname(otherFolder), "site.example")
    versionName = read_files(hostFolder, "shop-worker.js")["version"]
    versionFolder = os.path.join(hostFolder, "www", versionName)
    check_equal([re.findall(r'<link rel="stylesheet" href="([^"]*)"', read_text(os.path.join(hostFolder, "www", pageName)))[-1] for pageName in ("index.html", "errors/gone.html")], ["./%s/site-font/site-font.css" % versionName, "/%s/site-font/site-font.css" % versionName], "each page takes the font last")
    check_equal(names_under(os.path.join(versionFolder, "site-font")), ["OFL.txt", "Own-wght.ttf", "empty.css", "site-font.css"], "the folder of the font with its licence")
    fontText = read_text(os.path.join(versionFolder, "site-font/site-font.css"))
    check_equal(('url("./Own-wght.ttf")' in fontText, '--ui-font: "Site font"' in fontText), (True, True), "the font is named, %r" % fontText)
    check_equal([read_text(os.path.join(versionFolder, "css/mlt-style-%s.css" % lookName)) for lookName in ("baseline", "soft")], [greyStyle, redStyle], "the look of the page is paler, its texts and the other look are not")
    check_equal([fileHash for fileAddress, fileHash in read_files(hostFolder, "shop-worker.js")["files"].items() if fileAddress.endswith("baseline.css")], [hash_of(greyStyle.encode())], "the hash is of the paler one")
    check_equal(open_built(hostFolder, FONT_CHECK_PAGE), (["PASS", "PASS the font of the site, loaded"], []), "in the browser")
    build_small("tone", ownFiles, {"prefix": "SHOP"}, {}, {**toneVariables, "SHOP_LOOK": "soft", "SHOP_SATURATION": "100", "SHOP_CDN": "https://cdn.example/"})
    versionName = read_files(hostFolder, "shop-worker.js")["version"]
    check_equal(read_text(os.path.join(hostFolder, "www", versionName, "css/mlt-style-soft.css")), redStyle, "at 100 nothing changes")
    check_equal(('<link rel="stylesheet" href="https://cdn.example/%s/site-font/site-font.css" integrity="sha256-' % versionName) in read_text(os.path.join(hostFolder, "www/index.html")), True, "a CDN has the font too")
    for variableName, variableText in (("SHOP_FONT", "site/own-font/gone.ttf"), ("SHOP_FONT", "Own-wght.ttf"), ("SHOP_FONT", "site/own-font/OFL.txt"), ("SHOP_FONT", 'site/own-font/a".ttf'), ("SHOP_SATURATION", "101"), ("SHOP_SATURATION", "17%"), ("SHOP_SATURATION", "007")):
        buildRun, _ = build_small("refused-tone", ownFiles, {"prefix": "SHOP"}, {}, {**toneVariables, variableName: variableText})
        check_equal((buildRun.returncode, variableName + " " in buildRun.stderr, "Traceback" in buildRun.stderr, os.path.exists(os.path.join(workFolder, "refused-tone/out"))), (1, True, False, False), "%s=%s, %r" % (variableName, variableText, buildRun.stderr))
    write_text(os.path.join(workFolder, "refused-tone/styles/saturate-style.awk"), read_text(os.path.join(workFolder, "tone/styles/saturate-style.awk")))
    libraryStyle = {"index.html": SERVICE_PAGE.replace("<script", '<link rel="stylesheet" href="lib261/mlt-style-soft.css"><script'), "lib261/mlt-style-soft.css": redStyle, "lib261/library-files.txt": "%s lib261/index.js\n%s lib261/mlt-style-soft.css\n" % (hash_of(b"export const el = 1;\n"), hash_of(redStyle.encode()))}
    for caseName, fileTexts, siteVariables, expectedCode in (("no style in the page", {"index.html": SERVICE_PAGE}, {}, 1), ("the style of a CDN is not of this site", libraryStyle, {"SHOP_LIBRARIES": "https://cdn.example/"}, 1), ("the control: the same style beside the page", libraryStyle, {}, 0)):
        buildRun, _ = build_small("refused-tone", fileTexts, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", "SHOP_SATURATION": "0", **siteVariables})
        check_equal((buildRun.returncode, "SHOP_SATURATION " in buildRun.stderr, "Traceback" in buildRun.stderr), (expectedCode, expectedCode == 1, False), "%s, %r" % (caseName, buildRun.stderr))


def the_brand_of_a_site():
    for awkName in ("saturate-style.awk", "brand-style.awk"):
        for caseName in ("brand-colours", "refused-brand"):
            write_text(os.path.join(workFolder, caseName, "styles", awkName), read_text(os.path.join(webFolder, "ui-mlt-library/styles", awkName)))
    ownFiles = {**BRAND_FILES, "css/mlt-style-soft.css": "@layer look { :root { --ui-back: #fff; --ui-head: #00f; } }\nbody { background-color: var(--ui-back); border-top: 9px solid var(--ui-head); }\n"}
    buildRun, otherFolder = build_small("brand-colours", ownFiles, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", "SHOP_LOOK": "soft", "SHOP_BACK": "#102030", "SHOP_FRONT": "#FFCC00", "BRAND_PANE": "#ff0000"})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    hostFolder = os.path.join(os.path.dirname(otherFolder), "site.example")
    versionName = read_files(hostFolder, "shop-worker.js")["version"]
    styleText = read_text(os.path.join(hostFolder, "www", versionName, "css/mlt-style-soft.css"))
    check_equal((styleText.startswith(ownFiles["css/mlt-style-soft.css"] + ":root { color-scheme: dark; --ui-back: #102030; "), "--ui-head: #FFCC00; --ui-head-ink: #000000;" in styleText, "--ui-pane" in styleText), (True, True, False), "the colours stand behind the style, and a variable of no site is not read, %r" % styleText)
    check_equal(read_text(os.path.join(hostFolder, "www", versionName, "css/mlt-style-baseline.css")), "", "another style stays as it was made")
    check_equal(open_built(hostFolder, BRAND_CHECK_PAGE), (["PASS", "PASS the first colours with no script, rgb(16, 32, 48) rgb(255, 204, 0) dark"], []), "in the browser")
    build_small("brand-colours", {**ownFiles, "css/mlt-style-soft.css": "body { background-color: #ff0000; }\n"}, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", "SHOP_LOOK": "soft", "SHOP_PANE": "#ff0000", "SHOP_SATURATION": "0"})
    styleText = read_text(os.path.join(hostFolder, "www", read_files(hostFolder, "shop-worker.js")["version"], "css/mlt-style-soft.css"))
    check_equal(("#7f7f7f" in styleText, "--ui-pane: #ff0000;" in styleText), (True, True), "the style is paler, and the brand is not, %r" % styleText)
    for variableName, variableText, fileTexts in (("SHOP_BACK", "red", ownFiles), ("SHOP_INK", "#fff", ownFiles), ("SHOP_FRONT", "#ffcc00", {"index.html": SERVICE_PAGE})):
        buildRun, _ = build_small("refused-brand", fileTexts, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", variableName: variableText})
        check_equal((buildRun.returncode, variableName + " " in buildRun.stderr, "Traceback" in buildRun.stderr), (1, True, False), "%s=%s, %r" % (variableName, variableText, buildRun.stderr))


FIXED_FILES = {
    "sign-in/silent.html": '<!doctype html><title>Shop</title><meta name="service" content="/api"><script type="module" src="../silent.js"></script><a href="deeper">Shop</a>',
    "silent.js": 'import "./parts/cart.js";\ndocument.documentElement.dataset.silent = document.querySelector("meta").content;\n',
    "old-worker.js": 'import { el } from "./lib261/index.js";\n', "robots.txt": "none", "index.html": SERVICE_PAGE
}
FIXED_SETTINGS = {"prefix": "SHOP", "fixedFiles": ["sign-in/silent.html", "old-worker.js", "robots.txt"]}


def the_files_at_a_fixed_address():
    siteVariables = {"SHOP_DOMAIN": "site.example", "SHOP_SERVICE": "wss://api.example", "SHOP_NAME": "Lamps"}
    buildRun, otherFolder = build_small("fixed", FIXED_FILES, FIXED_SETTINGS, {}, siteVariables)
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    hostFolder = os.path.join(os.path.dirname(otherFolder), "site.example")
    appFiles = read_files(hostFolder, "shop-worker.js")
    versionName, servedNames = appFiles["version"], names_under(os.path.join(hostFolder, "www"))
    check_equal([[servedName for servedName in servedNames if servedName.endswith(fixedName)] for fixedName in FIXED_SETTINGS["fixedFiles"]], [[fixedName] for fixedName in FIXED_SETTINGS["fixedFiles"]], "each stands at its address, and nowhere else")
    check_equal([fileAddress for fileAddress in appFiles["files"] if any(fixedName in fileAddress for fixedName in FIXED_SETTINGS["fixedFiles"])], [], "the worker keeps none of them")
    fixedText = read_text(os.path.join(hostFolder, "www/sign-in/silent.html"))
    check_equal((re.findall(r'(?:(?:href|src|content)="|<title>)([^"<]*)', fixedText), read_text(os.path.join(hostFolder, "www/old-worker.js"))), (["Lamps", "wss://api.example", "../%s/silent.js" % versionName, "deeper"], 'import { el } from "./%s/lib261/index.js";\n' % versionName), "what they name is of the version, and a page has the name and the values of the site")
    hostHeaders = json.loads(read_text(os.path.join(hostFolder, "headers.json")))
    check_equal([hostHeaders.get(fixedName) == wantedHeaders for fixedName, wantedHeaders in (("sign-in/silent.html", hostHeaders["./"]), ("old-worker.js", hostHeaders["shop-worker.js"]), ("robots.txt", {"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}))], [True] * 3, "a page has the headers of the page, a script those of the worker, and nothing is kept without asking")
    check_equal(open_built(hostFolder, FIXED_CHECK_PAGE), (["PASS", "PASS the page at its fixed address, wss://api.example"], []), "in the browser")
    for fileName, fileText in (("sign-in/silent.html", FIXED_FILES["sign-in/silent.html"] + "<p>"), ("old-worker.js", ""), ("robots.txt", "all")):
        build_small("fixed", {**FIXED_FILES, fileName: fileText}, FIXED_SETTINGS, {}, siteVariables)
        check_equal(read_files(hostFolder, "shop-worker.js")["version"] != versionName, True, "another %s is another version" % fileName)
    awayAddress = {**siteVariables, "SHOP_CDN": "https://cdn.example/"}
    build_small("fixed", FIXED_FILES, FIXED_SETTINGS, {}, awayAddress)
    versionName = read_files(hostFolder, "shop-worker.js")["version"]
    check_equal(('src="https://cdn.example/%s/silent.js" integrity="sha256-' % versionName in read_text(os.path.join(hostFolder, "www/sign-in/silent.html")), read_text(os.path.join(hostFolder, "www/old-worker.js"))), (True, 'import { el } from "https://cdn.example/%s/lib261/index.js";\n' % versionName), "with a CDN they take its files")
    check_equal([re.search("script-src ([^;]*)", json.loads(read_text(os.path.join(hostFolder, "headers.json")))[scriptName]["Content-Security-Policy"]).group(1) for scriptName in ("old-worker.js", "shop-worker.js")], ["'self' https://cdn.example/", "'self'"], "and may run them")
    namingFiles = {**FIXED_FILES, "parts/cart.js": 'import "../old-worker.js";\n'}
    build_small("fixed", namingFiles, FIXED_SETTINGS, {}, siteVariables)
    check_equal(read_text(os.path.join(hostFolder, "www", read_files(hostFolder, "shop-worker.js")["version"], "parts/cart.js")), 'import "../../old-worker.js";\n', "a file of the version finds one")
    buildRun, _ = build_small("fixed-refused", namingFiles, FIXED_SETTINGS, {}, awayAddress)
    check_equal((buildRun.returncode, "parts/cart.js names old-worker.js" in buildRun.stderr), (1, True), "but not from a CDN, %r" % buildRun.stderr)


def the_policy_of_the_application():
    policySettings = {"prefix": "SHOP", "allow": {"frame-src": ["'self'", "https:"], "img-src": ["https://map.example"]}}
    for caseName, hostParts, siteVariables, hostName, wantedImages in (
        ("a site", {}, {"SHOP_DOMAIN": "site.example", "SHOP_IMAGES": "https://map.example,https://photo.example"}, "site.example", "'self' https://map.example https://photo.example"),
        ("a host of the settings file", {"allow": {"img-src": ["https://sky.example"]}}, {}, "shop.example", "'self' https://map.example https://sky.example")):
        buildRun, otherFolder = build_small("policy-of-all", {}, policySettings, hostParts, siteVariables)
        pagePolicy = dict(policyPart.split(" ", 1) for policyPart in json.loads(read_text(os.path.join(os.path.dirname(otherFolder), hostName, "headers.json")))["./"]["Content-Security-Policy"].split("; "))
        check_equal((buildRun.returncode, pagePolicy["frame-src"], pagePolicy["img-src"], pagePolicy["script-src"]), (0, "'self' https:", wantedImages, "'self'"), caseName)


def the_other_drawings_and_the_identity_of_a_site():
    for fileName, fileText in (("own.svg", OWN_LOGO), ("own-wide.svg", "<svg>wide</svg>"), ("own.ico", "ico")):
        write_text(os.path.join(workFolder, "sources/site/drawings", fileName), fileText)
    drawingFiles = {"index.html": '<!doctype html><title>Shop</title><link rel="manifest" href="shop.webmanifest"><link rel="icon" href="favicon.ico"><link rel="icon" href="i/shop.svg"><img src="i/shop-wide.svg" alt=""><img src="i/shop-small.svg" alt="">', "i/shop-wide.svg": "<svg/>", "i/shop-small.svg": "<svg/>", "i/shopper.svg": "<svg/>", "favicon.ico": "other", "i/shop-192.png": None, "shop.webmanifest": '{ "id": "/shop/", "icons": [{ "src": "i/shop.svg" }] }'}
    drawingVariables = {"SHOP_DOMAIN": "site.example", "SHOP_MARK": "site/drawings/own.svg", "SHOP_IDENTITY": "/?former-start", "MDSC_SOURCE": BRAND_VARIABLES["MDSC_SOURCE"]}
    buildRun, otherFolder = build_small("drawings", drawingFiles, {"prefix": "SHOP", "fixedFiles": ["favicon.ico"]}, {}, drawingVariables)
    check_equal((buildRun.returncode, buildRun.stderr), (0, "build-application.py: SHOP_MARK has no own-small.svg beside it, and the logo stands in its place\n"), "the build")
    hostFolder = os.path.join(os.path.dirname(otherFolder), "site.example")
    versionFolder = os.path.join(hostFolder, "www", read_files(hostFolder, "shop-worker.js")["version"])
    check_equal([read_text(os.path.join(versionFolder, "i", fileName)) for fileName in ("shop-wide.svg", "shop-small.svg", "shopper.svg")] + [read_text(os.path.join(hostFolder, "www/favicon.ico"))], ["<svg>wide</svg>", OWN_LOGO, "<svg/>", "ico"], "the drawings of the site, and no other file")
    check_equal(json.loads(read_text(os.path.join(hostFolder, "www/shop.webmanifest")))["id"], "/?former-start", "the installed application stays the one it was")
    os.remove(os.path.join(workFolder, "sources/site/drawings/own.ico"))
    buildRun, _ = build_small("drawings", drawingFiles, {"prefix": "SHOP", "fixedFiles": ["favicon.ico"]}, {}, drawingVariables)
    check_equal((buildRun.returncode, "own.ico" in buildRun.stderr, "favicon" in read_text(os.path.join(hostFolder, "www/index.html")), os.path.exists(os.path.join(hostFolder, "www/favicon.ico"))), (0, True, False, False), "a site with none shows no other, %r" % buildRun.stderr)
    for identityText, fileTexts in (("former-start", {}), ("//other.example/", {}), ("https://site.example/", {}), ("/a b", {}), ("/", {"index.html": SERVICE_PAGE, "shop.webmanifest": None})):
        buildRun, _ = build_small("refused-identity", fileTexts, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", "SHOP_IDENTITY": identityText})
        check_equal((buildRun.returncode, "SHOP_IDENTITY " in buildRun.stderr, "Traceback" in buildRun.stderr), (1, True, False), "SHOP_IDENTITY=%s, %r" % (identityText, buildRun.stderr))


## As the prepare stage runs the script: its text on the stdin of bash, in an empty output folder, with the variables of the host alone.
def the_applications_of_a_host():
    build_small("host/source", settingParts={"prefix": "SHOP"})
    sourceFolder, outputFolder = (os.path.join(workFolder, "host", folderName) for folderName in ("source", "output"))
    shutil.rmtree(os.path.join(sourceFolder, "out"))
    shutil.copytree(os.path.join(sourceFolder, "shop"), os.path.join(sourceFolder, "stall"))
    write_text(os.path.join(sourceFolder, "stall/application-build.json"), json.dumps({"name": "shop", "libraries": ["."], "prefix": "STALL", "hosts": {"stall.example": {}}}))
    write_text(os.path.join(sourceFolder, "other/index.html"), "a page with a build of its own")
    write_text(os.path.join(sourceFolder, "myx/web/ui-mpa-library/build-application.py"), read_text(buildFile))

    def prepare_host(**hostVariables):
        shutil.rmtree(outputFolder, ignore_errors=True)
        os.makedirs(outputFolder)
        hostRun = subprocess.run(["/bin/bash"], input=read_text(prepareFile), cwd=outputFolder, capture_output=True, text=True, env={"PATH": os.environ["PATH"], "MDSC_SOURCE": sourceFolder, **hostVariables})
        return hostRun, sorted(os.listdir(outputFolder)) if os.path.exists(outputFolder) else None

    twoSites = {"SHOP_PAGE": "shop", "SHOP_DOMAIN": "site.example", "SHOP_NAME": "Bücher Co", "STALL_PAGE": "stall", "STALL_DOMAIN": "second.example", "OTHER_PAGE": "other", "OTHER_DOMAIN": "other.example"}
    hostRun, siteNames = prepare_host(**twoSites)
    check_equal((hostRun.returncode, hostRun.stderr, siteNames), (0, "", ["second.example", "site.example"]), "two applications, and one that is not built here")
    check_equal([re.search("<title>(.*?)</title>", read_text(os.path.join(outputFolder, siteName, "www/index.html")))[1] for siteName in siteNames], ["Shop", "Bücher Co"], "each has the variables of its own prefix")
    hostRun, siteNames = prepare_host(MAN_PAGE="less -R")
    check_equal((hostRun.returncode, hostRun.stderr, siteNames), (0, "", None), "a host with no application, and no empty folder for it")
    for caseName, hostVariables, expectedWords in (
            ("one DOMAIN for two applications", {"STALL_DOMAIN": "site.example"}, "STALL_DOMAIN is site.example"),
            ("one prefix for two applications", {"SHOP_PAGE": "shop\nstall"}, "SHOP_PAGE names more than one"),
            ("one prefix for two applications, and no DOMAIN", {"SHOP_PAGE": "shop\nstall", "SHOP_DOMAIN": ""}, "SHOP_PAGE names more than one"),
            ("the prefix of another application", {"SHOP_PAGE": "stall"}, "SHOP_PAGE names stall"),
            ("a folder that is not there", {"SHOP_PAGE": "shops"}, "SHOP_PAGE names shops"),
            ("no DOMAIN", {"SHOP_DOMAIN": ""}, "SHOP_DOMAIN, the host name"),
            ("a fault that the build finds", {"SHOP_COLOUR": "red"}, "SHOP_PAGE: shop is not built")):
        hostRun, _ = prepare_host(**{**twoSites, **hostVariables})
        check_equal((hostRun.returncode, expectedWords in hostRun.stderr), (1, True), "%s, %r" % (caseName, hostRun.stderr))


def what_a_site_may_not_say():
    for variableName, variableText in (
        ("SHOP_DOMAIN", "https://site.example"), ("SHOP_DOMAIN", "../up"), ("SHOP_LIBRARIES", "http://cdn.example/"), ("SHOP_LIBRARIES", "https://cdn.example"), ("SHOP_LIBRARIES", "https://cdn.example/;sandbox/"), ("SHOP_CDN", "https://cdn.example/shop"), ("SHOP_CDN", "http://cdn.example/"), ("SHOP_CDN", "http://localhost.example/"), ("SHOP_SERVICE", "api.example"), ("SHOP_SERVICE", "ws://api.example"),
        ("SHOP_IMAGES", "https://photo.example/a"), ("SHOP_IMAGES", "https://*.example"), ("SHOP_IMAGES", "wss://photo.example"), ("SHOP_IMAGES", "https://a.example\\\\\\,https://b.example"), ("SHOP_CONNECTS", "http://events.example"),
        ("SHOP_FRAMES", "https://help.example; script-src *"), ("SHOP_SCRIPTS", "'unsafe-inline'"), ("SHOP_STYLES", "*"),
        ("SHOP_VERSIONS", "site/before\nsite/after"), ("SHOP_VALUE_SERVICE", "https://api.example"), ("SHOP_VALUE_DESCRIPTION", "Lamps"), ("SHOP_VALUE_SIDE", "a<b"), ("SHOP_VALUE_NOWHERE", "left")):
        buildRun, hostFolder = build_small("refused-site", {"index.html": SERVICE_PAGE + '<meta name="side">'}, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", variableName: variableText})
        check_equal((buildRun.returncode, variableName + " " in buildRun.stderr, "Traceback" in buildRun.stderr, os.path.exists(os.path.dirname(hostFolder))), (1, True, False, False), "%s=%s, %r" % (variableName, variableText, buildRun.stderr))
    for settingParts, siteVariables, expectedWord in (({"prefix": "SHOP"}, {"SHOP_IMAGES": "https://photo.example"}, "SHOP_DOMAIN"), ({"prefix": "SHOP", "hosts": {}}, {}, "SHOP_DOMAIN"), ({"prefix": "shop-1"}, {}, "prefix")):
        buildRun, hostFolder = build_small("refused-site", {}, settingParts, {}, siteVariables)
        check_equal((buildRun.returncode, expectedWord in buildRun.stderr, "Traceback" in buildRun.stderr, os.path.exists(os.path.dirname(hostFolder))), (1, True, False, False), "%r, %r" % (siteVariables, buildRun.stderr))


def a_script_that_names_a_part_that_is_not_there():
    for caseName, fileTexts, expectedWords in (
        ("of a library", {"shop.js": 'import { el, noSuchPart } from "./lib261/index.js";\n'}, ("shop.js takes noSuchPart from ", "lib261/index.js")),
        ("under another name, over lines", {"shop.js": 'import {\n\tel,\n\tcartRow as el2\n} from "./parts/cart.js";\n', "parts/cart.js": "export const el = 1;\n"}, ("shop.js takes cartRow from ", "parts/cart.js")),
        ("the default one", {"shop.js": 'import cartRow from "./parts/cart.js";\n', "parts/cart.js": "export const cartRow = 1;\n"}, ("shop.js takes default from ", "parts/cart.js")),
        ("of a script that passes on all of another", {"shop.js": 'import { cartRow } from "./parts/cart.js";\n', "parts/cart.js": 'export * from "./line.js";\n', "parts/line.js": "export const cartLine = 1;\n"}, ("shop.js takes cartRow from ", "parts/cart.js")),
        ("that is passed on", {"parts/cart.js": 'export { cartRow } from "./line.js";\n', "parts/line.js": "export const cartLine = 1;\n"}, ("parts/cart.js takes cartRow from ", "parts/line.js")),
        ("between two libraries", {"shop.js": 'import "./lib262/index.js";\n', "lib262/index.js": 'import { noSuchPart } from "../lib261/index.js";\n'}, ("lib262/index.js takes noSuchPart from ", "lib261/index.js"))):
        buildRun, hostFolder = build_small("no-part", fileTexts)
        check_equal((buildRun.returncode, [expectedWord in buildRun.stderr for expectedWord in expectedWords], "Traceback" in buildRun.stderr, os.path.exists(hostFolder)), (1, [True, True], False, False), "%s, %r" % (caseName, buildRun.stderr))
    buildRun, _ = build_small("all-parts", {
        "shop.js": 'import whole, { one, two, three, five, six, seven, eight, Nine, ten, eleven, cartLine,\n\t// the first, of all\n\tone as other\n} from "./parts/cart.js?a=1";\nimport * as cart from "./parts/cart.js";\nimport { map } from "map-of-the-page";\n',
        "parts/cart.js": 'const inner = 1;\nexport const one = 1, two = 2;\nexport const { three, four: [five] } = inner;\nexport let six\nexport * from "./line.js"\nexport function seven() {}\nexport async function* eight() {}\nexport class Nine {}\nexport { inner as ten, inner /* the last, of all */ as default };\nexport * as eleven from "./line.js";\n',
        "parts/line.js": 'export * from "./cart.js";export{cartRow as cartLine};\n'
    })
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "each way to export")


def a_picture_of_another_size():
    shownIcon = lambda iconSizes: '{ "icons": [{ "src": "i/shop-192.png", "sizes": "%s" }] }' % iconSizes
    for caseName, pictureText, manifestText, expectedWords in (
        ("smaller", png_text(144, 144), shownIcon("192x192"), ("192x192", "144x144")),
        ("not square", png_text(192, 144), shownIcon("192x192"), ("192x192", "192x144")),
        ("of a shortcut", png_text(48, 48), '{ "shortcuts": [{ "name": "Cart", "icons": [{ "src": "i/shop-192.png", "sizes": "96x96" }] }] }', ("96x96", "48x48")),
        ("a view of the application", png_text(48, 48), '{ "screenshots": [{ "src": "i/shop-192.png", "sizes": "390x844" }] }', ("390x844", "48x48")),
        ("no picture", "png", shownIcon("192x192"), ("192x192", "no PNG"))):
        buildRun, hostFolder = build_small("wrong-size", {"i/shop-192.png": pictureText, "shop.webmanifest": manifestText})
        check_equal((buildRun.returncode, [expectedWord in buildRun.stderr for expectedWord in ("i/shop-192.png", *expectedWords)], "Traceback" in buildRun.stderr, os.path.exists(hostFolder)), (1, [True] * 3, False, False), "%s, %r" % (caseName, buildRun.stderr))
    for iconSizes in ("192x192", "96x96 192X192", "any"):
        buildRun, _ = build_small("right-size", {"i/shop-192.png": png_text(192, 192), "shop.webmanifest": shownIcon(iconSizes)})
        check_equal((buildRun.returncode, buildRun.stderr), (0, ""), iconSizes)
    write_text(os.path.join(workFolder, "small-icon/site/own.svg"), OWN_LOGO)
    write_text(os.path.join(workFolder, "small-icon/site/own-192.png"), png_text(144, 144))
    buildRun, _ = build_small("small-icon", {"i/shop-192.png": png_text(192, 192), "shop.webmanifest": shownIcon("192x192")}, {"prefix": "SHOP"}, {}, {"SHOP_DOMAIN": "site.example", "SHOP_MARK": "site/own.svg", "MDSC_SOURCE": os.path.join(workFolder, "small-icon")})
    check_equal((buildRun.returncode, [expectedWord in buildRun.stderr for expectedWord in ("site/own-192.png", "192x192", "144x144")]), (1, [True] * 3), "the icon of a site is named as the site has it, %r" % buildRun.stderr)


def what_the_build_refuses():
    for caseName, fileTexts, settingParts, hostParts, expectedWord in (
        ("a file that is not there", {"shop.css": ".logo { background: url(i/gone.svg); }"}, {}, {}, "i/gone.svg"),
        ("a library that is not as its list says", {"lib261/library-files.txt": "sha256-AAAA lib261/index.js\n"}, {}, {}, "lib261/index.js"),
        ("an address against the page", {"shop.js": 'import "./lib261/index.js";\nfetch("./i/shop.svg");\n'}, {}, {}, "import.meta.url"),
        ("a CDN with no https", {}, {}, {"libraries": "http://cdn.example/"}, "https"),
        ("a CDN of all files with no https", {}, {}, {"cdn": "http://cdn.example/"}, "https"),
        ("a host that is no name", {}, {"hosts": {"../up": {}}}, {}, "../up"),
        ("a fixed file that is not there", {}, {"fixedFiles": ["gone.js"]}, {}, "gone.js"),
        ("a fixed file that is the page", {}, {"fixedFiles": ["index.html"]}, {}, "index.html"),
        ("a fixed file that is the worker", {}, {"fixedFiles": ["shop-worker.js"]}, {}, "shop-worker.js"),
        ("a fixed page with a script in it", {"silent.html": "<!doctype html><title>Shop</title><script>let a;</script>"}, {"fixedFiles": ["silent.html"]}, {}, "silent.html"),
        ("a policy that is no list", {}, {"allow": {"frame-src": "https:"}}, {}, "frame-src"),
        ("a source that brings a directive", {}, {"allow": {"frame-src": ["https:; script-src *"]}}, {}, "frame-src"),
        ("a source of a host that brings a directive", {}, {}, {"allow": {"img-src": ["https://a.example; script-src *"]}}, "img-src"),
        ("a setting it does not know", {}, {"host": {}}, {}, "host"),
        ("a script in the page", {"index.html": '<!doctype html><title>Shop</title><script type="module" src="shop.js"></script><script>let a;</script>'}, {}, {}, "<script>"),
        ("a style in the page", {"index.html": '<!doctype html><title>Shop</title><script type="module" src="shop.js"></script><style>a{}</style>'}, {}, {}, "<style>"),
        ("a handler in an element", {"index.html": '<!doctype html><title>Shop</title><script type="module" src="shop.js"></script><button onclick="go()">'}, {}, {}, "onclick"),
        ("a style in an element", {"index.html": '<!doctype html><title>Shop</title><script type="module" src="shop.js"></script><p style="color:red">'}, {}, {}, "style="),
        ("a page of a status that is not there", {}, {"statusPages": {"404": "gone.html"}}, {}, "gone.html"),
        ("the first page as that of a status", {}, {"statusPages": {"404": "index.html"}}, {}, "index.html"),
        ("a page of many statuses that would go over another file", {"fault.html": CODE_PAGE, "fault-404.html": GONE_PAGE}, {"statusPages": {"404": "fault.html"}}, {}, "fault-404.html"),
        ("a status that is no fault", {"gone.html": GONE_PAGE}, {"statusPages": {"200": "gone.html"}}, {}, "200"),
        ("a script in the page of a status", {"gone.html": GONE_PAGE + "<script>let a;</script>"}, {"statusPages": {"404": "gone.html"}}, {}, "<script>"),
        ("a link of a status page that depends on the asked address", {"gone.html": GONE_PAGE + '<a href="help.html">Help</a>'}, {"statusPages": {"404": "gone.html"}}, {}, "help.html"),
        ("a value that no page has a place for", {}, {}, {"values": {"service": "wss://api.example"}}, "service"),
        ("a value whose place is in a comment", {"index.html": '<!doctype html><title>Shop</title><!-- <meta name="service"> --><script type="module" src="shop.js"></script>'}, {}, {"values": {"service": "wss://api.example"}}, "service"),
        ("a host name in a script", {"parts/cart.js": 'export const cartUrl = "wss://Shop.example/cart";\n'}, {}, {}, "parts/cart.js names the host Shop.example"),
        ("a host name in a stylesheet", {"shop.css": ".logo { background: url(https://shop.example/logo.svg); }\n"}, {}, {}, "shop.css names the host shop.example"),
        ("a value that is no text", {"index.html": '<!doctype html><title>Shop</title><meta name="side"><script type="module" src="shop.js"></script>'}, {}, {"values": {"side": 1}}, "side"),
        ("a page that is not there", {"index.html": None}, {}, {}, "index.html")):
        buildRun, hostFolder = build_small("refused", fileTexts, settingParts, hostParts)
        check_equal((buildRun.returncode, expectedWord in buildRun.stderr, "Traceback" in buildRun.stderr, os.path.exists(hostFolder)), (1, True, False, False), "%s, %r" % (caseName, buildRun.stderr))
    buildRun, _ = build_small("refused", {"shop.js": 'import "./lib261/index.js";\nfetch(new URL("./i/shop.svg", import.meta.url));\n'})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "an address against the script is right")
    buildRun, _ = build_small("refused", {"parts/cart.js": 'export const shop = ["my-shop.example", "api.shop.example", "shop.example.org", "shop.examples"];\n'}, {"hosts": {"shop.example": {}, "shop": {}}})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "another name that holds the one of a host is right, and so is the word that a host with no dot has for a name")
    foreignFolder = os.path.join(workFolder, "foreign/out/shop.example")
    write_text(os.path.join(foreignFolder, "letter.txt"), "mine")
    buildRun, _ = build_small("foreign")
    check_equal((buildRun.returncode, names_under(foreignFolder)), (1, ["letter.txt"]), "a folder that no build made is left as it is")


shutil.rmtree(workFolder, ignore_errors=True)
try:
    for testCase in (what_stands_where, the_version_is_of_the_content, the_policy_of_a_host, a_page_for_a_status, one_page_for_many_statuses, the_versions_before, one_site_that_is_built_twice, the_values_of_a_host, a_site_from_its_variables, all_files_from_a_cdn, the_name_and_the_logo_of_a_site, the_font_and_the_colours_of_a_site, the_brand_of_a_site, the_files_at_a_fixed_address, the_policy_of_the_application, the_other_drawings_and_the_identity_of_a_site, the_applications_of_a_host, what_a_site_may_not_say, a_script_that_names_a_part_that_is_not_there, a_picture_of_another_size, what_the_build_refuses, the_example_for_two_hosts, a_policy_that_refuses_is_heard):
        try:
            testCase()
            reportLines.append("PASS " + testCase.__name__.replace("_", " "))
        except Exception as caseError:
            reportLines.append("FAIL %s: %s" % (testCase.__name__.replace("_", " "), " ".join(str(caseError).split())))
finally:
    shutil.rmtree(workFolder, ignore_errors=True)
print("\n".join(["FAIL" if any(reportLine.startswith("FAIL") for reportLine in reportLines) else "PASS", *reportLines]))
