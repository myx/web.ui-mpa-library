# The service

How an application speaks with its service: the connection, the requests, the lists and what the service pushes. Back to [README.md](../README.md).

Audience: developers who connect a web application to a service.

## Connect

```js
import { FrameTransport, BrowserKey, Model, signInWithKey } from "./mpa261/mpa.js";

const model = new Model();
const transport = new FrameTransport({ url: "/api" });
transport.addEventListener("session", ({ detail }) => model.load({ sessions: detail.sessions }));
transport.addEventListener("notice", ({ detail }) => applyNotice(model, detail));
transport.addEventListener("account", ({ detail }) => showSignIn(detail.providers));
transport.open();

signInButton.addEventListener("click", async () => signInWithKey(transport, await BrowserKey.load()));
manageButton.addEventListener("click", () => transport.ask("try-manage", { device: "s1" }));
```

After `open()` a request waits for the event `account` or `session`. Before one of them came, `ask` fails.

The application writes `applyNotice`: which command of its service changes which collection. It draws at the event `change` of the model, for instance with `syncList` of MLT.

## The frame

Every message, both ways, is `{"sequence": n, "command": "...", "arguments": {...}}`. A reply carries the sequence of its request. A notification carries 0. A failure is `notify-error`, with its reason as `detail`. It may add `fields`, a text by field name, for the form that sent the request.

### A service that writes otherwise

`new FrameTransport({ url, dialect })` takes a dialect, for a service with a protocol of its own. It has two functions, and one left out stays as above. `FRAME_DIALECT` holds the two that stand there by themselves.

| Function | Gives |
|---|---|
| `writeRequest({ sequence, command, arguments, session })` | The text of one message. `session` is the token, or `null`, for a service that wants it in every request |
| `readFrames(messageText, waitingSequences)` | The list of frames in one message, in the form above. It may be empty |

- **A dialect translates and decides nothing.** The session, the reconnection and the errors stay with the transport.
- The transport knows six names of commands. It sends `restore-session`, adds the role to that one and to `sign-in-verify`, treats `invalidate-session` as a request of the session, and reads `session-data`, `account-expected` and `notify-error`. A dialect turns other names into these.
- Where a failure of the service does not say which request it answers, `readFrames` gives one frame for each of `waitingSequences`. With none waiting it gives one with the sequence 0, which becomes a notice.

## The transport

| Event | When | `detail` |
|---|---|---|
| `state` | The connection changed | `offline`, `closed` after `close()`, `connecting`, `guest` or `member` |
| `session` | A session began, or was restored after a break | The whole model. It replaces the one on screen |
| `account` | A sign-in is needed | The reason, and the ways to sign in as `providers` |
| `notice` | The service told of a change | `{ command, arguments }` |
| `kept` | The service took what `keepSession` asked | `visit`, `week` or `none` |

- `ask` resolves to the reply, and rejects with a `FrameError`. Its `isUnsent` is true only where the service surely did not act. Its `command` is the name of the request, its `detail` the reason, and its `fields` are those of the failure. The reason is the text of the service, or a short English one where the library itself found the fault, such as `no answer`.
- **Nothing is sent later or sent twice.** With no connection, `ask` fails at once. After a break the transport restores the session, and never a request: the person decides whether to act again.
- A broken connection is opened again after 1 second, then 2, 4 and so on up to 30, each shortened by a random part. The return of the network opens it at once, and so does `open` called again.
- `startWith(firstStep)` names what has to be done at each connection before the session is restored. `firstStep()` gives a promise, or `null` where there is nothing. `PersonSession` takes this place.
- `keepSession("visit")` or `keepSession("week")` keeps the session past a reload, and `keepSession("none")` forgets it. It is a `POST` to the address of the service over HTTP, with the time in the header `X-Portal-Keep` and the token as its body. With `none` the body is empty. The service answers with a cookie that no script can read, and restores the session from it when `restore-session` brings no token.

| Member | What it does |
|---|---|
| `new FrameTransport({ url, dialect, createSocket, connectTime, replyTime, readRole, session })` | `url` is the address of the WebSocket. `createSocket(address)` gives another socket, as for a test. `connectTime` and `replyTime` are the milliseconds it waits, 10000 and 130000 by default. `readRole` is in [session.md](session.md). `session` is a session that the application kept itself, to restore at the first connection. Use it only for a service that cannot keep one by `keepSession`: any script of the page can read what the application keeps |
| `open()`, `close()` | Opens the connection and keeps it, or ends it |
| `ask(command, arguments)` | Sends one request, and gives a promise of its answer |
| `state` | The state now, one of those of the event `state` |
| `startWith(firstStep)`, `keepSession(time)` | See above |
| `forgetSession()` | Leaves the session with no word to the service, see [session.md](session.md) |

## Tasks and commands

```js
const tasks = new TaskRunner();
async function showRuns() {
	const runsAnswer = await tasks.read("runs", () => transport.ask("runs-read", { state: "open" }));
	runsAnswer && drawRuns(runsAnswer.arguments);
}

followCommands(plane, { stop: (sessionId) => transport.ask("stop", { device: sessionId }) }, tellRefusal);
```

| Call | Does |
|---|---|
| `read(name, body, { isPressed })` | Gives the answer of `body(isWanted)`, or nothing where it came too late. A failure that came too late is dropped, and so is a request that was not sent. Any other is thrown |
| `start(name)` | Begins a task without a read, and gives the function `isWanted` |
| `cancel(prefix)` | Drops every task whose name begins so. With nothing, all of them |

- **A newer task of a name takes the place of the older.** Two reads that fill one list share a name.
- Call `cancel()` where the person or the role changes. An answer for the one before is then dropped.
- A request that was not sent, `isUnsent`, is dropped too, because a list that opens with no connection says nothing. With `isPressed` it is thrown: a person who pressed is told.
- A body of several requests asks `isWanted()` between them, and stops.
- **An act is no read.** It goes as a command and is never dropped, because the service may have done it.

`CommandBus` holds the logical commands of an application: a press of the plane, a view command and a call of the application reach one action. Construct it with `{ <name>: (argument, pressedNode, commandData) => <nothing or a promise> }` and `tellRefusal(error)`. `follow(plane)` joins the commands of the plane, and `run(name, argument, data, pressedNode)` calls one from the application, a view or a service. A command from the plane takes the `data-arg` of the pressed node. Where the action gives a promise, a press makes its node wait, and `tellRefusal(error)` hears of each failure once. A name that nobody holds is left to another listener.

```js
const commandBus = new CommandBus({ stop: (lampId) => transport.ask("lamp-stop", { lamp: lampId }) }, tellRefusal).follow(plane);
commandBus.run("stop", "hall", { by: "service" });
```

`followCommands(plane, actions, tellRefusal)` joins them in one call and returns the `CommandBus`.

### A command that asks first

```js
followCommands(plane, askedCommands(plane, {
	stop: (lampId, pressedNode, { reason }) => transport.ask("lamp-stop", { lamp: lampId, reason })
}, {
	stop: (lampId) => ({ kind: "danger", text: `Stop ${lampId}?`, fields: [{ name: "reason", kind: "string" }] })
}), tellRefusal);
```

The second list has the questions, by the name of the command. A question gets the argument, and gives the data of a dialog.

- The dialog is `confirm`, or that of `dialogId`. Its button is the command itself, unless the data has `commands`.
- The action runs once the person agrees. It gets the values of the fields with the data of the command.
- **A refusal stands in the box**, and the person may send again. `tellRefusal` hears of it only where the box was closed meanwhile.
- A closed box does nothing. A question that gives nothing asks nothing, and the action runs at once.

### The address of a subject

```js
followCommands(plane, {
	...addressCommands({ plane, openTab, readAddress: (subjectId) => rows.get(subjectId).link ?? transport.ask("lamp-address", { lamp: subjectId }).then(({ arguments: { link } }) => link) }),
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
- `take({ command, arguments })` takes one message, and says whether it was one of a list. The router calls it.
- The event `change` has the message in its `detail`, or nothing after a `load`.

### A view that the service names

```js
new ServiceViews({
	transport, router, plane,
	screens: { order: ({ id }) => showOrder(id) },
	windows: { site: ({ link }) => showSite(link) },
	commands: ["find", "refresh"],
	isBusy: () => plane.view.isTouched,
	offerView: (view, openNow) => showViewLine(view.name, openNow),
	tellRefusal: (viewError) => plane.openDialog("error", { detail: viewError.message })
});
```

The service pushes `notify-open` with these arguments, and the view opens:

| Argument | What it is |
|---|---|
| `kind` | `screen` or `window`, opened by the application, `dialog`, opened by the plane by its ID, or `command`, raised on the plane as if it was pressed |
| `name` | The name it was registered under |
| `data` | What its opener gets. For a dialog that is its text, its fields and its commands |
| `answer` | For a dialog that sends: `{ command, arguments }`. What the person typed goes to that command, with the button pressed as `action`. The `arguments` of the service go along, and no field replaces one of them |

- **A name that nobody registered is told by `tellRefusal`**, and so is a view that fails to open.
- **The service raises only a command that stands in `commands`.** Leave out each one that removes, sends or pays: a person presses those. The `data` reaches the action as its third argument, and a `text` in it goes into the field of that command.
- **While `isBusy()` nothing opens by itself**, so a push takes no typed text away. `offerView` shows that something waits, and `openNow()` opens it once. The offer ends with the session.
- A browser opens a new tab only in the turn of a press. So a window opens inside the page, or by a button.
