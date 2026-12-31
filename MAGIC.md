# MAGIC.md — ui-mpa-library

Maintainer notes for this package: what matters when you change the code, and that the code, the help and the docs do not readily tell you. Each entry has a name to cite and states what holds now.

## What goes where

`README.md` is for who takes the library up, `docs/` for who builds with it, and this file for who changes it. Each thing is said in one of them. `src/mpa261/README.md` only points to the pages.

- The project belongs to the workspace `util.repository-myx`. Its applications take it from there, and hold no other version of it.
- The library is one file, `src/mpa261/mpa.js`. It imports nothing and touches no element, and a case of `transport.html` holds it to that. The worker, `src/mpa261/mpa-worker.js`, is a second file, because a browser loads a worker by its own address and only from the host of the page.
- The line `const APP_FILES = ` of the worker is what a build finds and fills. It stays one line, with that beginning. The names of the caches begin with `<name>-files:` in the worker and in `KeptFiles`, and change in both together.
- `src/<folder>` is served as it stands. Anything that must not be public stays outside `src`.
- What draws or needs a style belongs to MLT, in the project `ui-mlt-library`. What knows one service alone belongs to its application, and how that service writes its messages goes into the dialect that the application gives.
- MPA says a state by a word, and its sentence stands in the language file of MLT or of the application. The `detail` of a `FrameError` is a technical text: the reason the service gave, or a short English one of the library. The dialog `error` shows it folded, under a sentence of the language file.
- An application that keeps the file beside its page has an exact copy. A change is made and tested here first, and then copied.
- The names of keys in the browser, `mlt-browser-key` and `mlt-passkey`, stay as they are. A person whose key stands under another name has to register it again.
- `example/` is the application that a new one starts from, on both libraries. It draws no screen of a state and no control by hand. Where it would have to, the piece is missing in MLT and is built there first. Its page and its script stay under 150 lines, and `example.html` holds it to that.
- A change of what an application sees changes its page of `docs/` in the same work. What is only planned stands in `docs/planned.md` alone.
- A new test is run once against a copy of the library with the fault in it, and must fail there.
- `src/mpa261/library-files.txt` is built by `build-library-files.py` from every file of `src`, and a worker of an application refuses a file that does not fit it. A change in `src` is not done until it has run, after every other build. The whole test run fails on a list that does not fit. The program has a copy in the other library, and a repair of one goes into both.
- `build-application.py` makes an application ready for each host, and `docs/build.md` is its guide. `ADDRESS_SHAPES` says where a file names another one. A new way to name a file is added there, with a case, or the built application asks for an address that is gone.
- `EXPORTED_PARTS` of the build reads more than is exported, never less: a name it takes too many lets a fault pass, and one it misses stops a right application. A new form of `export` is added to the case with each way to export.
- A site from its variables becomes one row of `hosts` before anything else of the build runs, so all behind it knows one way alone. The endings are the contract of every interface of the family: one is added in `SITE_SETTINGS` or `SITE_DIRECTIVES`, with a refused case, and in the table of `docs/build.md`, and none changes its meaning. A text that one application alone knows gets no ending: it goes through `VALUE_<NAME>`, which knows no names. An ending that fills a `<meta>` stands in `META_ENDINGS`, so that a `VALUE_` cannot say the same thing twice. An ending that changes the style of the page stands in `STYLE_STEPS`, with the program of `ui-mlt-library` that does it. What the application needs on every site is a setting of the application, such as `fixedFiles` and `allow`, and no ending: the variables of a site leave the `hosts` of the settings file out.
- `test/build-application.test.py` runs the build in a process of its own and opens what came out in WebKit with its headers. `BUILD_APPLICATION=<file>` runs it on a copy with a fault in it. `run-tests.py` takes any `*.test.py`: its first line is `PASS` or `FAIL`, then comes a line a case. A `*.test.sh` says the first with its status.
- `host/scripts/prepare-application.txt` runs in the prepare stage as text on the stdin of bash, so it knows no path of its own and finds the build under `$MDSC_SOURCE/myx/web/ui-mpa-library`. It gets every variable of the host, those of other packages too. So a page with no `application-build.json` is passed by in silence. `PREPARE_APPLICATION=<file>` runs its case on a copy with a fault in it.

## The session and its end

- The kept session is a cookie that no script can read. Only the service can drop it, so a sign-out with no connection leaves the mark `signed-out` in the browser.
- The mark goes by the event `kept` alone, when the cookie was dropped or replaced. The start of a session does not remove it. A next person who keeps no session would otherwise leave the cookie of the one before, and a reload would restore that person.
- What must happen before a session is restored goes through `startWith`. It has one place, and `PersonSession` takes it.
- Everything that belongs to a person is dropped at the event `account` of the transport, whatever ended the session.

## Traps

- The tests run in a view that is not on screen, where `requestAnimationFrame` never comes. A test waits by a timer.
- A new test is run once against a copy with the fault in it, and must fail there: `transport.html?library=<folder>` names the copy.
- A stand-in that answers where the real service could not hides a fault. The stand-in of `keepSession` fails with no connection, or answers at `fetch`.
- `test/run-tests.py` and `test/run-page.js` are copies of those of `ui-mlt-library`. A repair of one goes into both.
- The worker reads its files by `caches.match` with the name of the cache. `caches.open` makes a cache that is missing, so a dropped version would come back empty.
- A browser that is closed while a waiting version takes over cuts off the clean-up in `activate`. The older files then stay until the next version starts. A version that a damaged file refused leaves an empty cache in the same way.
- The Browser pane of the Claude desktop app loads no worker script, so `KeptFiles.start()` says `false` there. The WebKit of `run-page.js` runs a worker, and keeps it and its files between two runs at one address.

## Open

- `src/mpa261` stands in the CDN repository `myx/web-static-cdn.myx`, branch `master`, under `www-root`, byte for byte. How it is laid and checked, and which address a page can use, stands in the `MAGIC.md` of `ui-mlt-library`, under "Open". `project.inf` declares the export, and no build has run with it.
- The source of an export line ends with a slash. Without it the build puts the folder inside itself.
- The plan of the library is S118 of the epic `epic-blueprint-20261228T1820Z-mlt-library`, and S102 for the way to the CDN.
