# The build of an application

One step makes the files of an application ready for each of its hosts. Back to [README.md](../README.md).

Audience: developers who bring an application to its host.

```sh
python3 build-application.py shop/application-build.json built/
```

It compiles nothing and needs nothing but Python 3, and `awk` for `SATURATION`. For each host it writes:

| What | For what |
|---|---|
| `built/<host>/www/` | The files to serve |
| `built/<host>/headers.json` | What the host sends with them, by address |
| `built/<host>/status-pages.json` | The page of each status, by its address. It is there only where `statusPages` names one |

## The settings

```json
{
	"name": "shop",
	"libraries": ["../ui-mpa-library/src", "../ui-mlt-library/src"],
	"hosts": {
		"shop.example": {},
		"shop.other.example": {
			"libraries": "https://static.myx.nz/",
			"service": ["wss://api.other.example"],
			"allow": { "img-src": ["https://photos.example"] }
		}
	}
}
```

`example/application-build.json` is such a file. Every path in it is read from its own folder.

| Setting | What it is |
|---|---|
| `name` | The name in the list of the worker, which tells the kept files of applications on one host apart |
| `folder` | The folder of the application. With none it is that of the settings file |
| `page`, `worker` | `index.html`, and `<name>-worker.js`. Where the application has no such worker, that of MPA is taken |
| `libraries` | The folders that hold the folders of the libraries, such as a `src/`. With none it is the folder of the settings file |
| `leaveOut` | Names that stay out, such as `*.map`. A name that begins with a dot, and `*.md`, stay out always |
| `statusPages` | The page that the server shows for a status, such as `{ "404": "not-found.html" }`, see [below](#pages-of-a-status) |
| `fixedFiles` | The files that keep their address in every version, such as `["sign-in/silent.html"]`, see [below](#files-at-a-fixed-address) |
| `allow` | More sources by the name of a directive of [the policy](#the-policy), for every host |
| `hosts` | A name and its settings for each host. `{}` is a host that serves everything itself |
| `prefix` | The first part of the variables in which a site says how it runs the application, such as `SHOP`, see [below](#a-site-from-its-variables). With it `hosts` may be left out |

| Setting of a host | What it is |
|---|---|
| `cdn` | The address of a CDN that has all files of the page, see [below](#files-from-a-cdn). With none the host serves them |
| `libraries` | The address of a CDN that has the libraries. With none they stand with the files of the application |
| `service` | The other hosts that the application talks to. Its own host is allowed always |
| `allow` | The same for this host alone, beside those of the application |
| `values` | What differs from host to host, such as `{ "service": "wss://api.example" }`, see [below](#values-of-a-host) |
| `versions` | A folder with the versions before, see [below](#the-versions-before) |

## A site from its variables

An organisation that runs the application on its own host writes no settings file. It says in variables what differs there, and the build reads them from its environment. In a workspace of `myx.distro` they stand under `Provides:` in the `project.inf` of the host, and [the prepare stage](#the-prepare-stage-of-a-host) hands them on:

```
image-prepare:context-variable:SHOP_PAGE:ensure:shop.example/web-shop \
image-prepare:context-variable:SHOP_DOMAIN:define:shop.example \
image-prepare:context-variable:SHOP_SERVICE:define:wss://api.example \
image-prepare:context-variable:SHOP_IMAGES:ensure:https://photos.example \
```

The first part of each name is the `prefix` of the application. The ending means the same in every application:

| Ending | What it says | With none |
|---|---|---|
| `PAGE` | The folder of the application among the sources, for the prepare stage. It holds the settings file, `application-build.json` | |
| `DOMAIN` | The host name of the site. It is needed | |
| `CDN` | The address of a CDN that has all files of the page, see [below](#files-from-a-cdn) | The host serves them |
| `LIBRARIES` | The address of a CDN that has the libraries. It counts for them where `CDN` is set too | They stand with the files of the application |
| `SERVICE` | The address of the service, `https://` or `wss://`. It fills `<meta name="service">` of the page, and the policy allows its host | What the page says |
| `FRAMES`, `IMAGES`, `CONNECTS`, `SCRIPTS`, `STYLES` | Other hosts whose pages may stand in a frame, and whose pictures, connections, scripts and styles the page may use | None |
| `NAME`, `SHORT` | The name of the application there, up to 40 letters, and the one under its icon, up to 12 | The name of the application. With no `SHORT`, `NAME` serves |
| `ABOUT` | What it is, in one line up to 200 letters | What the application says |
| `MARK` | The logo, an `.svg` file, with its icons beside it, see [below](#the-name-and-the-logo-of-a-site) | That of the application |
| `IDENTITY` | The `id` of the manifest, an address that begins with one `/`, see [below](#the-name-and-the-logo-of-a-site) | That of the application |
| `COLOUR`, `BACKGROUND` | The theme colour, and the colour while the installed application starts, as `#rrggbb` | Those of the application |
| `BACK`, `FRONT`, `PANE`, `INK` | The ground of the page, the heads and main buttons, the pane of the menus, and the text, as `#rrggbb`, see [below](#the-font-and-the-colours-of-a-site) | Those of the style |
| `LANGUAGE` | The language of the page before its script runs | That of the page |
| `LOOK` | The style before a person or a setup chooses one, such as `soft` | The one that the page names |
| `FONT` | A font file, alone in a folder with its licence, see [below](#the-font-and-the-colours-of-a-site) | The font of the style |
| `SATURATION` | How many per cent of its colour that style keeps, from `0` to `100` | `100` |
| `VALUE_<NAME>` | A text of the application's own, up to 200 letters, for the `<meta>` of that name, see [below](#values-of-a-host) | What the page says |
| `VERSIONS` | A folder with the versions before, see [below](#the-versions-before). Its path begins where that of `MARK` does | None |

- With `DOMAIN` the build is for this site alone, and leaves the `hosts` of the settings file out.
- A list has commas or line breaks between its origins. Each is `https://` and a host, with a port where it needs one. `CONNECTS` takes `wss://` too.
- Give each origin its own line with `ensure`, or all of them in one `define`. One `insert` or `ensure` with commas in it arrives damaged, and the build refuses it.
- A script of another host can do in the page whatever the application can. So the build names each host of `SCRIPTS` in a line.
- An ending that the build does not know changes nothing, and is named in a line.
- Give each application on a host a prefix of its own. They share one environment, and the build of one cannot see another.

### The name and the logo of a site

The build puts them in where the application has its own, in the page, in the pages of a status and in the manifest. So write the page as for one application, and nothing marks a place:

```html
<title>Shop</title>
<link rel="icon" href="i/shop.svg">
<link rel="stylesheet" href="mlt261-styles/mlt-style-baseline.css">
<link rel="stylesheet" href="shop-lang-en.css">
…
<noscript><img src="i/shop.svg" alt="Shop"> Shop needs JavaScript.</noscript>
```

- **Name.** The `<title>` of the first page is the name of the application. Wherever that word stands in a text of a page, or in an `alt`, `title`, `content` or `aria-label`, the name of the site goes over it. A script does not change: one that shows the name reads it from the page.
- **Logo.** The `.svg` that the first page names with `rel="icon"` is the logo of the application. The file of the site takes its place under the same address, so it stands also in the `<noscript>` and in the page of a status.
- **Icons.** A `.png` whose name begins as that of the logo, such as `i/shop-192.png`, is one of its icons. The site has its own beside `MARK`, such as `own-192.png` beside `own.svg`. One that the site lacks is named in a line and left out, so no page shows the icon of another.
- **Other drawings.** An `.svg` whose name begins so too, such as `i/shop-wide.svg` for a wide head, is another drawing of the logo. The site has its own as `own-wide.svg`. Where it has none the logo itself stands there, and a line says so. So give no other picture such a name.
- **`favicon.ico`** at the top of the application is the one of the site, `own.ico` beside `own.svg`. One that the site lacks is left out. Browsers ask for it at that address, so name it in `fixedFiles` too.
- **Identity.** A browser knows an installed application by the `id` of its manifest. Where a site had another application before, `IDENTITY` with the `id` of that one makes the new one its next version. The former manifest may have none: its `id` is then its `start_url`. Never change it later, or people have two applications.
- The path of `MARK` begins at the folder of the sources in `MDSC_SOURCE`, which the prepare stage sets. With none it begins at the folder of the settings file.
- **Language and look.** The build changes the address of each `…-lang-<language>.css` and `mlt-style-<look>.css` of the page. It refuses one that is not there.
- Of the `<meta>` tags, it fills `application-name`, `apple-mobile-web-app-title`, `description` and `theme-color` where the page has them.

### The font and the colours of a site

- **Font.** `FONT` is a `.woff2`, `.woff`, `.ttf` or `.otf` file, and its path begins where that of `MARK` does. All files of its folder are served as `site-font/`, so keep nothing there but the font and its licence. Each page gets one more stylesheet that names the font in `--ui-font`. A font that the application sets on an element itself wins over it.
- **Colours of the organisation.** `BACK`, `FRONT`, `PANE` and `INK` go into the style of the page, each with the colours that belong to it, such as a text that is read on it. So the page has them from its first moment, and with no JavaScript too. `BACK` decides whether the page is light or dark. The program is `styles/brand-style.awk` of `ui-mlt-library`, and gives what `brandProperties` of its `brand.js` gives, so an application needs no script for these four.
- `COLOUR` and `BACKGROUND` are for the browser and the start of the installed application, and change nothing in the page. Give them too, where they are to fit.
- **Density of the colours.** With `SATURATION` the build makes the style of the page paler, under its own name. The other styles stay as they are, and so do texts, pictures and the marks of a state. The program for it is `styles/saturate-style.awk` of `ui-mlt-library`, so one of the `libraries` has to be the `src/` of that project.
- `SATURATION` leaves the four colours of the organisation as they are.
- A style that comes from the CDN of `LIBRARIES` is the same for every site, so `SATURATION` and the four colours are refused with it.

### The prepare stage of a host

A host of `myx.distro` that requires `myx/ui-mpa-library` gets its applications built when its image is prepared. `host/scripts/prepare-application.txt` does it, and the `project.inf` of this library declares that script. It builds every application that a `PAGE` names, into a folder with the name of the site:

```
web-applications/shop.example/www/
web-applications/shop.example/headers.json
```

The host then says where those files go, such as `image-install:deploy-sync-files:web-applications:/usr/local/www/applications`. Setting up its web server is the work of its own install step. A host that names no application gets no such folder.

- Give `PAGE` with `ensure`. Two applications with one prefix then show, and the prepare stops. With `define` the later one wins without a word.
- The prepare stops too where two applications have one `DOMAIN`, where a folder or a `DOMAIN` is missing, where the settings file has another `prefix`, and at any fault that the build finds. Nothing reaches the host then.
- An install step reads variables of its own stage, so `DOMAIN` stands in both. Let that step take the folder with the name of its `DOMAIN`, and stop where there is none. So two names that differ are found.
- A `PAGE` whose folder has no `application-build.json` has a build of its own, and is left alone.
- The sources need this library, and `ui-mlt-library` where the application names it.

## What it does

- **A version is made of the content.** Its name is a hash of every file, so the same files give the same version, and one changed letter gives another. Nobody writes it.
- **Almost every file stands in a folder of the version**, such as `v3f09…/shop.js`, and may be kept for ever. The page, the pages of a status, the worker and the manifest keep their addresses, with the pictures that the manifest names and the `fixedFiles`.
- **The addresses are rewritten**: those of the page, those of the stylesheets, and those of `import` in the scripts. So `../ui-mlt-library/src/mlt261/index.js` of the source becomes the file of the version, or that of the CDN of the libraries.
- **The line `APP_FILES` of the worker is filled** with every file and its hash, see [browser.md](browser.md).
- A script or a style that the page takes from a CDN gets its hash as `integrity`.
- Only the libraries that the application names come in, and those that they name.

## Files from a CDN

Two settings of a host name a CDN, and both may be set. In the variables of a site they are `CDN` and `LIBRARIES`.

- **`libraries`** is a CDN that has the libraries as they are published, such as `https://static.myx.nz/`. Many applications share these files.
- **`cdn`** is a CDN for this application. The page takes every script, style and picture from the folder of the version there, such as `https://cdn.example/shop/v3f09…/shop.js`. The libraries stand in that folder too, unless `libraries` names another place.

With `cdn`:

- Only the pages, the worker, the manifest and the pictures of the manifest come from the host.
- `www/` has the folder of the version as before. Copy that folder to the CDN as it is, before the page goes to the host.
- A new version is a new folder, so the CDN may keep each file for a year. Leave the older folders there for some days.
- The CDN has to answer with `Access-Control-Allow-Origin`. A browser takes a script or a style with a hash from another host only so.
- A browser starts no `new Worker(…)` from another host, so an application that has one leaves `cdn` out. The service worker is no such case: it stays with the host.

## Pages of a status

A page of a status is a file of the application, such as `not-found.html`. One page may serve several statuses, from 400 to 599.

**A page that says its status is written once, for one of them.** Mark that number with `data-status` on any element:

```html
<html data-status="404">
<title>404 - Shop</title>
…
<h1>Error 404</h1>
```

- With `{ "403": "fault.html", "404": "fault.html" }` the build makes `fault-403.html` and `fault-404.html` of it, and `fault.html` itself is not served.
- In each, its own status goes over the number in `data-status`, and wherever that number stands as a word in a text, or in an `alt`, `title`, `content` or `aria-label`.
- A stylesheet can give each status its words, as `[data-status="403"] h2::after { content: "Not for you"; }`.

For every page of a status:

- It keeps its address, as the first page does, and has the same headers.
- The server shows it at the address that was asked for, whatever that is. So its files are named from the root of the host, such as `/v3f09…/shop.css`. The application has to stand at the root of its host for this.
- Begin a link in it with `/`, such as `<a href="/">`. The build refuses one that depends on the asked address.
- The worker does not keep it. An address that the worker does not know goes to the server.

`status-pages.json` is for the one who sets up the server:

```json
{ "404": "/not-found.html", "502": "/fault-502.html" }
```

The server sends that page with the status itself, and with the headers that `headers.json` has for the page. The build sets up no server.

## Files at a fixed address

Some addresses are known to others: the page that a sign-in service sends the browser back to, or a worker that takes the place of an older one. Name such files in `fixedFiles`, by their path in the application.

- Each stands at that path in every version, and a browser asks for it anew each time (`no-cache`).
- **A page** gets the name, the language and the values of the site, and the policy of the first page. **A script** gets the policy of a worker. The files that they name come from the folder of the version, or from the CDN.
- It is no file of the version, so the worker does not keep it, and it is not there without a connection.
- A script or a stylesheet of the version may name one, and with `cdn` it may not: the CDN has no such file.
- The page, the pages of a status and the worker keep their addresses without that, and are refused here.

## Values of a host

Write a `<meta>` for each value into the page. Its `content` is what a host with no such value gets:

```html
<meta name="service" content="/api">
```

The build fills it with the value of the host, in the first page and in each page of a status that has it. The application reads it there:

```js
const serviceUrl = document.querySelector('meta[name="service"]').content;
```

- A site says it in a variable, with the name of the `<meta>` in capitals and `_` for each `-`: `SHOP_VALUE_SIGN_IN_ADDRESS` fills `<meta name="sign-in-address">`. What an ending of its own says, such as `SERVICE` or `COLOUR`, is refused there.
- A value is a text, and everybody who opens the page can read it. Put no secret there.
- The value `service` opens nothing in the policy. Name the host of the service under the setting `service` too.
- Other values give another version, so two hosts with different values have two versions.

## The versions before

A browser with an open page still asks for the files of the version that it began with. Where the copy to the host deletes what is not in `www/`, those files have to be in it. Keep the older folders in one folder, and name it with `versions` or `VERSIONS`:

```
versions/v3f09…/shop.js
versions/v81aa…/shop.js
```

- Each folder is served beside the new one, as it is and under its own name, and `headers.json` keeps it as long. A folder of another build may stand there too.
- They are no part of the new version, so its name stays the same with them or without.
- Copy the folder of a version there from `www/` when you publish it, and take out those that are some days old. The build does neither.
- A name that begins with a dot, and `*.md`, may stand beside them and stay out.

## One site on several hosts

The files of one site may go to hosts of two kinds, such as all of them to a static host, and the page, the worker and the manifest to another one. Each may run the build by itself: **the same sources with the same variables give the same files, byte for byte**, so both have one version. The time, the machine and the output folder are no part of it. Copy to the static host first.

## The policy

`headers.json` has the headers by address. An address that ends with `/` holds for all below it, and the longest one that fits counts.

The security policy of the page allows its own host, the CDNs and the `service`, and nothing else but what `allow` adds. It allows no script and no style in the page itself, so the build refuses a page that has one.

The `Content-Security-Policy` goes with the page as a header. Written into the page as a `<meta>` it would not say who may frame the page.

- **What the application itself needs everywhere stands in its own `allow`**, such as `{ "frame-src": ["'self'", "https:"] }` where it shows devices of people at addresses that nobody knows before. Every site then has it, and adds its own with `FRAMES` and the others.
- Open there only what cannot be named. A source as wide as `https:` for `script-src` lets any host run code in the page.
- A sign-in provider needs no place in the policy. `ProviderTrip` leaves the page for the service, and the service sends the browser on, so the page loads nothing from the provider.
- The host of a CDN says itself who may load from it (CORS). This step knows the hosts of one application only, and writes no such list.

## What it refuses

It ends with one line and writes nothing where:

- a page, a stylesheet or an `import` names a file that is not there.
- a script takes a name from another script that does not export it, as when the application is newer than the libraries beside it. The line names both. One such name, and no browser starts the application.
- a `.png` of the manifest has another size than its `sizes` says, or is no PNG. A browser leaves such an icon out, and may then not install the application. A manifest that is no JSON is refused too.
- a file of a library is not the one of its list. Take the folder of one version whole.
- the page, or a page of a status, holds a script, a style, or an element with `style="…"` or a handler such as `onclick="…"`. Put it into a file of its own.
- a script names a file against the page, as `fetch("./words.json")`. The files of a version stand in their folder, and the page does not. Write `fetch(new URL("./words.json", import.meta.url))`.
- the address of a CDN does not begin with `https://` or does not end with `/`. An address of this machine, `http://127.0.0.1` or `http://localhost` with or without a port, is taken for a test, in the variables of a site too.
- the output folder stands inside the folder of the application, or that of a host was made by no build.
- a setting has a name that is not in the tables above.
- a variable of a site is not what its table says, or `DOMAIN` is missing where another one is set. The line names the variable.
- a page of a status is not there, is the first page, or has a link that depends on the asked address. Also where the page made for a status would go over a file of the application.
- the folder of the versions before is not there, or holds something else than folders, or one with a name that the application has.
- a name in `fixedFiles` is no file of the application, or keeps its address without that.
- `allow` has something else than a list of sources, or a source with a space, a `;` or a comma in it.
- a value is no text, or no page has a `<meta>` of its name.
- a script or a stylesheet of the application has the name of one of the `hosts` in it, in a comment too. These files are the same for every host, so the name goes into the `values`. A name with no dot, such as `localhost`, is not looked for.

## To the host

- Copy `www/` over what is there, and leave the older folders of versions for some days. Where the copy deletes them, [name them to the build](#the-versions-before).
- Copy the folder of the version first, and the page and the worker last.
- Publish what comes from a CDN before a page that names it. The list says which files the page needs.
- Some servers answer `index.html` with a redirect to its folder. Where such a server has `index.html` as the index of that folder too, the page leads to itself for ever. Give the page another name as you copy it there, and name that file as the index.
