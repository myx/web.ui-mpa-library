# ui-mpa-library

MPA holds what most web applications need besides their interface: one connection to a service, the sign-in and the session, the records the service sends, the choices of a person, the addresses, and an application that opens with no network.

It is one ES module, `mpa.js`, with no dependencies and no build step, and a service worker beside it. It draws nothing and knows no style. The interface may be MLT, of the project `ui-mlt-library`, or one of your own.

Audience: developers who consider MPA for an application, or start with it.

## What it holds

| Part | For |
|---|---|
| `Application` | All of it in one call, joined |
| `FrameTransport` | One WebSocket that comes back by itself, with one answer to each request |
| `ServiceLists`, `MessageRouter`, `ServiceViews` | The lists of the service, what it pushes, and the views it opens |
| `TaskRunner`, `CommandBus`, `followCommands`, `askedCommands`, `addressCommands` | Reads that drop a late answer, the logical command bus, the commands a person gives, and those that ask first |
| `PersonSession`, `StepFlow`, `signInSteps`, `ProviderTrip`, `BrowserKey`, `Passkey` | The sign-in, the session and its end in every window |
| `PersonOffers`, `FeatureSet` | What the service offers to this person, and each feature's switch and attributes |
| `ConnectionGuide`, `KeptLists` | What a person sees when the connection breaks, and the last lists for a start with no network |
| `Model`, `KeptValues`, `ViewState` | The records with their changes, the choices of a person, and what is open and chosen |
| `AddressBook`, `ScreenTrail` | Addresses that open a screen, and the way back |
| `KeptFiles`, `InstallOffer`, `UnsentGuard`, `pageCommands`, `followCount`, `mpa-worker.js` | The files in the browser, a new version, typed text that is not lost, the install and the count on the icon |

Begin with `Application`, or take the parts the application needs. Some are given others: `KeptLists`, for instance, works on the transport, the lists and the kept values.

## A first use

```js
import { FrameTransport, Model } from "./mpa261/mpa.js";

const model = new Model();
model.addEventListener("change", () => drawLamps(model.all("lamps")));

const transport = new FrameTransport({ url: "/api" });
transport.addEventListener("session", ({ detail }) => model.load({ lamps: detail.lamps }));
transport.addEventListener("account", () => showSignIn());
transport.open();

lightButton.addEventListener("click", () => transport.ask("lamp-light", { lamp: "hall" }));
```

`drawLamps` and `showSignIn` are the application's. The service speaks the frames of [docs/service.md](docs/service.md), or others with a dialect.

## A whole application

`example/index.html` and `example/lamps.js` are a whole application on MPA and MLT, in under 150 lines: a sign-in, one list, one form, and rows that the service pushes. It needs the project `ui-mlt-library` in the folder beside this one. Start a new application from it.

```sh
python3 test/run-tests.py --serve
```

Then open `http://127.0.0.1:8262/ui-mpa-library/example/`. Any mail address signs in, and the code is `1234`. `stand-in-service.js` answers inside the page in place of a service. An application of its own gives `startLamps` the address of its service, and leaves the stand-in out.

## Take it into an application

1. Take the folder `src/mpa261`: as a copy beside the page, or by address from a host that serves it.
2. From another host, the page's content security policy allows that host for scripts, and the host answers with `Access-Control-Allow-Origin`, because modules are always loaded with CORS.
3. To open with no connection, put a copy of `mpa-worker.js` on the page's own host, with its list of files filled in by the build. See [docs/browser.md](docs/browser.md).

One folder is one version, and its name is the version. A published version is not changed in a way that breaks its users: such a change goes into a new folder, and an application moves when it chooses to.

## Documents

| Page | What it says |
|---|---|
| [docs/application.md](docs/application.md) | From an empty folder to an application: page, manifest, start, build |
| [docs/service.md](docs/service.md) | The connection, the frames, the requests, the lists and the pushed messages |
| [docs/session.md](docs/session.md) | The keys, the sign-in, the session, the offers, a broken connection, the last lists |
| [docs/features.md](docs/features.md) | The features of the current person: whether each is held, its attributes and its narrowing of content |
| [docs/state.md](docs/state.md) | The model, the kept values, the addresses and the way back |
| [docs/browser.md](docs/browser.md) | The kept files, a new version, the install and the count |
| [docs/build.md](docs/build.md) | One step that makes an application ready for each host: version, list of the worker, page, policy |
| [docs/planned.md](docs/planned.md) | What is to come |

`MAGIC.md` is for those who change the library itself.

## Test

One command runs every test page in the WebKit of macOS, and exits non-zero on a failure:

```sh
python3 test/run-tests.py
```

It also takes the pages to run, such as `transport.html`. With none it checks `src/mpa261/library-files.txt` too, the list of every published file with its hash. `python3 build-library-files.py` writes that list, after any change in `src`. `example.html` and `build-application.test.py` need `ui-mlt-library` beside this project, and no other test does. With `--serve` it serves the pages for any browser, such as `http://127.0.0.1:8262/ui-mpa-library/test/transport.html`. Each page lists its tests, and its title starts with `PASS` or `FAIL`.
