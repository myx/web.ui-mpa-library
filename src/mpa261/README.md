# mpa261

What most applications need besides their interface: one WebSocket to a service, the keys that sign a person in, the model of what the service said, the choices a person made, what the service offers them, the requests on their way, the messages that the service pushes, the last lists for a start with no connection, what a person sees of a lost connection, the session with its end in every window, the addresses with the way back, and the application in the browser: its kept files, its install and the count on its icon. One ES module, `mpa.js`, with no build step and no dependencies, and a service worker, `mpa-worker.js`, as a file of its own. It imports nothing of `mlt261`, and knows no element and no style. An application makes both and joins them.

Audience: developers who connect a web application to a service.

## Use

```js
import { FrameTransport, BrowserKey, Model, signInWithKey } from "./mpa261/mpa.js";

const model = new Model();
const transport = new FrameTransport({ url: "/api" });
transport.addEventListener("session", ({ detail }) => model.load({ sessions: detail.sessions }));
transport.addEventListener("notice", ({ detail }) => applyNotice(model, detail));
transport.addEventListener("account", ({ detail }) => showSignIn(detail.providers));
transport.open();

await signInWithKey(transport, await BrowserKey.load());
const reply = await transport.ask("try-manage", { device: "s1" });
```

The application writes `applyNotice`: which command of its service changes which collection. It draws at the event `change` of the model, with `syncList` of `mlt261`, which stands in the project `ui-mlt-library`.

## The frame

Every message, both ways, is `{"sequence": n, "command": "...", "arguments": {...}}`. A reply carries the sequence of its request. A notification carries 0. A failure is `notify-error`, with `message` and `detail`. It may add `fields`, a text by field name, for the form that sent the request.

### A service that writes otherwise

`new FrameTransport({ url, dialect })` takes a dialect, for a service with a protocol of its own. It has two functions, and one left out stays as above.

| Function | Gives |
|---|---|
| `writeRequest({ sequence, command, arguments, session })` | The text of one message. `session` is the token, or `null`, for a service that wants it in every request |
| `readFrames(messageText, waitingSequences)` | The list of frames in one message, in the form above. It may be empty |

- **A dialect translates and decides nothing.** The session, the reconnection and the errors stay with the transport.
- The transport knows five names of commands. It sends `restore-session`, treats `invalidate-session` as a request of the session, and reads `session-data`, `account-expected` and `notify-error`. A dialect turns other names into these.
- A failure that does not say which request it answers goes to every request in `waitingSequences`. With none waiting it takes the sequence 0 and becomes a notice.

## The transport

| Event | When | `detail` |
|---|---|---|
| `state` | The connection changed | `offline`, `connecting`, `guest` or `member` |
| `session` | A session began, or was restored after a break | The whole model. It replaces the one on screen |
| `account` | A sign-in is needed | The reason, and the ways to sign in as `providers` |
| `notice` | The service told of a change | `{ command, arguments }` |
| `kept` | The service took what `keepSession` asked | `visit`, `week` or `none` |

- `ask` resolves to the reply, and rejects with a `FrameError`. Its `isUnsent` is true only where the service surely did not act. Its `fields` are those of the failure, or `null`.
- **Nothing is sent later or sent twice.** With no connection, `ask` fails at once. After a break the transport restores the session, and never a request: the person decides whether to act again.
- A broken connection is opened again after 1 second, then 2, 4 and so on up to 30, each shortened by a random part. The return of the network opens it at once, and so does `open` called again.
- `startWith(firstStep)` names what has to be done at each connection before the session is restored. `firstStep()` gives a promise, or `null` where there is nothing. `PersonSession` takes this place.
- `keepSession("visit")` or `keepSession("week")` keeps the session past a reload, in a cookie no script can read. `keepSession("none")` forgets it.

## The keys

| Class | What it is | Where it works |
|---|---|---|
| `BrowserKey` | A key of this browser. Its private half cannot be exported | A browser with Ed25519 in WebCrypto |
| `Passkey` | A passkey of the device or of a security key. Each use asks the person | A browser with passkeys, at a host name and not at an IP address |

`publicLine` is what the owner of the service registers. Both keys sign in the form of OpenSSH, so a service checks them with `ssh-keygen -Y verify`.

A passkey signs in from the browser it was made in. A reply does not name its public key, so another browser that shares the passkey does not know which line to name.

## The model

| Call | Does |
|---|---|
| `load({ name: [...] })` | Replaces the whole model. A collection it does not name becomes empty |
| `fill(name, records)` | Replaces one collection, in the order given |
| `put(name, record)` | Adds a record, or merges the given fields into it |
| `drop(name, key)` | Removes a record |
| `all(name)`, `get(name, key)` | Read the records, or one record or `null` |

- The key of a record is its `id`. `new Model({ keyFields: { people: "address" } })` names another field for a collection.
- **A record is frozen.** A change makes a new object, and a record that did not change stays the same object. A view compares by identity.
- The changes of one turn come in one `change` event. Its `detail` is a Map of the collection name to the Set of the changed keys. Data that is the same as before raises no event.

## The kept values

`new KeptValues("<prefix>", "<reach>")` keeps the choices of a person as text, in the storage of the browser. Each key begins with the prefix, so two applications of one host do not meet.

| Reach | Read from | Written to | For |
|---|---|---|---|
| `browser`, with none given | The browser | The browser | A style, a language |
| `window` | This window, else the browser | Both | A role: each window has its own, and a new one starts with the last of any |
| `visit` | This window | This window | An address kept over a sign-in |

| Call | Does |
|---|---|
| `get(name, fallback)` | The text, or the fallback where there is none. An empty text is a value |
| `set(name, text)` | Keeps it |
| `take(name, fallback)` | Reads it and forgets it |
| `getData(name, fallback)`, `setData(name, data)` | The same for a list or a record. One that cannot be read counts as not there |
| `clear()` | Forgets every value under the prefix, in the places of this reach. The reach `window` covers all of them |

- A full storage, or one that the browser closes to the page, stops nothing. The values then hold as long as the page.
- **Keep no secret and no record of the service here.** Any script of the page reads it, and it outlives a sign-out. The last lists have a part of their own, `KeptLists`, that drops them in time.

## What the service offers

```js
const personOffers = new PersonOffers({ listNames: ["sessions", "people", "asks"], listCommands: { asks: "asks-read" } });
const { mayCall, isHidden } = personOffers;
transport.addEventListener("session", ({ detail }) => personOffers.take(detail.user));
```

- `take({ offers, lists })` takes the commands and the lists of the role held. `take()` leaves the person none.
- `mayCall(command)` says whether the service carries out a command.
- `isHidden(list)` says whether the service gives no such list. `listCommands` names, for a list that a command reads, that command. A list that `listNames` does not have is the application's own, and is never hidden.
- **They hide, and protect nothing.** The service refuses by itself what a person may not do.

## Tasks and commands

```js
const tasks = new TaskRunner();
const page = await tasks.read("runs", () => transport.ask("runs-read", { state }));
if (!page) { return; }

followCommands(plane, { stop: (sessionId) => transport.ask("stop", { device: sessionId }) }, tellRefusal);
```

| Call | Does |
|---|---|
| `read(name, body, { isPressed })` | Gives the answer of `body(isWanted)`, or nothing where it came too late. A failure that came too late is dropped, any other is thrown |
| `start(name)` | Begins a task without a read, and gives the function `isWanted` |
| `cancel(prefix)` | Drops every task whose name begins so. With nothing, all of them |

- **A newer task of a name takes the place of the older.** Two reads that fill one list share a name.
- Call `cancel()` where the person or the role changes. An answer for the one before is then dropped.
- A request that was not sent, `isUnsent`, is dropped too, because a list that opens with no connection says nothing. With `isPressed` it is thrown: a person who pressed is told.
- A body of several requests asks `isWanted()` between them, and stops.
- **An act is no read.** It goes as a command and is never dropped, because the service may have done it.

`followCommands(plane, actions, tellRefusal)` joins the commands of a plane to what they do. An action gets the argument, the node pressed and the data. Where it gives a promise, the node waits for it. `tellRefusal(error)` hears of each failure once. A name that `actions` does not have is left to another listener.

### The address of a subject

```js
followCommands(plane, {
	...addressCommands({ plane, openTab, readAddress: (subjectId) => rows.get(subjectId).link ?? transport.ask("lamp-address", { lamp: subjectId }).then(({ link }) => link) }),
	...ownActions
}, tellRefusal);
```

`addressCommands` gives the commands `open-tab` and `open-address`. An action that follows under the same name takes the place of one.

- **`readAddress(subjectId)` says where the address of that subject comes from.** One that is known is given as it is, and nothing is asked. One that is made for a single use, or by a right, is asked of the service by the command for that subject, and a promise is given. Nothing means that nobody wants it any more.
- A known address opens its tab in the turn of the press. A browser may block a tab that comes after a wait.
- Where no tab comes, the dialog `link-blocked` of the plane shows the address. An address that is not of the web goes to the dialog `link`, and never to a tab.
- A refused request reaches `tellRefusal`, as that of any command.

## The lists and the messages of the service

```js
const serviceLists = new ServiceLists({ groups: {}, members: { rowName: "member", keyNames: ["group", "account"] }, status: { rowMessage: "notify-status", keyNames: ["device"] } });
serviceLists.addEventListener("change", () => model.fill("groups", serviceLists.all("groups")));
transport.addEventListener("session", ({ detail }) => serviceLists.load(detail));

const router = new MessageRouter({ transport, serviceLists, openScreen: () => currentScreen });
router.onMessage("notify-user", ({ user }) => showPerson(user));
```

An answer goes to the request that waits for it, and a late one is dropped. That is the work of the transport. A pushed message goes to the first of these that takes it:

1. The open screen, where its `takeMessage({ command, arguments })` answers true. A screen of `mlt` answers false until it is overridden.
2. The lists.
3. The application, by the name of the command, with `onMessage`.

A message that nobody takes is dropped, because a newer service may say more than this page knows.

| Rule of a list | Message | Effect |
|---|---|---|
| Always | `notify-<list>` with `{ <list>: rows }` | The list comes anew, and the others stay |
| `rowName` | `notify-<rowName>-add` and `-del` with `{ <rowName>: row }` | One row changes in its place, is added at the end, or goes |
| `rowMessage` | That command, which is itself the row | The same as an added row |

- `keyNames` are the fields that tell the rows of a list apart.
- `all(list)` gives the rows as they were sent. The application makes the records of its `Model` out of them.
- `load(answer)` takes every list at once, and `load({})` empties them. Call it where the person changes. `whole()` gives every list in that form.
- The event `change` has the message in its `detail`, or nothing after a `load`.

### A view that the service names

```js
new ServiceViews({
	transport, router, plane,
	screens: { order: ({ id }) => showOrder(id) },
	windows: { site: ({ link }) => showSite(link) },
	isBusy: () => plane.view.isTouched,
	offerView: (view, openNow) => showViewLine(view.name, openNow),
	tellRefusal: (viewError) => plane.openDialog("error", { detail: viewError.message })
});
```

The service pushes `notify-open` with these arguments, and the view opens:

| Argument | What it is |
|---|---|
| `kind` | `screen` or `window`, opened by the application, or `dialog`, opened by the plane by its ID |
| `name` | The name it was registered under |
| `data` | What its opener gets. For a dialog that is its text, its fields and its commands |
| `answer` | For a dialog that sends: `{ command, arguments }`. What the person typed goes to that command, with the button pressed as `action`. The `arguments` of the service go along, and no field replaces one of them |

- **A name that nobody registered is told by `tellRefusal`**, and so is a view that fails to open.
- **While `isBusy()` nothing opens by itself**, so a push takes no typed text away. `offerView` shows that something waits, and `openNow()` opens it once. The offer ends with the session.
- A browser opens a new tab only in the turn of a press. So a window opens inside the page, or by a button.

## The break and the return

```js
plane.addStates({ connecting: showConnecting, offline: showOffline });
new ConnectionGuide({ transport, plane, isOccupied: () => isAnythingOpen, onConnect: () => readSetup() });
transport.open();
```

| Case | What a person sees |
|---|---|
| The start | The state `connecting`, where nothing is open yet |
| A loss while something is open or typed | All of it stays. The plane has the word `offline`, for a line |
| A loss with nothing open | The state `offline`, once for all the tries that follow |
| The return | The session is restored and the lists come anew, by the event `session` of the transport |

- `isOccupied()` is asked at each loss, so it answers for that moment.
- `openKept()`, where it is given, is called in place of the state `offline`. It says whether it had something to show. See the next section.
- `onConnect()` is called once for each connection that the service answered, whoever is signed in.
- A request that was on its way is refused without `isUnsent`: it may have been done. Nothing is sent again by itself.
- The guide needs of the plane only `showConnection(word)` and `openState(name)`.

## The last lists

```js
const keptLists = new KeptLists({
	transport, serviceLists, keptValues: new KeptValues("shop."),
	readPerson: ({ user }) => user.isStaying ? { name: user.name, offers: user.offers } : null,
	openLists: ({ person, time }) => showOldLists(person, time)
});
new ConnectionGuide({ transport, plane, isOccupied, onConnect, openKept: () => keptLists.open() });
```

A start with no connection shows what the person had last, instead of an empty screen.

| Moment | What happens to the kept lists |
|---|---|
| A session starts, its connection is lost, or the page is hidden | They are written, with the time of that moment |
| A sign-out, in this window or in another, or a session that the service refuses | They go, and so do old ones on screen |
| Another person signs in | Theirs take the place |
| The end of the session, `expire` in seconds in `session-data`, or a week where the service names none | They are not shown any more, and go at the next start |

- `readPerson(sessionData)` gives what the application needs to show the lists of that person. **It gives no secret, and `null` for a person who did not choose to stay signed in.** Nothing is kept then.
- `openLists({ person, time })` shows them. The lists stand in `serviceLists` by then. Say on screen that they are old, and of what time.
- The token of the session is never among them. The return restores the session and brings the lists anew, by the event `session`.
- With old lists on screen every request is refused as `isUnsent`, as with any lost connection.
- An end of the session comes as the event `account` of the transport, also for old lists on screen.

## The session

```js
const transport = new FrameTransport({ url: "/api", readRole: () => keptRole });
const session = new PersonSession({ transport, channelName: "shop.session", keptValues: new KeptValues("shop."), readAccount: ({ user }) => user.account });
await session.actAs("role:cashier");
await session.signOut();
```

- `readRole()` gives the role a session starts in. It goes with a restore and with a sign-in, and the service decides.
- `actAs(role)` asks for one role at a time. A second ask is dropped while the first waits, and `askedRole` names that one for the screen.
- **A sign-out counts at once, with a connection and without.** `signOut()` answers `true` where the service knows of it, and `false` where that has to wait. Tell the person in the second case.
- With no connection the session, the screen and the last lists go at once. Only the service can drop the kept session. So the browser keeps the mark `signed-out`, with nothing of the person in it, and the kept session is dropped at the next connection. Nobody is restored before that. The mark goes when the kept session is dropped, or replaced by that of the next person.
- With a connection the kept session goes first. Where the service refuses that, nobody is signed out, and the caller is told. After that nobody stays signed in here, also where the connection breaks half way.
- The other windows of the browser with the same `channelName` and the same person end too, each with its own session. One with no connection leaves at once by `transport.forgetSession()`, and asks for no session on its return.
- Each end comes as the event `account` of the transport. The application drops there what it holds of the person.

## The flows, and the sign-in

```js
const signInFlow = new StepFlow({
	steps: signInSteps({ transport, keepTime: "week", openKey: async (wayName) => wayName === "key" ? BrowserKey.load() : null, leaveFor: async (wayName) => location.assign(`/api/sign-in/${wayName}`) }),
	firstStep: "ways",
	showStep: (stepName, flowData) => drawSignIn(stepName, flowData)
});
transport.addEventListener("account", () => signInFlow.open());
transport.addEventListener("session", () => signInFlow.end());
await signInFlow.take("mail-code", "ada@example.org");
```

A step is a name with its acts. An act takes the argument and what the flow holds. It answers `[nextStep, values]`, or nothing to stay.

| Step of the sign-in | Its acts | What it holds to be shown |
|---|---|---|
| `ways` | `sign-in` with a way, `mail-code` with an address | `email`, after a step back |
| `code` | `code-sign-in` with the code, `mail-code` for a new one, `back` | `email`, and `isRefused` after a wrong code |
| `unregistered` | `sign-in` once more, `back` | `keyLine`, the public line of a key that the service does not know, and `wayName` |

- `take(act, argument)` does an act of the step on screen. An answer that comes after another step was shown leads nowhere. A failure is thrown whenever it comes.
- `show()` puts the step on screen again, after a break of the connection. What it holds is still there, so a code from the mail still counts.
- `open()` begins with nothing of the time before, and `end()` forgets it all.
- To replace a step or to add one, name it beside those of the library: `steps: { ...signInSteps(…), ways: { "sign-in": () => ["terms"] }, terms: { agree: () => ["code"] } }`.

## Addresses and the way back

```js
const addressBook = new AddressBook({ visitValues, openFirst: showHome, openUnknown: () => plane.openState("unknown") });
addressBook.registerAddress("order", (orderId, isWanted) => showOrder(orderId));
transport.addEventListener("session", () => addressBook.open());
transport.addEventListener("account", () => addressBook.close());
```

- An address is `#<kind>:<text>`. `addressOf(kind, text)` writes a whole one, for a link or a copy button.
- `open()` opens what the address names. After that a changed address opens by itself, until `close()`.
- While nobody is signed in the book is closed. An address that comes then waits, and the sign-in stays on screen.
- An unknown kind, an empty text or a broken one goes to `openUnknown()`.
- An opener that has to ask the service first calls `isWanted()` before it shows the answer. It is false once another address stands or the book was closed.
- `keep()` holds the address while a sign-in leaves the page, and `takeKept()` brings it back at the next start. `clear()` takes it off, so that the same one opens again.

`ScreenTrail` holds the screens that led to the open one by a link. `stepsOn(screen, state)` gives the steps for what the link opens, and `enter(screen, steps)` is called with every screen that opens. `lastStep()` says where Back leads. Any other way lets the kept screens go, by their `release()`. Its `depth` is what `BackSteps` of `mlt` counts.

## The files, and a new version

The worker keeps every file of one version in the browser, so the application opens with no connection. A copy of `mpa-worker.js` stands on the host of the page, at the root of the application, because a browser takes no worker from another host. The build fills one line of it:

```js
const APP_FILES = { name: "shop", version: "v2", files: { "/": "sha256-…", "/shop.js": "sha256-…", "https://cdn.example/shop.css": "sha256-…" } };
```

- `name` tells the kept files of applications on one host apart. `files` has the address of every file, the page included, with its hash as `integrity` writes it.
- **A version is taken whole or not at all.** One file that does not match its hash leaves the running version as it is.
- Only the addresses of the list are answered from the browser. The service, the return of a sign-in and any other address always go to the network. The page is the same whatever its query says.
- With the line not filled in, the worker keeps nothing.

```js
const keptFiles = new KeptFiles({ workerUrl: "/shop-worker.js", filesName: "shop", offerVersion: () => showVersionLine() });
keptFiles.start();
transport.addEventListener("session", () => keptFiles.look());
```

| Call | What it does |
|---|---|
| `start()` | Registers the worker, and says whether the browser keeps the files. Where it does not, the application runs all the same |
| `offerVersion()`, given by the application | A new version is there whole. The first one of a browser is not offered |
| `startVersion()` | Starts the new version, and loads the page anew once it runs. **Ask before it where something typed is not sent.** |
| `look()` | Looks for a new version. With no network nothing happens |
| `drop()` | Drops the worker and every kept version, and nothing of another application |

## The install, and the count on the icon

```js
const installOffer = new InstallOffer({ onInstalled: () => menus.draw() });
const installSteps = await installOffer.ask();
installSteps && plane.openDialog("install", { text: installWords[installSteps] });
followCount({ transport, serviceLists, readCount: () => serviceLists.all("questions").length });
```

- Make `InstallOffer` as the page starts, because the browser offers once and early. The offer is held until the person asks.
- `isPossible` says whether to show the entry: the page runs in a tab, and was not installed since it opened.
- `ask()` gives `null` where the browser asked the person. Otherwise it gives the word of the steps by hand: `ios`, `mac` or `other`. Safari and Firefox make no offer.
- `followCount` shows the count at each change of the lists, and takes it off when nobody is signed in. A browser with no such count is left alone.

## Extend

A new kind of key extends `SshKey`, and writes its parts with `packParts`. It gives its type, its public blob, and `signBytes`, which answers the SSH signature of some bytes.
