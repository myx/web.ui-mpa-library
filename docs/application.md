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
	shop-worker.js        a copy of mpa-worker.js, with the list of files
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
import { FrameTransport, Model } from "./mpa261/mpa.js";

const templates = new TemplateSet();
templates.adopt(document);
const plane = new Plane(document.querySelector("plane"), { templates });
plane.addDialogs(basicDialogs());

const model = new Model(), transport = new FrameTransport({ url: "/api" });
transport.addEventListener("session", ({ detail }) => model.load({ goods: detail.goods }));
transport.open();
```

What follows is in [service.md](service.md), [session.md](session.md) and [state.md](state.md), and `example/lamps.js` has it in one piece.

## 5. What is your own

| What | Where |
|---|---|
| A word, a language | `shop-lang-en.css`, one more file for each language |
| A colour, the logo, a font | The brand, or a style of your own: `docs/styles.md` of MLT |
| A button, a command, a field, a form, a dialog, a block, a state | By its ID: `docs/override.md` of MLT |
| A thing of your application, met in several places | An element of your own, on the bus: `docs/elements.md` of MLT |

Do not change a file of a library. Every one of these goes into a file of the application, so a new version of the library is taken by a new folder.

## 6. The built application

Nothing has to be compiled: the folder of step 1 is the application, and any host of files serves it. Two things are done for each version:

1. Give `shop.js`, `shop.css` and the other files of the application an address with the version in it, such as a folder `v2/`, so a host and a browser may keep them for ever. The page, the manifest and the worker keep their addresses, and are sent with `Cache-Control: no-cache`.
2. Fill the line `APP_FILES` of the worker with the version and the hash of every file, see [browser.md](browser.md). The hash of one file:

```sh
printf 'sha256-%s\n' "$( openssl dgst -sha256 -binary shop.js | openssl base64 -A )"
```

The hashes of the libraries need no network and no work: each brings the list of its files, `mlt261/library-files.txt` and `mpa261/library-files.txt`. A line is `sha256-<base64> <folder>/<file>`, and the address of a file is that of the library with this name behind it. Take the lines your application uses. The list is published in the folder of its files, so take both from one version.

- The host sends `.js` as `text/javascript`, `.svg` as `image/svg+xml` and the manifest as `application/manifest+json`, and the page over `https://`.
- The content security policy names every other host that a script, a style, a picture or the service comes from.

**Planned:** one build step that does both, and writes the page and the policy for each host. Until then a build of the application does them itself.
