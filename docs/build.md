# The build of an application

One step makes the files of an application ready for each of its hosts. Back to [README.md](../README.md).

Audience: developers who bring an application to its host.

```sh
python3 build-application.py shop/application-build.json built/
```

It compiles nothing and needs nothing but Python 3. For each host it writes:

| What | For what |
|---|---|
| `built/<host>/www/` | The files to serve |
| `built/<host>/headers.json` | What the host sends with them, by address |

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
| `hosts` | A name and its settings for each host. `{}` is a host that serves everything itself |

| Setting of a host | What it is |
|---|---|
| `libraries` | The address of a CDN that has the libraries. With none they are copied to the host |
| `service` | The other hosts that the application talks to. Its own host is allowed always |
| `allow` | More sources by the name of a directive of the policy |

## What it does

- **A version is made of the content.** Its name is a hash of every file, so the same files give the same version, and one changed letter gives another. Nobody writes it.
- **Every file but three stands in a folder of the version**, such as `v3f09…/shop.js`, and may be kept for ever. The page, the worker and the manifest keep their addresses, with the pictures that the manifest names.
- **The addresses are rewritten**: those of the page, those of the stylesheets, and those of `import` in the scripts. So `../ui-mlt-library/src/mlt261/index.js` of the source becomes the file of the version, or that of the CDN.
- **The line `APP_FILES` of the worker is filled** with every file and its hash, see [browser.md](browser.md).
- A script or a style that the page takes from the CDN gets its hash as `integrity`.
- Only the libraries that the application names come in, and those that they name.

## The policy

`headers.json` has the headers by address. An address that ends with `/` holds for all below it, and the longest one that fits counts.

The security policy of the page allows its own host, the CDN and the `service`, and nothing else. It allows no script and no style in the page itself, so the build refuses a page that has one.

The `Content-Security-Policy` goes with the page as a header. Written into the page as a `<meta>` it would not say who may frame the page.

- A sign-in provider needs no place in the policy. `ProviderTrip` leaves the page for the service, and the service sends the browser on, so the page loads nothing from the provider.
- The host of a CDN says itself who may load from it (CORS). This step knows the hosts of one application only, and writes no such list.

## What it refuses

It ends with one line and writes nothing where:

- a page, a stylesheet or an `import` names a file that is not there.
- a file of a library is not the one of its list. Take the folder of one version whole.
- the page holds a script, a style, or an element with `style="…"` or a handler such as `onclick="…"`. Put it into a file of its own.
- a script names a file against the page, as `fetch("./words.json")`. The files of a version stand in their folder, and the page does not. Write `fetch(new URL("./words.json", import.meta.url))`.
- the address of a CDN does not begin with `https://` or does not end with `/`. An address of this machine is taken, for a test.
- the output folder stands inside the folder of the application, or that of a host was made by no build.
- a setting has a name that is not in the tables above.

## To the host

- Copy `www/` over what is there, and leave the older folders of versions for some days. A browser with an open page still asks for them.
- Copy the folder of the version first, and the page and the worker last.
- Publish the libraries at the CDN before a page that names them. The list says which files the page needs.
