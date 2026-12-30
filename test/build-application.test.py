#!/usr/bin/env python3
## build-application.test.py -- builds the example for two hosts, serves what came out with its headers, and opens it in the WebKit of macOS.
## Run by run-tests.py. The first line is PASS or FAIL, then comes a line a case. `BUILD_APPLICATION=<file>` runs the cases on another copy of the build.

import base64
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading

testFolder = os.path.dirname(os.path.abspath(__file__))
projectFolder = os.path.dirname(testFolder)
webFolder = os.path.dirname(projectFolder)
buildFile = os.environ.get("BUILD_APPLICATION", os.path.join(projectFolder, "build-application.py"))
## `*.tmp` is in no repository
workFolder = os.path.join(testFolder, "build-application.tmp")
reportLines = []


def check_equal(actualValue, expectedValue, checkedMatter):
    if actualValue != expectedValue:
        raise AssertionError("%s: expected %r, got %r" % (checkedMatter, expectedValue, actualValue))


def write_text(filePath, fileText):
    os.makedirs(os.path.dirname(filePath), exist_ok=True)
    with open(filePath, "w", encoding="utf-8") as writtenFile:
        writtenFile.write(fileText)


def read_text(filePath):
    with open(filePath, encoding="utf-8") as readFile:
        return readFile.read()


def hash_of(fileBytes):
    return "sha256-" + base64.b64encode(hashlib.sha256(fileBytes).digest()).decode()


def names_under(folderPath):
    return sorted(os.path.relpath(os.path.join(innerPath, fileName), folderPath) for innerPath, _, fileNames in os.walk(folderPath) for fileName in fileNames)


## A small application of its own, for what the example does not have. Gives the run of its build.
def build_small(caseName, fileTexts={}, settingParts={}, hostParts={}):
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
    buildRun = subprocess.run([sys.executable, "-B", buildFile, os.path.join(smallFolder, "application-build.json"), os.path.join(workFolder, caseName, "out")], capture_output=True, text=True)
    return buildRun, os.path.join(workFolder, caseName, "out", "shop.example")


def read_files(hostFolder, workerName):
    return json.loads(re.search(r"^const APP_FILES = (.*);$", read_text(os.path.join(hostFolder, "www", workerName)), re.M).group(1))


class HostHandler(http.server.SimpleHTTPRequestHandler):
    ## what the policy refused, as the browser tells it
    refusedMatters = []
    hostHeaders = {}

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


def start_server(servedFolder, hostHeaders={}):
    ownHandler = type("OwnHandler", (HostHandler,), {"hostHeaders": hostHeaders, "refusedMatters": []})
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


def open_built(hostFolder):
    write_text(os.path.join(hostFolder, "www", "check.html"), CHECK_PAGE)
    hostPort, refusedMatters = start_server(os.path.join(hostFolder, "www"), json.loads(read_text(os.path.join(hostFolder, "headers.json"))))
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
    exampleSettings["hosts"] = {"own.example": {}, "shared.example": {"libraries": "http://127.0.0.1:%d/" % cdnPort}}
    write_text(os.path.join(workFolder, "example.json"), json.dumps(exampleSettings))
    buildRun = subprocess.run([sys.executable, "-B", buildFile, os.path.join(workFolder, "example.json"), os.path.join(workFolder, "example")], capture_output=True, text=True)
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "the build")
    for hostName in exampleSettings["hosts"]:
        pageLines, refusedMatters = open_built(os.path.join(workFolder, "example", hostName))
        check_equal(pageLines, ["PASS", "PASS each file of the list has its hash ", "PASS the application starts and shows its sign-in", "PASS its words are there"], hostName)
        check_equal(refusedMatters, [], "what the policy refused at " + hostName)
    sharedNames = names_under(os.path.join(workFolder, "example/shared.example/www"))
    check_equal([sharedName for sharedName in sharedNames if "261" in sharedName], [], "no library is copied where a CDN has it")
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


def what_the_build_refuses():
    for caseName, fileTexts, settingParts, hostParts, expectedWord in (
        ("a file that is not there", {"shop.css": ".logo { background: url(i/gone.svg); }"}, {}, {}, "i/gone.svg"),
        ("a library that is not as its list says", {"lib261/library-files.txt": "sha256-AAAA lib261/index.js\n"}, {}, {}, "lib261/index.js"),
        ("an address against the page", {"shop.js": 'import "./lib261/index.js";\nfetch("./i/shop.svg");\n'}, {}, {}, "import.meta.url"),
        ("a CDN with no https", {}, {}, {"libraries": "http://cdn.example/"}, "https"),
        ("a host that is no name", {}, {"hosts": {"../up": {}}}, {}, "../up"),
        ("a setting it does not know", {}, {"host": {}}, {}, "host"),
        ("a script in the page", {"index.html": '<!doctype html><title>Shop</title><script type="module" src="shop.js"></script><script>let a;</script>'}, {}, {}, "<script>"),
        ("a style in the page", {"index.html": '<!doctype html><title>Shop</title><script type="module" src="shop.js"></script><style>a{}</style>'}, {}, {}, "<style>"),
        ("a handler in an element", {"index.html": '<!doctype html><title>Shop</title><script type="module" src="shop.js"></script><button onclick="go()">'}, {}, {}, "onclick"),
        ("a style in an element", {"index.html": '<!doctype html><title>Shop</title><script type="module" src="shop.js"></script><p style="color:red">'}, {}, {}, "style="),
        ("a page that is not there", {"index.html": None}, {}, {}, "index.html")):
        buildRun, hostFolder = build_small("refused", fileTexts, settingParts, hostParts)
        check_equal((buildRun.returncode, expectedWord in buildRun.stderr, "Traceback" in buildRun.stderr, os.path.exists(hostFolder)), (1, True, False, False), "%s, %r" % (caseName, buildRun.stderr))
    buildRun, _ = build_small("refused", {"shop.js": 'import "./lib261/index.js";\nfetch(new URL("./i/shop.svg", import.meta.url));\n'})
    check_equal((buildRun.returncode, buildRun.stderr), (0, ""), "an address against the script is right")
    foreignFolder = os.path.join(workFolder, "foreign/out/shop.example")
    write_text(os.path.join(foreignFolder, "letter.txt"), "mine")
    buildRun, _ = build_small("foreign")
    check_equal((buildRun.returncode, names_under(foreignFolder)), (1, ["letter.txt"]), "a folder that no build made is left as it is")


shutil.rmtree(workFolder, ignore_errors=True)
try:
    for testCase in (what_stands_where, the_version_is_of_the_content, the_policy_of_a_host, what_the_build_refuses, the_example_for_two_hosts, a_policy_that_refuses_is_heard):
        try:
            testCase()
            reportLines.append("PASS " + testCase.__name__.replace("_", " "))
        except Exception as caseError:
            reportLines.append("FAIL %s: %s" % (testCase.__name__.replace("_", " "), " ".join(str(caseError).split())))
finally:
    shutil.rmtree(workFolder, ignore_errors=True)
print("\n".join(["FAIL" if any(reportLine.startswith("FAIL") for reportLine in reportLines) else "PASS", *reportLines]))
