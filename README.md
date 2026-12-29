# ui-mpa-library

MPA holds what most web applications need besides their interface: the connection to a service, the keys, the session, the model, the addresses, the flows, the kept files and the install. It is one plain ES module and one service worker, with no build step and no dependencies.

Audience: developers who use the library in an application, or change it.

MLT, the library of the project `ui-mlt-library`, draws what a person sees and touches. Neither needs the other. An application that uses both makes both and joins them.

## Layout

| Path | Holds |
|---|---|
| `src/mpa261/` | The current version: `mpa.js`, and `mpa-worker.js`, the service worker. Its own `README.md` states the frame, the events, the keys and the calls |
| `example/` | A small application on both libraries: a sign-in, one list, one form, and rows that the service pushes. Start a new application from it |
| `test/` | The tests, one page for each part of the library, and one that drives the example |
| `project.inf` | The project definition |

One folder is one version, and its name is the version. A published version is not changed in a way that breaks its users: such a change goes into a new folder, and an application moves when it chooses to.

## Use

```js
import { FrameTransport, Model } from "./mpa261/mpa.js";

const model = new Model();
const transport = new FrameTransport({ url: "/api" });
transport.addEventListener("session", ({ detail }) => model.load({ sessions: detail.sessions }));
transport.open();
```

## The example

`example/index.html` and `example/lamps.js` are a whole application, in under 100 lines. It needs the project `ui-mlt-library` in the folder beside this one.

```sh
python3 test/run-tests.py --serve
```

Then open `http://127.0.0.1:8262/ui-mpa-library/example/`. Any mail address signs in, and the code is `1234`. `stand-in-service.js` answers inside the page in place of a service. An application of its own gives `startLamps` the address of its service, and leaves the stand-in out.

## Test

One command runs every test page in the WebKit of macOS, and exits non-zero on a failure:

```sh
python3 test/run-tests.py
```

It also takes the pages to run, such as `transport.html`. `example.html` needs `ui-mlt-library` beside this project, and no other page does.

For another browser, serve the pages with `python3 test/run-tests.py --serve`, because modules do not load from `file:`. Open a page such as `http://127.0.0.1:8262/ui-mpa-library/test/transport.html`. It lists every test, and its title starts with `PASS` or `FAIL`. The `data-test-result` attribute of the root element carries `pass` or `fail` for an automated run.

## Rules for a change

- The version folder is served as it stands. A file in it is a public file, so tests and tools stay outside it.
- `mpa261` knows no element, no style and no screen, and imports nothing. A test holds it to that. What it needs of a screen it is given by the application.
- A new test is run once against a copy of the library broken on purpose, and must fail there. Every page takes such a copy: `transport.html?library=<folder>`. `run-tests.py` takes that address too.

## Integrate an application

1. Take the version folder: from a CDN by address, or as a copy beside the page.
2. From another host, the page's content security policy allows that host for scripts, and the host answers with `Access-Control-Allow-Origin`, because modules are always loaded with CORS.
3. To open with no connection, put a copy of `mpa-worker.js` on the page's own host, with its list of files filled in by the build. The `README.md` of the version states the line.

## Publish

The version folder is published as it is, as exported files. The export is not declared yet.
