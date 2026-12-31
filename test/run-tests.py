#!/usr/bin/env python3
## run-tests.py [<page>...] -- runs the test pages of this folder in the WebKit of macOS, and its `*.test.py` and `*.test.sh`, with nothing to install, and prints one line a page and every failed test.
## run-tests.py --serve -- serves this project and those beside it at port 8262 of this machine, until it is stopped, for a look in any browser.
## With no page it runs them all, and checks that the list of the published files fits them. A page may carry a query: `forms.html?library=../src/copy`. Exit 0 with every test passed, 1 with one failed, 2 where a page did not finish.

import functools
import glob
import http.server
import os
import subprocess
import sys
import threading

testFolder = os.path.dirname(os.path.abspath(__file__))
projectFolder = os.path.dirname(testFolder)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *messageParts):
        pass


class PageServer(http.server.ThreadingHTTPServer):
    ## a page opens many files at once, and the 5 waiting connections of the default refuse some of them
    request_queue_size = 128


isServing = sys.argv[1:] == ["--serve"]
## the folder above, so a page finds the project beside this one
pageServer = PageServer(("127.0.0.1", 8262 if isServing else 0), functools.partial(QuietHandler, directory=os.path.dirname(projectFolder)))
if isServing:
    print("http://127.0.0.1:8262/%s/" % os.path.basename(projectFolder), flush=True)
    pageServer.serve_forever()
threading.Thread(target=pageServer.serve_forever, daemon=True).start()
exitStatus = 0
for pageName in sys.argv[1:] or sorted(os.path.basename(pagePath) for pagePath in glob.glob(os.path.join(testFolder, "*.html")) + glob.glob(os.path.join(testFolder, "*.test.py")) + glob.glob(os.path.join(testFolder, "*.test.sh"))):
    pageRun = subprocess.run([sys.executable, "-B", os.path.join(testFolder, pageName)] if pageName.endswith(".test.py") else ["bash", os.path.join(testFolder, pageName)] if pageName.endswith(".test.sh") else ["osascript", "-l", "JavaScript", os.path.join(testFolder, "run-page.js"), "http://127.0.0.1:%d/%s/test/%s" % (pageServer.server_port, os.path.basename(projectFolder), pageName)], capture_output=True, text=True)
    ## a shell test says with its status whether it passed
    pageResult, *reportLines = (["FAIL" if pageRun.returncode else "PASS"] if pageName.endswith(".test.sh") else []) + pageRun.stdout.splitlines() or ["UNFINISHED"]
    failedLines = [reportLine for reportLine in reportLines if reportLine.startswith("FAIL")]
    ## a page that passed no test has proven nothing
    if pageResult == "PASS" and not reportLines:
        pageResult = "UNFINISHED"
    print("%s %s: %d passed, %d failed" % (pageResult, pageName, sum(reportLine.startswith("PASS") for reportLine in reportLines), len(failedLines)), flush=True)
    for reportLine in failedLines + pageRun.stderr.splitlines():
        print("  " + reportLine)
    exitStatus = max(exitStatus, {"PASS": 0, "FAIL": 1}.get(pageResult, 2))
if not sys.argv[1:]:
    exitStatus = max(exitStatus, subprocess.run([sys.executable, "-B", os.path.join(projectFolder, "build-library-files.py"), "--check"]).returncode)
sys.exit(exitStatus)
