#!/usr/bin/env python3
## build-application.py <settings file> <output folder> -- builds an application for each of its hosts, and compiles nothing. See docs/build.md.
## Writes `<output folder>/<host>/www`, the files to serve, and `<output folder>/<host>/headers.json`, what the host sends with them. Exits 1 with one line where something does not fit, and has then written nothing.

import base64
import fnmatch
import hashlib
import json
import os
import posixpath
import re
import shutil
import sys
import urllib.parse

SETTING_NAMES = {"name", "folder", "page", "worker", "libraries", "leaveOut", "hosts"}
HOST_SETTING_NAMES = {"libraries", "service", "allow"}
## where a file names another one: the text before the address, and the address
SCRIPT_ADDRESS = r"""(\b(?:from|import)\s*\(?\s*["'])([^"'\n]+)"""
ADDRESS_SHAPES = {
    ".html": re.compile(r"""(<(?:link|script|img|source)\b[^>]*?\s(?:href|src)=["'])([^"']+)|""" + SCRIPT_ADDRESS),
    ".js": re.compile(SCRIPT_ADDRESS),
    ".css": re.compile(r"""(\burl\(\s*["']?|@import\s+["'])([^"')]+)""")
}
## a browser reads such a text against the page, and the files of a script move away from it
PAGE_ADDRESS = re.compile(r"""["'`](\.{1,2}/[^"'`\n]+)["'`](?!\s*,\s*import\.meta\.url)""")
## what the policy of the page refuses, so that a browser would leave it out with no word on the page
INLINE_CODE = re.compile(r"""<script\b(?![^>]*\s(?:src=|type=["']application/(?:ld\+)?json))[^>]*>|<style\b[^>]*>|<[a-z][^<>]*?\s((?:on[a-z]+|style)=)""", re.I)


def stop_build(faultText):
    sys.exit("build-application.py: " + faultText)


def read_bytes(filePath):
    with open(filePath, "rb") as readFile:
        return readFile.read()


def hash_of(fileBytes):
    return "sha256-" + base64.b64encode(hashlib.sha256(fileBytes).digest()).decode()


if len(sys.argv) != 3:
    stop_build("give the settings file and the output folder")
settingsPath, outputFolder = (os.path.abspath(givenPath) for givenPath in sys.argv[1:])
try:
    buildSettings = json.loads(read_bytes(settingsPath))
except (OSError, ValueError) as readError:
    stop_build("%s: %s" % (settingsPath, readError))
unknownNames = [settingName for settingName in buildSettings if settingName not in SETTING_NAMES]
if unknownNames or not {"name", "hosts"} <= buildSettings.keys():
    stop_build("%s: %s" % (settingsPath, "no setting '%s' is known" % unknownNames[0] if unknownNames else "it needs `name` and `hosts`"))
appFolder = os.path.normpath(os.path.join(os.path.dirname(settingsPath), buildSettings.get("folder", ".")))
pageName, workerName = buildSettings.get("page", "index.html"), buildSettings.get("worker", buildSettings["name"] + "-worker.js")
if os.path.commonpath([appFolder, outputFolder]) == appFolder:
    stop_build("the output folder stands inside the application, %s" % outputFolder)

## the files of each library as its list has them, by path
libraryNames, libraryHashes, folderFiles, libraryFolders = {}, {}, {}, set()
for libraryRoot in (os.path.normpath(os.path.join(os.path.dirname(settingsPath), rootText)) for rootText in buildSettings.get("libraries", ["."])):
    for listFolder in sorted(os.listdir(libraryRoot)) if os.path.isdir(libraryRoot) else []:
        listPath = os.path.join(libraryRoot, listFolder, "library-files.txt")
        if os.path.isfile(listPath):
            for listLine in read_bytes(listPath).decode().splitlines():
                fileHash, listedName = listLine.split(" ", 1)
                libraryNames[os.path.join(libraryRoot, listedName)] = listedName
                libraryHashes[listedName] = fileHash
                folderFiles.setdefault(listedName.split("/")[0], []).append((os.path.join(libraryRoot, listedName), listedName))
                libraryFolders.add(os.path.join(libraryRoot, listedName.split("/")[0]))

leftOutShapes = [".*", "*.md", *buildSettings.get("leaveOut", [])]
is_left_out = lambda fileName: any(fnmatch.fnmatch(os.path.basename(fileName), leftOutShape) for leftOutShape in leftOutShapes)
ownPaths = {}
for folderPath, innerFolders, fileNames in os.walk(appFolder):
    innerFolders[:] = sorted(innerFolder for innerFolder in innerFolders if not innerFolder.startswith(".") and os.path.join(folderPath, innerFolder) not in libraryFolders)
    for fileName in sorted(fileNames):
        filePath = os.path.join(folderPath, fileName)
        if filePath != settingsPath and not is_left_out(fileName):
            ownPaths[filePath] = os.path.relpath(filePath, appFolder).replace(os.sep, "/")
pagePath = os.path.join(appFolder, pageName)
if pagePath not in ownPaths:
    stop_build("no page %s" % pagePath)
inlineMatch = INLINE_CODE.search(re.sub(r"<!--.*?-->", "", read_bytes(pagePath).decode(), flags=re.S))
if inlineMatch:
    stop_build("%s holds %s. Put it into a file of its own: the policy allows no code and no style in the page" % (pagePath, inlineMatch[1] or inlineMatch[0]))


## The file that an address in another file means: `(isLibrary, name, the query and the hash)`. None for an address of another kind.
def file_of(ownerPath, fileAddress):
    addressMatch = re.match(r"(?![a-z][a-z0-9+.-]*:|/|#|\?)([^?#]*)(.*)$", fileAddress, re.I | re.S)
    if not addressMatch or addressMatch[1].endswith("/") or addressMatch[1] in (".", ".."):
        return None
    filePath = os.path.normpath(os.path.join(os.path.dirname(ownerPath), urllib.parse.unquote(addressMatch[1])))
    if filePath in libraryNames:
        return True, libraryNames[filePath], addressMatch[2]
    if filePath in ownPaths:
        return False, ownPaths[filePath], addressMatch[2]
    ## a bare name in a script is one of an import map
    if ownerPath.endswith(".js") and not fileAddress.startswith("."):
        return None
    stop_build("%s names %s, which is not there" % (ownerPath, fileAddress))


ownTexts, usedFolders = {}, set()
for ownPath, ownName in ownPaths.items():
    addressShape = ADDRESS_SHAPES.get(os.path.splitext(ownPath)[1])
    if addressShape:
        ownTexts[ownName] = ownText = read_bytes(ownPath).decode()
        importPlaces = set()
        for addressMatch in addressShape.finditer(ownText):
            importPlaces.add(addressMatch.end())
            namedFile = file_of(ownPath, addressMatch[2] or addressMatch[4] if addressMatch.lastindex > 2 else addressMatch[2])
            if namedFile and namedFile[0]:
                usedFolders.add(namedFile[1].split("/")[0])
        for addressMatch in PAGE_ADDRESS.finditer(ownText) if ownPath.endswith(".js") else []:
            namedPath = os.path.normpath(os.path.join(os.path.dirname(ownPath), re.split(r"[?#]", addressMatch[1])[0]))
            if addressMatch.end(1) not in importPlaces and (namedPath in libraryNames or ownPaths.get(namedPath, pageName) not in (pageName, workerName)):
                stop_build("%s names %s against the page, which moves. Write new URL(\"%s\", import.meta.url)" % (ownPath, addressMatch[1], addressMatch[1]))
## a library may name another one
waitingFolders = sorted(usedFolders)
while waitingFolders:
    checkedFolder = waitingFolders.pop()
    for libraryPath, libraryName in folderFiles[checkedFolder]:
        libraryBytes = read_bytes(libraryPath) if os.path.isfile(libraryPath) else b""
        if hash_of(libraryBytes) != libraryHashes[libraryName]:
            stop_build("%s is not the file of its list, library-files.txt" % libraryPath)
        addressShape = ADDRESS_SHAPES.get(os.path.splitext(libraryPath)[1])
        for addressMatch in addressShape.finditer(libraryBytes.decode()) if addressShape and not is_left_out(libraryPath) else []:
            otherFolder = libraryNames.get(os.path.normpath(os.path.join(os.path.dirname(libraryPath), addressMatch[2] or "")), checkedFolder).split("/")[0]
            if otherFolder not in usedFolders:
                usedFolders.add(otherFolder)
                waitingFolders.append(otherFolder)
usedLibraryPaths = {libraryName: libraryPath for libraryPath, libraryName in sorted(libraryNames.items()) if libraryName.split("/")[0] in usedFolders and not is_left_out(libraryName)}

## a manifest keeps its address and those of its pictures: a browser asks about an application whose pictures change
stableNames = {pageName, workerName}
for ownPath, ownName in ownPaths.items():
    if ownName.endswith((".webmanifest", "/manifest.json")) or ownName == "manifest.json":
        stableNames.add(ownName)
        namedPictures = re.findall(r'"src"\s*:\s*"([^"]+)"', read_bytes(ownPath).decode())
        stableNames.update(namedFile[1] for namedFile in (file_of(ownPath, pictureAddress) for pictureAddress in namedPictures) if namedFile)
manifestNames = [stableName for stableName in sorted(stableNames) if stableName.endswith((".webmanifest", "manifest.json"))]
workerPath = os.path.join(appFolder, workerName) if os.path.join(appFolder, workerName) in ownPaths else next((libraryPath for libraryPath, libraryName in libraryNames.items() if libraryName.endswith("/mpa-worker.js")), None)
if workerPath is None:
    stop_build("no worker %s, and no library with mpa-worker.js" % workerName)
workerText = read_bytes(workerPath).decode()
if len(re.findall(r"^const APP_FILES = .*;$", workerText, re.M)) != 1:
    stop_build("%s has not the one line `const APP_FILES = …;`" % workerPath)

## every host is made whole before the first file is written
builtHosts = {}
for hostName, hostSettings in buildSettings["hosts"].items():
    if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?", hostName) or ".." in hostName:
        stop_build("'%s' is no name of a host" % hostName)
    unknownNames = [settingName for settingName in hostSettings if settingName not in HOST_SETTING_NAMES]
    if unknownNames:
        stop_build("%s: no setting '%s' of a host is known" % (hostName, unknownNames[0]))
    cdnAddress = hostSettings.get("libraries", "")
    if cdnAddress and not re.match(r"(https://|http://(127\.0\.0\.1|localhost)[:/]).*/$", cdnAddress):
        stop_build("%s: the address of the libraries begins with https:// and ends with /, not %s" % (hostName, cdnAddress))
    if os.path.exists(os.path.join(outputFolder, hostName)) and not os.path.isfile(os.path.join(outputFolder, hostName, "headers.json")):
        stop_build("%s is of no build, and stays as it is" % os.path.join(outputFolder, hostName))

    ## `\0` stands for the version until all is known that it is made of
    def move_addresses(ownName):
        ownPath, ownPlace = os.path.join(appFolder, ownName), posixpath.dirname(ownName if ownName == pageName else "\0/" + ownName)

        def move_address(addressMatch):
            textBefore, fileAddress = [matchPart for matchPart in addressMatch.groups() if matchPart is not None]
            namedFile = file_of(ownPath, fileAddress)
            if namedFile is None or not namedFile[0] and namedFile[1] in (pageName, workerName, *manifestNames):
                return addressMatch[0]
            isLibrary, fileName, addressRest = namedFile
            if isLibrary and cdnAddress:
                return textBefore + cdnAddress + fileName + addressRest
            movedAddress = posixpath.relpath("\0/" + fileName, ownPlace or ".")
            return textBefore + (movedAddress if movedAddress.startswith(".") else "./" + movedAddress) + addressRest

        return ADDRESS_SHAPES[os.path.splitext(ownName)[1]].sub(move_address, ownTexts[ownName])

    movedFiles = {ownName: move_addresses(ownName).encode() if ownName in ownTexts else read_bytes(ownPath) for ownPath, ownName in ownPaths.items() if ownName not in (pageName, workerName, *manifestNames)}
    if not cdnAddress:
        movedFiles.update({libraryName: read_bytes(libraryPath) for libraryName, libraryPath in usedLibraryPaths.items()})
    pageText = move_addresses(pageName)
    if cdnAddress:
        ## what the page takes from another host, it takes by its hash
        def add_integrity(tagMatch):
            libraryName = tagMatch[2]
            return tagMatch[0] if libraryName not in libraryHashes or " integrity=" in tagMatch[0] else '%s integrity="%s" crossorigin="anonymous">' % (tagMatch[0][:-1], libraryHashes[libraryName])

        pageText = re.sub(r"""<(link|script)\b[^>]*?["']%s([^"'?#]+)["'][^>]*>""" % re.escape(cdnAddress), add_integrity, pageText)
    stableFiles = {stableName: read_bytes(os.path.join(appFolder, stableName)) for stableName in sorted(stableNames - {pageName, workerName})}
    fileHashes = {"./\0/" + fileName: hash_of(fileBytes) for fileName, fileBytes in movedFiles.items()}
    fileHashes.update({"./" + manifestName: hash_of(stableFiles[manifestName]) for manifestName in manifestNames})
    if cdnAddress:
        fileHashes.update({cdnAddress + libraryName: libraryHashes[libraryName] for libraryName in usedLibraryPaths})
    versionName = "v" + hashlib.sha256("\n".join([pageText, workerText, *("%s %s" % hashRow for hashRow in sorted(fileHashes.items()))]).encode()).hexdigest()[:12]
    pageBytes = pageText.replace("\0", versionName).encode()
    pageAddress = "./" if pageName == "index.html" else "./" + pageName
    appFiles = {"name": buildSettings["name"], "version": versionName, "files": {pageAddress: hash_of(pageBytes), **{fileAddress.replace("\0", versionName): fileHash for fileAddress, fileHash in sorted(fileHashes.items())}}}

    ownSources = ["'self'", *([cdnAddress] if cdnAddress else [])]
    pagePolicy = {
        "default-src": ["'none'"], "script-src": [*ownSources], "style-src": [*ownSources], "img-src": [*ownSources], "font-src": [*ownSources],
        "connect-src": [*ownSources, *hostSettings.get("service", [])], "manifest-src": ["'self'"], "worker-src": ["'self'"],
        "base-uri": ["'none'"], "form-action": ["'self'"], "frame-ancestors": ["'self'"]
    }
    for directiveName, moreSources in hostSettings.get("allow", {}).items():
        pagePolicy[directiveName] = [knownSource for knownSource in pagePolicy.get(directiveName, []) if knownSource != "'none'"] + moreSources
    headers_with = lambda cacheRule, policyText=None: {"Cache-Control": cacheRule, "X-Content-Type-Options": "nosniff", **({"Content-Security-Policy": policyText} if policyText else {})}
    pageHeaders = headers_with("no-cache", "; ".join("%s %s" % (directiveName, " ".join(sourceList)) for directiveName, sourceList in pagePolicy.items()))
    hostHeaders = {
        pageAddress: pageHeaders, pageName: pageHeaders,
        workerName: headers_with("no-cache", "default-src 'none'; script-src 'self'; connect-src " + " ".join(ownSources)),
        **{manifestName: headers_with("no-cache") for manifestName in manifestNames},
        versionName + "/": headers_with("public, max-age=31536000, immutable")
    }
    builtHosts[hostName] = hostHeaders, {
        pageName: pageBytes, workerName: re.sub(r"^const APP_FILES = .*;$", lambda lineMatch: "const APP_FILES = %s;" % json.dumps(appFiles), workerText, flags=re.M).encode(),
        **stableFiles, **{versionName + "/" + fileName: fileBytes for fileName, fileBytes in movedFiles.items()}
    }

for hostName, (hostHeaders, servedFiles) in builtHosts.items():
    hostFolder = os.path.join(outputFolder, hostName)
    shutil.rmtree(hostFolder, ignore_errors=True)
    for servedName, servedBytes in servedFiles.items():
        servedPath = os.path.join(hostFolder, "www", servedName)
        os.makedirs(os.path.dirname(servedPath), exist_ok=True)
        with open(servedPath, "wb") as servedFile:
            servedFile.write(servedBytes)
    with open(os.path.join(hostFolder, "headers.json"), "w", encoding="utf-8") as headersFile:
        headersFile.write(json.dumps(hostHeaders, indent="\t") + "\n")
    print("%s: %d files" % (hostName, len(servedFiles)))
