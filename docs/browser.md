# The application in the browser

The kept files, a new version, the install and the count on the icon. Back to [README.md](../README.md).

Audience: developers who connect a web application to a service.

## The files, and a new version

The worker keeps every file of one version in the browser, so the application opens with no connection. A copy of `mpa-worker.js` stands on the host of the page, at the root of the application, because a browser takes no worker from another host. The build of the application, see [build.md](build.md), fills one line of it:

```js
const APP_FILES = { name: "shop", version: "v2", files: { "/": "sha256-…", "/shop.js": "sha256-…", "https://cdn.example/shop.css": "sha256-…" } };
```

- `name` tells the kept files of applications on one host apart. `files` has the address of every file, the page included, with its hash as `integrity` writes it.
- **A version is taken whole or not at all.** One file that does not match its hash leaves the running version as it is.
- Only the addresses of the list are answered from the browser, and any other goes to the network. The page is the same whatever its query says. So a sign-in elsewhere returns to an address of the service, which is not in the list.
- With the line not filled in, the worker keeps nothing.
- A page whose security policy asks for Trusted Types names the policy of the worker beside that of MLT: `require-trusted-types-for 'script'; trusted-types mlt-chrome mpa-worker`. Without the name `start()` answers `false`.

```js
const unsentGuard = new UnsentGuard({ plane, hasUnsent: () => letterField.value !== "" });
const keptFiles = new KeptFiles({
	workerUrl: "/shop-worker.js", filesName: "shop", offerVersion: () => showVersionLine(),
	reloadPage: () => { unsentGuard.release(); location.reload(); }
});
keptFiles.start();
transport.addEventListener("session", () => keptFiles.look());
```

| Call | What it does |
|---|---|
| `start()` | Registers the worker, and says whether the browser keeps the files. Where it does not, the application runs all the same. From then on each return of a person to the page looks for a new version |
| `reloadPage`, `workerHost`, `cacheStore`, given to the constructor | Other ways to load the page, to register the worker and to keep files, as for a test |
| `offerVersion()`, given by the application | A new version is there whole. The first one of a browser is not offered. Show the offer on every screen, the one for nobody signed in too, as with `plane.showLine` of MLT: until it is taken, a reload goes on with the kept version |
| `startVersion()` | Starts the new version, and loads the page anew once it runs. The command `new-version` of `pageCommands` asks before it where something typed is not sent |
| `look()` | Looks for a new version, as at a return of the connection. With no network nothing happens |
| `drop()` | Drops the worker and every kept version, and nothing of another application |

## Text that is not sent

`UnsentGuard` keeps what a person typed. `hasUnsent()` is asked at each moment that would lose it. With a `ScreenTrail` it looks at the held screens too, see [state.md](state.md).

| Call | What it does |
|---|---|
| `leave(act, { dialogId, ...data })` | Does the act at once with nothing unsent. Else it opens the dialog `leave`, or that of `dialogId`, and does the act after a yes. Use it for a change of role, a sign-out or another screen |
| `release()` | The browser asks no more. Call it right before the application loads the page itself |

While something is unsent, the browser asks by itself before the page is closed or left.

## The install, and the count on the icon

```js
const installOffer = new InstallOffer({ onInstalled: () => menus.draw() });
followCommands(plane, { ...pageCommands({ plane, unsentGuard, keptFiles, installOffer, readInstallSteps: (stepsWord) => installWords[stepsWord] }), ...ownActions }, tellRefusal);
followCount({ transport, serviceLists, readCount: () => serviceLists.all("questions").length });
```

- Make `InstallOffer` as the page starts, because the browser offers once and early. The offer is held until the person asks.
- `pageCommands` gives the commands `install` and `new-version`, each where its part is given. An action that follows under the same name takes the place of one.
- `isPossible` says whether to show the entry: the page runs in a tab, and was not installed since it opened.
- `ask()` gives `null` where the browser asked the person. Otherwise it gives the word of the steps by hand: `ios`, `mac` or `other`. Safari and Firefox make no offer.
- `followCount` shows the count at each change of the lists, and takes it off when nobody is signed in. A browser with no such count is left alone.
- Both take `browser`, another `navigator`, as for a test.
