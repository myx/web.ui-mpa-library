# From an empty folder to an application

The files of an application on MPA and MLT, in the order in which one makes them. Back to [README.md](../README.md).

Audience: developers who start an application, or bring one to its host.

`example/` is such an application, whole and small. Start from a copy of it.

## 1. The folder

```
shop/
	index.html            the only page
	shop.js               starts the application
	shop.css              its layout, in the layer mlt.app
	shop-lang-en.css      its words
	shop.webmanifest      its name, colours and icons for the install
	application-build.json    its hosts, for the build of step 6
	i/                    its pictures and icons
	mlt261/ mlt261-forms/ mlt261-styles/ mpa261/    the libraries, all of one version
```

`mlt261-blocks/` comes too where the application shows blocks. From a CDN the folders of the libraries are not copied, and the page names their addresses.

## 2. The page

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Shop</title>
<link rel="manifest" href="shop.webmanifest">
<link rel="icon" href="i/shop.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="i/shop-180.png">
<link rel="preload" href="mlt261/i/connect.svg" as="image">
<link rel="modulepreload" href="mlt261/index.js">
<link rel="stylesheet" href="mlt261/mlt.css">
<link rel="stylesheet" href="mlt261-forms/mlt-forms.css">
<link rel="stylesheet" href="shop.css">
<link rel="stylesheet" id="look" href="mlt261-styles/mlt-style-baseline.css">
<link rel="stylesheet" href="mlt261/mlt-lang-en.css">
<link rel="stylesheet" href="mlt261-forms/mlt-forms-lang-en.css">
<link rel="stylesheet" href="shop-lang-en.css">
<!-- the templates of mlt261/mlt-templates.html -->
</head>
<body>
<plane>
	<screen class="loading"><screen-body><view-image data-i="connect"></view-image><view-text class="loading"></view-text></screen-body></screen>
	<noscript><screen class="javascript"><screen-head><header-body>Shop</header-body></screen-head><screen-body><view-image data-i="warn"></view-image><view-text class="javascript"></view-text></screen-body></screen></noscript>
</plane>
<script src="mlt261/mlt-check.js"></script>
<script type="module" src="shop.js"></script>
</body>
</html>
```

- `viewport-fit=cover` lets the head reach under the notch. MLT leaves the room there.
- The first screen and the one in `noscript` need no script, because their words come from the stylesheet of the language.
- `mlt-check.js` is a plain script, so an old browser can run it and say what it lacks.

## 3. The manifest

```json
{
	"id": "/shop/", "name": "Shop", "short_name": "Shop",
	"start_url": "/shop/", "scope": "/shop/", "display": "standalone",
	"theme_color": "#0022aa", "background_color": "#ffffff",
	"icons": [
		{ "src": "i/shop.svg", "sizes": "any", "type": "image/svg+xml" },
		{ "src": "i/shop-192.png", "sizes": "192x192", "type": "image/png" },
		{ "src": "i/shop-512.png", "sizes": "512x512", "type": "image/png" },
		{ "src": "i/shop-512-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
	]
}
```

- **Never change `id`.** A browser takes another `id` for another application, and the person has two.
- `scope` is the folder of the page and of the worker. Two applications on one host have two scopes, and share the storage of the host.
- The content of a maskable icon stays in the inner four fifths, and its ground fills the whole square.
- The install itself is offered by `InstallOffer`, see [browser.md](browser.md).

## 4. The start

```js
import { Plane, TemplateSet } from "./mlt261/index.js";
import { basicDialogs } from "./mlt261-forms/index.js";
import { Application } from "./mpa261/mpa.js";

const templates = new TemplateSet();
templates.adopt(document);
const plane = new Plane(document.querySelector("plane"), { templates });
plane.addDialogs(basicDialogs());

const shopApp = new Application({
	storagePrefix: "shop.", plane, service: { url: "/api" },
	lists: { goods: { rowName: "good", keyNames: ["id"] } },
	readAccount: ({ user }) => user.account,
	openHome: () => openGoods(),
	openGuest: () => openWelcome(),
	signIn: { showStep: (stepName, flowData) => openSignInStep(stepName, flowData) },
	commands: { drop: (goodId) => shopApp.transport.ask("good-drop", { good: goodId }) },
	questions: { drop: (goodId) => ({ kind: "danger", text: `Drop ${goodId}?` }) }
});
shopApp.serviceLists.addEventListener("change", () => drawGoods());
shopApp.start();
```

`openGoods`, `openWelcome`, `openSignInStep` and `drawGoods` are the application's. `example/lamps.js` has them in one piece.

`Application` makes the parts of MPA and joins them. The first five rows of the table are always needed. The others are given where the application wants them.

| Option | What it is |
|---|---|
| `storagePrefix` | Begins the name of every kept value, and names the channel between the windows. Two applications on one host have two |
| `plane` | The plane of MLT, or an object with the same calls |
| `service` | What `FrameTransport` takes: `url`, `dialect`, `readRole` and the others |
| `readAccount(sessionData)` | Whose session it is |
| `openHome(sessionData)`, `openGuest(accountData)` | The first screen of a person, and the one for nobody signed in. The rows are loaded by then |
| `lists` | The rules of `ServiceLists` |
| `commands`, `questions` | The two lists of `askedCommands` |
| `messages` | `{ <command>: (arguments) => … }` for what the service pushes and no list takes |
| `signIn` | `showStep`, and where they are needed `openKey`, `keepTime`, `askAlive`, `leaveFor` in place of `ProviderTrip`, and `steps` of your own |
| `addresses`, `openUnknown` | `{ <kind>: (text, isWanted) => … }`, and what opens for an address of nothing |
| `viewFields` | The fields of `ViewState`: what is open and chosen |
| `views` | What `ServiceViews` takes: `screens`, `windows`, `commands`, `offerView` |
| `lastLists` | `readPerson` and `openLists` of `KeptLists` |
| `files` | What `KeptFiles` takes. Without `offerVersion` a new version is offered by `plane.showLine`, in a line on every screen |
| `install` | What `InstallOffer` takes, and `readSteps(word)` for the text of the steps by hand |
| `hasUnsent()` | Whether a person typed something that is not sent. It is then asked about before a sign-out and a new version |
| `tellRefusal(error)` | Hears of each refusal. Without it the dialog `error` opens |

- **The parts stand on it by their names:** `transport`, `serviceLists`, `features`, `personSession`, `messageRouter`, `keptValues`, `taskRunner`, `unsentGuard`, `viewState`, `commandBus`, and where they were asked for `signInFlow`, `addressBook`, `keptFiles` and `installOffer`.
- **`commandBus` is the logical command bus.** `commandBus.run(name, argument, data)` calls the same command as a press of the plane, and a view or a service reaches it there.
- **`features` is what the service says of the current person's features.** Each session takes `sessionData.features`, and a sign-out or a change of account empties them. See [features.md](features.md).
- The balloons of the plane go with a sign-out.
- It brings the commands `sign-in`, `sign-out` and `retry`, and with their parts `new-version` and `install`. One of your own under the same name takes its place.
- **A return of the connection opens nothing while a person is signed in.** The rows come anew, and the open screen stays. Another person, or a role taken by `actAs`, starts anew: with `addresses` the address opens, without it the first screen. An answer for the one before is dropped.
- **With nobody signed in, `openGuest` is called at each return of the connection.** The balloons go too. A sign-in under way stays at its step, with what the flow holds.
- Before `personSession.actAs(role)`, ask with `unsentGuard.leave(…)`, because the first screen takes the place of the open one.
- An application that needs another order joins the parts itself: [service.md](service.md), [session.md](session.md) and [state.md](state.md).

## 5. What is your own

The application layout is MLT's: a `ScreenFullView` has `layout.menu`, `layout.content` and `layout.status` containers. MPA keeps the view state that fills those regions and draws nothing.

| What | Where |
|---|---|
| A word, a language | `shop-lang-en.css`, one more file for each language |
| A colour, the logo, a font | The brand, or a style of your own: `docs/styles.md` of MLT |
| A button, a command, a field, a form, a dialog, a block, a state | By its ID: `docs/override.md` of MLT |
| A thing of your application, met in several places | An element of your own, on the bus: `docs/elements.md` of MLT |

Do not change a file of a library. Every one of these goes into a file of the application, so a new version of the library is taken by a new folder.

## 6. The built application

Nothing has to be compiled: the folder of step 1 is the application, and any host of files serves it. One step makes it ready for each host, see [build.md](build.md):

```sh
python3 build-application.py shop/application-build.json built/
```

It gives the files the address of their version, fills the list of the worker with the hash of each, and writes the page and its security policy for each host.

- The host sends `.js` as `text/javascript`, `.svg` as `image/svg+xml` and the manifest as `application/manifest+json`, and the page over `https://`.
- The hashes of the libraries come from the list that each brings, `mlt261/library-files.txt` and `mpa261/library-files.txt`. A line is `sha256-<base64> <folder>/<file>`. The list is published in the folder of its files, so take both from one version.
