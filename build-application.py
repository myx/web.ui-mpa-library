#!/usr/bin/env python3
## build-application.py <settings file> <output folder> -- builds an application for each of its hosts, and compiles nothing. See docs/build.md.
## Writes `<output folder>/<host>/www`, the files to serve, `<output folder>/<host>/headers.json`, what the host sends with them, and `status-pages.json` beside it where pages of a status are named. Exits 1 with one line where something does not fit, and has then written nothing.

import base64
import fnmatch
import hashlib
import html
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import urllib.parse

SETTING_NAMES = {"name", "folder", "page", "worker", "libraries", "leaveOut", "statusPages", "fixedFiles", "allow", "prefix", "hosts"}
HOST_SETTING_NAMES = {"cdn", "libraries", "service", "allow", "values", "versions"}
## what a site says in `<prefix>_<ending>`: the shape of a value, and that shape in words. PAGE is for the one who starts the build
SITE_ORIGIN = r"https://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:[0-9]+)?"
## an address of this machine is for a test
SITE_FOLDER = ("(" + SITE_ORIGIN + r"|http://(127\.0\.0\.1|localhost)(:[0-9]+)?)/([A-Za-z0-9._~/-]*/)?", "an address that begins with https:// and ends with /")
SITE_TEXT, SITE_COLOUR = r"""[^|&<>"'\\\x00-\x1f\x7f]{1,%d}""", ("#[0-9A-Fa-f]{6}", "# and six hex digits")
SITE_SETTINGS = {
    "PAGE": (".*", ""),
    "DOMAIN": (r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?", "a host name in small letters"),
    "CDN": SITE_FOLDER, "LIBRARIES": SITE_FOLDER,
    "SERVICE": (SITE_ORIGIN.replace("https", "(https|wss)", 1) + r"(/\S*)?", "an address that begins with https:// or wss://"),
    **{endingName: (SITE_TEXT % mostLetters, "one line of at most %d letters with none of | & < > \" ' \\" % mostLetters) for endingName, mostLetters in (("NAME", 40), ("SHORT", 12), ("ABOUT", 200))},
    "COLOUR": SITE_COLOUR, "BACKGROUND": SITE_COLOUR, "BACK": SITE_COLOUR, "FRONT": SITE_COLOUR, "PANE": SITE_COLOUR, "INK": SITE_COLOUR,
    "LANGUAGE": ("[a-z]+", "a language in small letters"), "LOOK": ("[a-z0-9-]+", "a style in small letters"),
    "MARK": (r".+\.svg", "the path of an .svg file"),
    "IDENTITY": (r"/(?!/)[^\s\\]*", "an address of the site that begins with one /"),
    "FONT": (r".+/[A-Za-z0-9._-]+\.(woff2?|ttf|otf)", "the path of a .woff2, .woff, .ttf or .otf file in a folder of its own, its name of letters, digits, dots and dashes"),
    "SATURATION": ("100|[1-9]?[0-9]", "a whole number from 0 to 100"),
    "VERSIONS": (r"[^\s\\]+", "the path of one folder")
}
## the programs of MLT that change the style of the page, in their order, and the variable of each for an ending. 100 per cent changes nothing
STYLE_STEPS = (("saturate-style.awk", {"SATURATION": "STYLE_SATURATION"}), ("brand-style.awk", {"BACK": "BRAND_BACK", "FRONT": "BRAND_FRONT", "PANE": "BRAND_PANE", "INK": "BRAND_INK"}))
## the `<meta>` tags that an ending fills, so no value of a site does
META_ENDINGS = {"service": "SERVICE", "application-name": "NAME", "apple-mobile-web-app-title": "SHORT", "description": "ABOUT", "theme-color": "COLOUR"}
VALUE_SHAPE = SITE_SETTINGS["ABOUT"]
## the lists, with commas or line breaks between the origins, and the part of the policy that each one opens
SITE_DIRECTIVES = {"FRAMES": "frame-src", "IMAGES": "img-src", "CONNECTS": "connect-src", "SCRIPTS": "script-src", "STYLES": "style-src"}
## where a file names another one: the text before the address, and the address
SCRIPT_ADDRESS = r"""(\b(?:from|import)\s*\(?\s*["'])([^"'\n]+)"""
ADDRESS_SHAPES = {
    ".html": re.compile(r"""(<(?:link|script|img|source)\b[^>]*?\s(?:href|src)=["'])([^"']+)|""" + SCRIPT_ADDRESS),
    ".js": re.compile(SCRIPT_ADDRESS),
    ".css": re.compile(r"""(\burl\(\s*["']?|@import\s+["'])([^"')]+)""")
}
## a script that takes parts of another one: the default part, the list of the others, and the address
TAKEN_PARTS = re.compile(r"""^[ \t]*(?:import|export)\s*(?:([\w$]+)\s*,?\s*)?(?:\{([^}]*)\}\s*)?from\s*["']([^"'\n]+)["']""", re.M)
## what a script exports: a list, all of another script, the default part, or one that it declares. Each word of a `const` is taken for a name, so a form that is not read here stops no build
EXPORTED_PARTS = re.compile(r"""\bexport\s*(?:\{([^}]*)\}|\*\s*(?:as\s+([\w$]+)|from\s*["']([^"'\n]+)["'])|(default)\b|(?:async\s+)?(?:function\s*\*?|class)\s*([\w$]+)|(?:const|let|var)\b(?=([^;]*)))""")
## a browser reads such a text against the page, and the files of a script move away from it
PAGE_ADDRESS = re.compile(r"""["'`](\.{1,2}/[^"'`\n]+)["'`](?!\s*,\s*import\.meta\.url)""")
## what the policy of the page refuses, so that a browser would leave it out with no word on the page
INLINE_CODE = re.compile(r"""<script\b(?![^>]*\s(?:src=|type=["']application/(?:ld\+)?json))[^>]*>|<style\b[^>]*>|<[a-z][^<>]*?\s((?:on[a-z]+|style)=)""", re.I)
## a comment is matched first, so a tag inside one is no place for a value
META_TAG = re.compile(r"""<!--.*?-->|<meta\b(?:[^>"']|"[^"]*"|'[^']*')*>""", re.I | re.S)
## what is read in a page, and may hold a name or a status
READ_TEXT = re.compile(r""">[^<]*|\s(?:alt|title|content|aria-label)=(?:"[^"]*"|'[^']*')""")
## what a browser reads against the address that was asked for
ASKED_ADDRESS = re.compile(r"""\s(?:href|src|action|poster)=["'](?![a-z][a-z0-9+.-]*:|[/#"'])([^"']+)""", re.I)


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
if unknownNames or "name" not in buildSettings or not {"hosts", "prefix"} & buildSettings.keys():
    stop_build("%s: %s" % (settingsPath, "no setting '%s' is known" % unknownNames[0] if unknownNames else "it needs `name`, and `hosts` or `prefix`"))
sitePrefix = buildSettings.get("prefix", "")
if sitePrefix and not re.fullmatch("[A-Z][A-Z0-9_]*[A-Z0-9]", sitePrefix):
    stop_build("%s: the prefix is of capitals, digits and _, not %s" % (settingsPath, sitePrefix))
siteTexts = {variableName[len(sitePrefix) + 1:]: variableText for variableName, variableText in sorted(os.environ.items()) if sitePrefix and variableText and variableName.startswith(sitePrefix + "_")}
if "DOMAIN" in siteTexts:
    siteSources, siteValues = {}, {}
    for endingName, siteText in siteTexts.items():
        if endingName in SITE_DIRECTIVES:
            originShape = SITE_ORIGIN.replace("https", "(https|wss)", 1) if endingName == "CONNECTS" else SITE_ORIGIN
            siteSources[SITE_DIRECTIVES[endingName]] = list(dict.fromkeys(filter(None, re.split(r"[,\s]+", siteText))))
            wrongOrigins = [originText for originText in siteSources[SITE_DIRECTIVES[endingName]] if not re.fullmatch(originShape, originText)]
            if wrongOrigins:
                stop_build("%s_%s takes %shttps:// and a host in small letters, with no path, not %s" % (sitePrefix, endingName, "wss:// or " if endingName == "CONNECTS" else "", wrongOrigins[0]))
            if endingName == "SCRIPTS":
                print("build-application.py: %s_SCRIPTS lets the page run scripts of %s" % (sitePrefix, " ".join(siteSources["script-src"])), file=sys.stderr)
        elif endingName.startswith("VALUE_"):
            valueName = endingName[6:].lower().replace("_", "-")
            if valueName in META_ENDINGS or not re.fullmatch(VALUE_SHAPE[0], siteText):
                stop_build("%s_%s is %s" % (sitePrefix, endingName, "said with %s_%s" % (sitePrefix, META_ENDINGS[valueName]) if valueName in META_ENDINGS else "%s, not %s" % (VALUE_SHAPE[1], siteText)))
            siteValues[valueName] = siteText
        elif endingName not in SITE_SETTINGS:
            print("build-application.py: %s_%s is no setting of a site, and changes nothing" % (sitePrefix, endingName), file=sys.stderr)
        elif not re.fullmatch(SITE_SETTINGS[endingName][0], siteText):
            stop_build("%s_%s is %s, not %s" % (sitePrefix, endingName, SITE_SETTINGS[endingName][1], siteText))
    serviceAddress = siteTexts.get("SERVICE")
    buildSettings["hosts"] = {siteTexts["DOMAIN"]: {
        "cdn": siteTexts.get("CDN", ""), "libraries": siteTexts.get("LIBRARIES", ""), "allow": siteSources,
        "values": {**siteValues, **({"service": serviceAddress} if serviceAddress else {})},
        **({"service": ["/".join(serviceAddress.split("/")[:3])]} if serviceAddress else {}),
        **({"versions": os.path.join(os.environ.get("MDSC_SOURCE", ""), siteTexts["VERSIONS"])} if "VERSIONS" in siteTexts else {})
    }}
elif siteTexts or not buildSettings.get("hosts"):
    stop_build("%s_DOMAIN, the host name of the site, is not set" % sitePrefix if sitePrefix else "%s: `hosts` names no host" % settingsPath)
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
## the versions before are served as they are, also where they stand inside the application
otherFolders = libraryFolders | {os.path.normpath(os.path.join(os.path.dirname(settingsPath), hostSettings["versions"])) for hostSettings in buildSettings["hosts"].values() if "versions" in hostSettings}
ownPaths = {}
for folderPath, innerFolders, fileNames in os.walk(appFolder):
    innerFolders[:] = sorted(innerFolder for innerFolder in innerFolders if not innerFolder.startswith(".") and os.path.join(folderPath, innerFolder) not in otherFolders)
    for fileName in sorted(fileNames):
        filePath = os.path.join(folderPath, fileName)
        if filePath != settingsPath and not is_left_out(fileName):
            ownPaths[filePath] = os.path.relpath(filePath, appFolder).replace(os.sep, "/")
pagePath = os.path.join(appFolder, pageName)
if pagePath not in ownPaths:
    stop_build("no page %s" % pagePath)
statusPages = buildSettings.get("statusPages", {})
for statusCode, statusName in statusPages.items():
    if not re.fullmatch("[45][0-9][0-9]", statusCode):
        stop_build("statusPages: '%s' is no status of a fault, such as 404" % statusCode)
    if statusName == pageName or not statusName.endswith(".html") or os.path.join(appFolder, statusName) not in ownPaths:
        stop_build("statusPages: %s needs an .html file of its own, and %s is none" % (statusCode, statusName))
shownTexts = {shownName: read_bytes(os.path.join(appFolder, shownName)).decode() for shownName in [pageName, *statusPages.values()]}
## a page that says its status is one page for each of its statuses
for manyName in list(shownTexts)[1:]:
    codeMatch = re.search(r"""<[^!<>][^<>]*\sdata-status=["']([0-9]+)["']""", shownTexts[manyName])
    if codeMatch:
        manyText = shownTexts.pop(manyName)
        del ownPaths[os.path.join(appFolder, manyName)]
        for statusCode in [statusCode for statusCode, statusName in statusPages.items() if statusName == manyName]:
            codeName = "%s-%s.html" % (manyName[:-5], statusCode)
            if os.path.join(appFolder, codeName) in ownPaths:
                stop_build("statusPages: %s gives %s for %s, and the application has a file of that name" % (manyName, codeName, statusCode))
            ownPaths[os.path.join(appFolder, codeName)] = statusPages[statusCode] = codeName
            shownTexts[codeName] = re.sub(r"""(\sdata-status=["'])%s(?=["'])""" % codeMatch[1], lambda placeMatch: placeMatch[1] + statusCode, READ_TEXT.sub(lambda textMatch: re.sub(r"(?<!\w)%s(?!\w)" % codeMatch[1], statusCode, textMatch[0]), manyText))
statusNames, fixedFiles = set(statusPages.values()), buildSettings.get("fixedFiles", [])
for fixedName in fixedFiles:
    if fixedName in (*shownTexts, workerName) or os.path.join(appFolder, fixedName) not in ownPaths:
        stop_build("fixedFiles: %s %s" % (fixedName, "keeps its address without that" if fixedName in (*shownTexts, workerName) else "is no file of the application"))
shownTexts.update({fixedName: read_bytes(os.path.join(appFolder, fixedName)).decode() for fixedName in fixedFiles if fixedName.endswith(".html")})
shownNames = list(shownTexts)
for shownName, shownText in shownTexts.items():
    inlineMatch = INLINE_CODE.search(re.sub(r"<!--.*?-->", "", shownText, flags=re.S))
    if inlineMatch:
        stop_build("%s holds %s. Put it into a file of its own: the policy allows no code and no style in the page" % (os.path.join(appFolder, shownName), inlineMatch[1] or inlineMatch[0]))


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


## what the site has in place of a file of the application, or beside them, by the name of that file, and where its pictures come from
siteFiles, sitePictures = {}, {}
if siteTexts:
    sourceFolder = os.environ.get("MDSC_SOURCE") or os.path.dirname(settingsPath)
    firstText = shownTexts[pageName]
    titleMatch = re.search(r"<title>\s*([^<]*?)\s*</title>", firstText, re.I)
    if "NAME" in siteTexts and not (titleMatch and titleMatch[1]):
        stop_build("%s_NAME has no place: %s has no <title>, which holds the name of the application" % (sitePrefix, pagePath))
    goneNames = set()
    if "MARK" in siteTexts:
        markMatch = re.search(r"""<link\b(?=[^>]*\srel=["']icon["'])[^>]*?\shref=["']([^"']+\.svg)["']""", firstText, re.I)
        if not markMatch:
            stop_build("%s_MARK has no place: %s names no .svg with <link rel=\"icon\">" % (sitePrefix, pagePath))
        markStem = file_of(pagePath, markMatch[1])[1][:-4]
        siteStem = os.path.join(sourceFolder, siteTexts["MARK"])[:-4]
        if not os.path.isfile(siteStem + ".svg"):
            stop_build("%s_MARK names %s.svg, which is not there" % (sitePrefix, siteStem))
        for ownPath, ownName in list(ownPaths.items()):
            if ownName in (markStem + ".svg", "favicon.ico") or ownName.startswith(markStem + "-") and ownName.endswith((".png", ".svg")):
                sitePath = siteStem + (".ico" if ownName == "favicon.ico" else ownName[len(markStem):])
                if os.path.isfile(sitePath):
                    siteFiles[ownName], sitePictures[ownName] = read_bytes(sitePath), sitePath
                elif ownName.endswith(".svg"):
                    print("build-application.py: %s_MARK has no %s beside it, and the logo stands in its place" % (sitePrefix, os.path.basename(sitePath)), file=sys.stderr)
                    siteFiles[ownName] = read_bytes(siteStem + ".svg")
                else:
                    print("build-application.py: %s_MARK has no %s beside it, and that icon is left out" % (sitePrefix, os.path.basename(sitePath)), file=sys.stderr)
                    goneNames.add(ownName)
    if "FONT" in siteTexts:
        fontFolder, fontName = os.path.split(os.path.join(sourceFolder, siteTexts["FONT"]))
        if not os.path.isfile(os.path.join(fontFolder, fontName)):
            stop_build("%s_FONT names %s, which is not there" % (sitePrefix, os.path.join(fontFolder, fontName)))
        siteFiles.update({"site-font/" + fileName: read_bytes(os.path.join(fontFolder, fileName)) for fileName in sorted(os.listdir(fontFolder)) if not fileName.startswith(".") and os.path.isfile(os.path.join(fontFolder, fileName))})
        siteFiles["site-font/site-font.css"] = ('@font-face { font-family: "Site font"; src: url("%s"); font-weight: 100 900; }\n:root { --ui-font: "Site font", system-ui, sans-serif; }\n' % fontName).encode()
        ownPaths.update({os.path.join(appFolder, fileName): fileName for fileName in siteFiles if fileName.startswith("site-font/")})
    for shownName in shownNames:
        shownPath = os.path.join(appFolder, shownName)
        shownText = shownTexts[shownName]
        for endingName, addressShape in (("LOOK", r"""((?:href|src)=["'][^"']*\bmlt-style-)[a-z0-9-]+(\.css)"""), ("LANGUAGE", r"""((?:href|src)=["'][^"']*-lang-)[a-z]+(\.css)""")):
            if endingName in siteTexts:
                shownText, changeCount = re.subn(addressShape, lambda addressMatch: addressMatch[1] + siteTexts[endingName] + addressMatch[2], shownText)
                wrongAddresses = [fileAddress for fileAddress in re.findall(r"""(?:href|src)=["']([^"']*-%s\.css)""" % siteTexts[endingName], shownText) if not os.path.isfile(os.path.join(os.path.dirname(shownPath), fileAddress))]
                if wrongAddresses or not changeCount and endingName == "LOOK" and shownName == pageName:
                    stop_build("%s_%s is %s, and %s" % (sitePrefix, endingName, siteTexts[endingName], "there is no %s" % wrongAddresses[0] if wrongAddresses else "%s names no mlt-style-….css" % shownPath))
        if "LANGUAGE" in siteTexts:
            shownText = re.sub(r"""(<html\b[^>]*?\slang=["'])[^"']*""", lambda langMatch: langMatch[1] + siteTexts["LANGUAGE"], shownText, count=1, flags=re.I)
        ## the name stands in what is read, never in a name that the code knows
        if "NAME" in siteTexts:
            shownText = READ_TEXT.sub(lambda textMatch: re.sub(r"(?<!\w)%s(?!\w)" % re.escape(titleMatch[1]), siteTexts["NAME"], textMatch[0]), shownText)
        if "FONT" in siteTexts:
            sheetEnds = [linkMatch.end() for linkMatch in re.finditer(r"""<link\b(?=[^>]*\srel=["']stylesheet["'])[^>]*>""", shownText, re.I)]
            if not sheetEnds and shownName == pageName:
                stop_build("%s_FONT has no place: %s names no stylesheet" % (sitePrefix, shownPath))
            if sheetEnds:
                shownText = '%s<link rel="stylesheet" href="%s">%s' % (shownText[:sheetEnds[-1]], posixpath.relpath("site-font/site-font.css", posixpath.dirname(shownName) or "."), shownText[sheetEnds[-1]:])
        shownTexts[shownName] = re.sub(r"""<link\b[^>]*?\shref=["']([^"']+)["'][^>]*>""", lambda linkMatch: "" if goneNames and (file_of(shownPath, linkMatch[1]) or (0, ""))[1] in goneNames else linkMatch[0], shownText, flags=re.I)
    for goneName in goneNames:
        del ownPaths[os.path.join(appFolder, goneName)]
    fixedFiles = [fixedName for fixedName in fixedFiles if fixedName not in goneNames]

## a name with no dot is a plain word too, so it is not looked for
HOST_NAME = re.compile(r"(?<![\w.-])(?:%s)(?![\w-]|\.\w)" % "|".join([re.escape(hostName) for hostName in buildSettings["hosts"] if "." in hostName] or ["(?!)"]), re.I)
ownTexts, usedFolders, scriptTexts = {}, set(), {}
for ownPath, ownName in ownPaths.items():
    addressShape = ADDRESS_SHAPES.get(os.path.splitext(ownPath)[1])
    if addressShape:
        ownTexts[ownName] = ownText = shownTexts.get(ownName) or (siteFiles[ownName] if ownName in siteFiles else read_bytes(ownPath)).decode()
        hostMatch = not ownPath.endswith(".html") and HOST_NAME.search(ownText)
        if hostMatch:
            stop_build("%s names the host %s, and the file is the same for every host. Put the name into the `values` of the host" % (ownPath, hostMatch[0]))
        if ownPath.endswith(".js"):
            scriptTexts[ownPath] = ownText
        importPlaces = set()
        for addressMatch in addressShape.finditer(ownText):
            importPlaces.add(addressMatch.end())
            namedFile = file_of(ownPath, addressMatch[2] or addressMatch[4] if addressMatch.lastindex > 2 else addressMatch[2])
            if namedFile and namedFile[0]:
                usedFolders.add(namedFile[1].split("/")[0])
        for addressMatch in PAGE_ADDRESS.finditer(ownText) if ownPath.endswith(".js") else []:
            namedPath = os.path.normpath(os.path.join(os.path.dirname(ownPath), re.split(r"[?#]", addressMatch[1])[0]))
            if addressMatch.end(1) not in importPlaces and (namedPath in libraryNames or ownPaths.get(namedPath, pageName) not in (*shownNames, *fixedFiles, workerName)):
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
        if libraryPath.endswith(".js") and not is_left_out(libraryPath):
            scriptTexts[libraryPath] = libraryBytes.decode()
        for addressMatch in addressShape.finditer(libraryBytes.decode()) if addressShape and not is_left_out(libraryPath) else []:
            otherFolder = libraryNames.get(os.path.normpath(os.path.join(os.path.dirname(libraryPath), addressMatch[2] or "")), checkedFolder).split("/")[0]
            if otherFolder not in usedFolders:
                usedFolders.add(otherFolder)
                waitingFolders.append(otherFolder)
usedLibraryPaths = {libraryName: libraryPath for libraryPath, libraryName in sorted(libraryNames.items()) if libraryName.split("/")[0] in usedFolders and not is_left_out(libraryName)}

path_of = lambda ownerPath, fileAddress: os.path.normpath(os.path.join(os.path.dirname(ownerPath), urllib.parse.unquote(re.split(r"[?#]", fileAddress)[0])))
## one name that a script does not export, and no browser starts the application
## the names of a list in braces, on the side of its `as` that is asked for: 0 or -1
names_in = lambda listText, nameSide: [re.split(r"\s+as\s+", partText.strip())[nameSide] for partText in re.sub(r"//[^\n]*|/\*.*?\*/", " ", listText, flags=re.S).split(",") if partText.strip()]
exportedNames, passedScripts = {}, {}
for scriptPath, scriptText in scriptTexts.items():
    exportedNames[scriptPath], passedScripts[scriptPath] = set(), []
    for listText, wholeName, passedAddress, defaultName, declaredName, constText in EXPORTED_PARTS.findall(scriptText):
        exportedNames[scriptPath].update(names_in(listText, -1), filter(None, (wholeName, defaultName, declaredName)), re.findall(r"[\w$]+", constText))
        if passedAddress:
            passedScripts[scriptPath].append(path_of(scriptPath, passedAddress))
for scriptPath, scriptText in scriptTexts.items():
    for takenMatch in TAKEN_PARTS.finditer(scriptText):
        ## the script that is named and all that it passes on: the list grows while it is read
        askedScripts = [path_of(scriptPath, takenMatch[3])]
        for askedScript in askedScripts:
            askedScripts += [passedScript for passedScript in passedScripts.get(askedScript, []) if passedScript not in askedScripts]
        ## a script from elsewhere, such as one of an import map, is not read here
        if all(askedScript in exportedNames for askedScript in askedScripts):
            missingNames = [takenName for takenName in (["default"] if takenMatch[1] else []) + names_in(takenMatch[2] or "", 0) if not any(takenName in exportedNames[askedScript] for askedScript in askedScripts)]
            if missingNames:
                stop_build("%s takes %s from %s, which exports no such name" % (scriptPath, ", ".join(missingNames), askedScripts[0]))

## a manifest keeps its address and those of its pictures: a browser asks about an application whose pictures change
stableNames = {pageName, workerName}
for ownPath, ownName in ownPaths.items():
    if ownName.endswith((".webmanifest", "/manifest.json")) or ownName == "manifest.json":
        stableNames.add(ownName)
        try:
            manifestData = json.loads(read_bytes(ownPath))
        except ValueError as readError:
            stop_build("%s: %s" % (ownPath, readError))
        if siteTexts:
            if "icons" in manifestData:
                manifestData["icons"] = [iconData for iconData in manifestData["icons"] if os.path.relpath(os.path.normpath(os.path.join(os.path.dirname(ownPath), iconData["src"])), appFolder) not in goneNames]
            shownParts = {"name": "NAME", "short_name": "SHORT" if "SHORT" in siteTexts else "NAME", "description": "ABOUT", "theme_color": "COLOUR", "background_color": "BACKGROUND", "lang": "LANGUAGE", "id": "IDENTITY"}
            manifestData.update({partName: siteTexts[endingName] for partName, endingName in shownParts.items() if endingName in siteTexts})
            siteFiles[ownName] = (json.dumps(manifestData, indent="\t", ensure_ascii=False) + "\n").encode()
        ## a browser leaves out a picture of another size than the manifest says, and may then not install the application
        for pictureData in (*manifestData.get("icons", []), *manifestData.get("screenshots", []), *(iconData for shortcutData in manifestData.get("shortcuts", []) for iconData in shortcutData.get("icons", []))):
            pictureFile = pictureData["src"].endswith(".png") and "sizes" in pictureData and file_of(ownPath, pictureData["src"])
            if pictureFile:
                picturePath = sitePictures.get(pictureFile[1]) or path_of(ownPath, pictureData["src"])
                pictureHead = read_bytes(picturePath)[:24]
                pictureSize = "%dx%d" % (int.from_bytes(pictureHead[16:20], "big"), int.from_bytes(pictureHead[20:24], "big")) if pictureHead.startswith(b"\x89PNG\r\n\x1a\n") else "no PNG"
                if not {pictureSize, "any"} & set(pictureData["sizes"].lower().split()):
                    stop_build("%s says %s for %s, which is %s" % (ownPath, pictureData["sizes"], picturePath, pictureSize))
        namedPictures = re.findall(r'"src"\s*:\s*"([^"]+)"', (siteFiles.get(ownName) or read_bytes(ownPath)).decode())
        stableNames.update(namedFile[1] for namedFile in (file_of(ownPath, pictureAddress) for pictureAddress in namedPictures) if namedFile)
manifestNames = [stableName for stableName in sorted(stableNames) if stableName.endswith((".webmanifest", "manifest.json"))]
if "IDENTITY" in siteTexts and not manifestNames:
    stop_build("%s_IDENTITY has no place: the application has no manifest" % sitePrefix)
fixedNames = {*shownNames, *fixedFiles, workerName, *manifestNames}
workerPath = os.path.join(appFolder, workerName) if os.path.join(appFolder, workerName) in ownPaths else next((libraryPath for libraryPath, libraryName in libraryNames.items() if libraryName.endswith("/mpa-worker.js")), None)
if workerPath is None:
    stop_build("no worker %s, and no library with mpa-worker.js" % workerName)
workerText = read_bytes(workerPath).decode()
if len(re.findall(r"^const APP_FILES = .*;$", workerText, re.M)) != 1:
    stop_build("%s has not the one line `const APP_FILES = …;`" % workerPath)

## every host is made whole before the first file is written
builtHosts = {}
siteMetas = {metaName: siteTexts[endingName] for metaName, endingName in {**META_ENDINGS, **({} if "SHORT" in siteTexts else {"apple-mobile-web-app-title": "NAME"})}.items() if endingName in siteTexts}
for hostName, hostSettings in buildSettings["hosts"].items():
    if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?", hostName) or ".." in hostName:
        stop_build("'%s' is no name of a host" % hostName)
    unknownNames = [settingName for settingName in hostSettings if settingName not in HOST_SETTING_NAMES]
    if unknownNames:
        stop_build("%s: no setting '%s' of a host is known" % (hostName, unknownNames[0]))
    cdnAddress, libraryAddress = (hostSettings.get(settingName, "") for settingName in ("cdn", "libraries"))
    awayAddresses = list(dict.fromkeys(filter(None, (cdnAddress, libraryAddress))))
    wrongAddresses = [awayAddress for awayAddress in awayAddresses if not re.match(r"(https://|http://(127\.0\.0\.1|localhost)(?=[:/])).*/$", awayAddress)]
    if wrongAddresses:
        stop_build("%s: the address of a CDN begins with https:// and ends with /, not %s" % (hostName, wrongAddresses[0]))
    hostValues, filledNames = {**siteMetas, **hostSettings.get("values", {})}, set()
    wrongNames = [valueName for valueName, valueText in hostValues.items() if not isinstance(valueText, str)]
    if wrongNames:
        stop_build("%s: the value '%s' is no text" % (hostName, wrongNames[0]))
    if os.path.exists(os.path.join(outputFolder, hostName)) and not os.path.isfile(os.path.join(outputFolder, hostName, "headers.json")):
        stop_build("%s is of no build, and stays as it is" % os.path.join(outputFolder, hostName))

    ## `\0` stands for the version until all is known that it is made of
    def move_addresses(ownName):
        ownPath, ownPlace = os.path.join(appFolder, ownName), posixpath.dirname(ownName if ownName in fixedNames else "\0/" + ownName)

        def move_address(addressMatch):
            textBefore, fileAddress = [matchPart for matchPart in addressMatch.groups() if matchPart is not None]
            namedFile = file_of(ownPath, fileAddress)
            if namedFile is None:
                return addressMatch[0]
            isLibrary, fileName, addressRest = namedFile
            isFixed = not isLibrary and fileName in fixedNames
            if isLibrary and libraryAddress:
                return textBefore + libraryAddress + fileName + addressRest
            ## the files of a version stand together, so only a page has to say where
            if cdnAddress and ownName in fixedNames and not isFixed:
                return textBefore + cdnAddress + "\0/" + fileName + addressRest
            ## the page of a status is shown at any address, so it names its files from the root of the host
            if ownName in statusNames:
                return textBefore + ("/" if isFixed else "/\0/") + fileName + addressRest
            if isFixed and ownName in fixedNames:
                return addressMatch[0]
            if cdnAddress and fileName in fixedFiles:
                stop_build("%s names %s, which stays with the host, and the other one goes to the CDN" % (ownPath, fileName))
            movedAddress = posixpath.relpath(fileName if isFixed else "\0/" + fileName, ownPlace or ".")
            return textBefore + (movedAddress if movedAddress.startswith(".") else "./" + movedAddress) + addressRest

        return ADDRESS_SHAPES[os.path.splitext(ownName)[1]].sub(move_address, ownTexts[ownName])

    movedFiles = {ownName: move_addresses(ownName).encode() if ownName in ownTexts else siteFiles[ownName] if ownName in siteFiles else read_bytes(ownPath) for ownPath, ownName in ownPaths.items() if ownName not in fixedNames}
    ## a file at a fixed address is no part of the version, and may name files that are
    fixedTexts = {fixedName: move_addresses(fixedName) for fixedName in fixedFiles if fixedName in ownTexts and fixedName not in shownTexts}
    fixedBytes = {fixedName: siteFiles.get(fixedName) or read_bytes(os.path.join(appFolder, fixedName)) for fixedName in fixedFiles if fixedName not in ownTexts}
    if not libraryAddress:
        movedFiles.update({libraryName: read_bytes(libraryPath) for libraryName, libraryPath in usedLibraryPaths.items()})
    ## the look of the page changes under its own name, so whatever chooses a look finds it
    lookMatch = re.search(r"""\shref=["']([^"']*\bmlt-style-[a-z0-9-]+\.css)["']""", shownTexts[pageName], re.I)
    lookName = lookMatch and file_of(pagePath, lookMatch[1])[1]
    for awkName, stepVariables in STYLE_STEPS:
        saidEndings = [endingName for endingName in stepVariables if siteTexts.get(endingName, "100") != "100"]
        if not saidEndings:
            continue
        awkPath = next((awkPath for awkPath in (os.path.normpath(os.path.join(os.path.dirname(settingsPath), rootText, "../styles", awkName)) for rootText in buildSettings.get("libraries", ["."])) if os.path.isfile(awkPath)), None)
        if lookName not in movedFiles or not awkPath:
            stop_build("%s_%s has no place: %s" % (sitePrefix, saidEndings[0], "%s names no mlt-style-….css" % pagePath if not lookName else "%s comes from a CDN, and is the same for everyone there" % lookName if awkPath else "no project of the `libraries` has styles/%s" % awkName))
        styleRun = subprocess.run(["awk", "-f", awkPath], input=movedFiles[lookName], capture_output=True, env={**os.environ, "LC_ALL": "C", **{variableName: siteTexts.get(endingName, "") for endingName, variableName in stepVariables.items()}})
        if styleRun.returncode:
            stop_build("%s: %s" % (awkPath, styleRun.stderr.decode(errors="replace").strip()))
        movedFiles[lookName] = styleRun.stdout
    stableFiles = {stableName: siteFiles.get(stableName) or read_bytes(os.path.join(appFolder, stableName)) for stableName in sorted(stableNames - {pageName, workerName})}
    fileHashes = {(cdnAddress or "./") + "\0/" + fileName: hash_of(fileBytes) for fileName, fileBytes in movedFiles.items()}
    fileHashes.update({"./" + manifestName: hash_of(stableFiles[manifestName]) for manifestName in manifestNames})
    if libraryAddress:
        fileHashes.update({libraryAddress + libraryName: libraryHashes[libraryName] for libraryName in usedLibraryPaths})

    ## what the page takes from another host, it takes by its hash
    def add_integrity(tagMatch):
        return tagMatch[0] if tagMatch[1] not in fileHashes or " integrity=" in tagMatch[0] else '%s integrity="%s" crossorigin="anonymous">' % (tagMatch[0][:-1], fileHashes[tagMatch[1]])

    def fill_value(tagMatch):
        nameMatch = re.match(r"""<meta\b.*?\sname=(["'])(.*?)\1""", tagMatch[0], re.I | re.S)
        if not nameMatch or nameMatch[2] not in hostValues:
            return tagMatch[0]
        filledNames.add(nameMatch[2])
        return '<meta content="%s"%s' % (html.escape(hostValues[nameMatch[2]]), re.sub(r"""\scontent=(?:"[^"]*"|'[^']*'|[^\s>]+)""", "", tagMatch[0][5:], flags=re.I))

    pageTexts = {}
    for shownName in shownNames:
        shownText = re.sub(r"""<(?:link|script)\b[^>]*?\s(?:href|src)=["'](https?://[^"'?#]+)["'][^>]*>""", add_integrity, move_addresses(shownName))
        askedMatch = shownName in statusNames and ASKED_ADDRESS.search(re.sub(r"<!--.*?-->", "", shownText, flags=re.S))
        if askedMatch:
            stop_build("%s names %s, and a page of a status is shown at any address. Begin it with /" % (os.path.join(appFolder, shownName), askedMatch[1]))
        pageTexts[shownName] = META_TAG.sub(fill_value, shownText)
    unfilledNames = [valueName for valueName in hostSettings.get("values", {}) if valueName not in filledNames]
    if unfilledNames:
        stop_build("%s: no page has a <meta name=\"%s\"> for that value" % (hostName if not siteTexts else "%s_%s has no place" % (sitePrefix, "SERVICE" if unfilledNames[0] == "service" else "VALUE_" + unfilledNames[0].upper().replace("-", "_")), unfilledNames[0]))
    versionName = "v" + hashlib.sha256("\n".join([*pageTexts.values(), workerText, *("%s %s" % hashRow for hashRow in sorted(fileHashes.items())), *fixedTexts.values(), *(hash_of(fileBytes) for fileBytes in fixedBytes.values())]).encode()).hexdigest()[:12]
    pageFiles = {shownName: shownText.replace("\0", versionName).encode() for shownName, shownText in pageTexts.items()}
    pageAddress = "./" if pageName == "index.html" else "./" + pageName
    appFiles = {"name": buildSettings["name"], "version": versionName, "files": {pageAddress: hash_of(pageFiles[pageName]), **{fileAddress.replace("\0", versionName): fileHash for fileAddress, fileHash in sorted(fileHashes.items())}}}

    ownSources = ["'self'", *awayAddresses]
    pagePolicy = {
        "default-src": ["'none'"], "script-src": [*ownSources], "style-src": [*ownSources], "img-src": [*ownSources], "font-src": [*ownSources],
        "connect-src": [*ownSources, *hostSettings.get("service", [])], "manifest-src": ["'self'"], "worker-src": ["'self'"],
        "base-uri": ["'none'"], "form-action": ["'self'"], "frame-ancestors": ["'self'"]
    }
    for directiveName, moreSources in (*buildSettings.get("allow", {}).items(), *hostSettings.get("allow", {}).items()):
        if not re.fullmatch("[a-z-]+", directiveName) or not isinstance(moreSources, list) or not all(isinstance(sourceText, str) and re.fullmatch(r"[^\s;,]+", sourceText) for sourceText in moreSources):
            stop_build("%s: `allow` takes a list of sources for a directive, each with no space, ; or comma, and not %s: %s" % (hostName, directiveName, json.dumps(moreSources)))
        knownSources = [knownSource for knownSource in pagePolicy.get(directiveName, []) if knownSource != "'none'"]
        pagePolicy[directiveName] = list(dict.fromkeys(knownSources + moreSources))
    headers_with = lambda cacheRule, policyText=None: {"Cache-Control": cacheRule, "X-Content-Type-Options": "nosniff", **({"Content-Security-Policy": policyText} if policyText else {})}
    pageHeaders = headers_with("no-cache", "; ".join("%s %s" % (directiveName, " ".join(sourceList)) for directiveName, sourceList in pagePolicy.items()))
    hostHeaders = {
        pageAddress: pageHeaders, **{shownName: pageHeaders for shownName in shownNames},
        workerName: headers_with("no-cache", "default-src 'none'; script-src 'self'; connect-src " + " ".join(ownSources)),
        **{fixedName: headers_with("no-cache", "default-src 'none'; script-src {0}; connect-src {0}".format(" ".join(ownSources))) for fixedName in fixedFiles if fixedName.endswith(".js")},
        **{plainName: headers_with("no-cache") for plainName in (*manifestNames, *(fixedName for fixedName in fixedFiles if not fixedName.endswith((".html", ".js"))))},
        versionName + "/": headers_with("public, max-age=31536000, immutable")
    }
    hostFiles = {
        **pageFiles, workerName: re.sub(r"^const APP_FILES = .*;$", lambda lineMatch: "const APP_FILES = %s;" % json.dumps(appFiles), workerText, flags=re.M).encode(),
        **stableFiles, **fixedBytes, **{fixedName: fixedText.replace("\0", versionName).encode() for fixedName, fixedText in fixedTexts.items()}, **{versionName + "/" + fileName: fileBytes for fileName, fileBytes in movedFiles.items()}
    }
    ## a browser with an open page still asks for the files of the versions before
    if "versions" in hostSettings:
        versionsFolder, takenNames = os.path.normpath(os.path.join(os.path.dirname(settingsPath), hostSettings["versions"])), {servedName.split("/")[0] for servedName in hostFiles} - {versionName}
        if not os.path.isdir(versionsFolder):
            stop_build("%s: no folder %s with the versions before" % (hostName, versionsFolder))
        for olderName in sorted(olderName for olderName in os.listdir(versionsFolder) if olderName != versionName and not is_left_out(olderName)):
            olderFolder = os.path.join(versionsFolder, olderName)
            if olderName in takenNames or not os.path.isdir(olderFolder) or not re.fullmatch("[A-Za-z0-9._-]+", olderName):
                stop_build("%s is no folder of a version%s" % (olderFolder, ", and the application has that name" if olderName in takenNames else ""))
            hostHeaders[olderName + "/"] = hostHeaders[versionName + "/"]
            hostFiles.update({os.path.relpath(os.path.join(folderPath, fileName), versionsFolder).replace(os.sep, "/"): read_bytes(os.path.join(folderPath, fileName)) for folderPath, _, fileNames in os.walk(olderFolder) for fileName in fileNames})
    builtHosts[hostName] = hostHeaders, hostFiles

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
    if statusPages:
        with open(os.path.join(hostFolder, "status-pages.json"), "w", encoding="utf-8") as statusFile:
            statusFile.write(json.dumps({statusCode: "/" + statusName for statusCode, statusName in statusPages.items()}, indent="\t") + "\n")
    print("%s: %d files" % (hostName, len(servedFiles)))
