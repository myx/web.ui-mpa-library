#!/usr/bin/env python3
## build-library-files.py -- writes `library-files.txt` into the main folder of `src`: every published file with its hash, one a line, as `sha256-<base64> <folder>/<file>`.
## build-library-files.py --check -- writes nothing, prints each file that the list does not fit, and exits 1 where there is one.

import base64
import hashlib
import os
import sys

sourceFolder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
## the names of the other folders begin with that of the main one
listName = min(os.listdir(sourceFolder), key=lambda folderName: (folderName.startswith("."), len(folderName))) + "/library-files.txt"
hashByFile = {}
for folderPath, _, fileNames in os.walk(sourceFolder):
    for fileName in fileNames:
        publishedName = os.path.relpath(os.path.join(folderPath, fileName), sourceFolder)
        if publishedName != listName and not fileName.startswith("."):
            with open(os.path.join(folderPath, fileName), "rb") as publishedFile:
                hashByFile[publishedName] = "sha256-" + base64.b64encode(hashlib.sha256(publishedFile.read()).digest()).decode()
listPath = os.path.join(sourceFolder, listName)
if sys.argv[1:] == ["--check"]:
    listedHashes = {}
    if os.path.exists(listPath):
        with open(listPath, encoding="utf-8") as listFile:
            listedHashes = {listedName: fileHash for fileHash, listedName in (listLine.rstrip("\n").split(" ", 1) for listLine in listFile)}
    misfitNames = sorted(fileName for fileName in hashByFile.keys() | listedHashes.keys() if hashByFile.get(fileName) != listedHashes.get(fileName))
    print("%s %s: %d files, %d do not fit" % ("FAIL" if misfitNames else "PASS", listName, len(hashByFile), len(misfitNames)))
    for fileName in misfitNames:
        print("  %s, run build-library-files.py" % fileName)
    sys.exit(1 if misfitNames else 0)
with open(listPath, "w", encoding="utf-8") as listFile:
    listFile.writelines("%s %s\n" % (hashByFile[fileName], fileName) for fileName in sorted(hashByFile))
