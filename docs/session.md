# The person and the session

How a person signs in, what they may do, and what they see when the connection breaks. Back to [README.md](../README.md).

Audience: developers who connect a web application to a service.

## The keys

| Class | What it is | Where it works |
|---|---|---|
| `BrowserKey` | A key of this browser. Its private half cannot be exported | A browser with Ed25519 in WebCrypto |
| `Passkey` | A passkey of the device or of a security key. Each use asks the person | A browser with passkeys, at a host name and not at an IP address |

```js
const browserKey = await BrowserKey.load();
const knownPasskey = await Passkey.load();
makeButton.addEventListener("click", async () => showKeyLine((await Passkey.create("ada@example.org")).publicLine));
```

| Call | What it does |
|---|---|
| `BrowserKey.load(storeName)` | The key of this browser, made at the first call |
| `Passkey.load({ storeName })` | The passkey this browser knows, or `null` |
| `Passkey.create(accountName, { storeName })` | Makes one, under the name its owner sees. Call it from a click. It takes the place of the one known here |
| `publicLine`, `fingerprint()` | The public line of a key, and a promise of its fingerprint |
| `sign(namespace, text)` | A promise of the signature of a text |
| `signInWithKey(transport, key, provider)` | Signs in with a key. `provider` is the name of the way at the service, `key` where it is left out |

`Passkey.load` and `Passkey.create` also take `credentials`, which stands in for `navigator.credentials`, as in a test.

`publicLine` is what the owner of the service registers. Both keys sign in the form of OpenSSH, so a service checks them with `ssh-keygen -Y verify`.

A passkey signs in from the browser it was made in. A reply does not name its public key, so another browser that shares the passkey does not know which line to name.

A new kind of key extends `SshKey`. It writes its parts with `packParts`. It gives its type, its public blob, and `signBytes`, which answers the SSH signature of some bytes.

## The flows, and the sign-in

```js
const providerTrip = new ProviderTrip({ visitValues: new KeptValues("shop.", "visit"), addressBook, serviceUrl: "/api", keepTime: "week" });
const signInFlow = new StepFlow({
	steps: signInSteps({ transport, keepTime: "week", openKey: async (wayName) => wayName === "key" ? BrowserKey.load() : null, leaveFor: (wayName) => providerTrip.leave(wayName) }),
	firstStep: "ways",
	showStep: (stepName, flowData) => drawSignIn(stepName, flowData)
});
transport.addEventListener("account", () => signInFlow.step === null ? signInFlow.open() : signInFlow.show());
transport.addEventListener("session", () => signInFlow.end());
mailButton.addEventListener("click", () => signInFlow.take("mail-code", mailInput.value));
```

A step is a name with its acts. An act takes the argument and what the flow holds. It answers `[nextStep, values]`, or nothing to stay.

| Step of the sign-in | Its acts | What it holds to be shown |
|---|---|---|
| `ways` | `sign-in` with a way, `mail-code` with an address | `email`, after a step back |
| `code` | `code-sign-in` with the code, `mail-code` for a new one, `back` | `email`, and `isRefused` after a wrong code |
| `refused`, `expired` | Those of `ways`, and `back` | `wayName`, and `refusedAddress` after a refusal: how a sign-in at a provider ended |
| `unregistered` | `sign-in` once more, `back` | `keyLine`, the public line of a key that the service does not know, and `wayName` |

- `take(act, argument)` does an act of the step on screen. An answer that comes after another step was shown leads nowhere. A failure is thrown whenever it comes.
- `step` is the name of the step on screen, or `null` where the flow is over or did not begin. `take` does nothing then.
- `show()` puts the step on screen again. The event `account` comes again after each break of the connection, and `show()` then keeps what the flow holds, so a code from the mail still counts.
- `open()` begins with nothing of the time before, and `end()` forgets it all. `open(stepName, values)` begins at another step.
- To replace a step or to add one, name it beside those of the library: `steps: { ...signInSteps(…), ways: { "sign-in": () => ["terms"] }, terms: { agree: () => ["code"] } }`.

### A sign-in at a provider

The page is left for a provider, such as the sign-in of a company, and the browser comes back to it. The service does the exchange with the provider and holds its secrets.

1. `providerTrip.leave(wayName)` opens `<serviceUrl>/sign-in/<way>?keep=<time>`, and the service sends the browser on.
2. The service sends the browser back to the start of the page. A sign-in that went well needs no more: the session is restored as at any start.
3. Any other has its result in the address: `?sign-in=expired`, or `?sign-in=refused#ada%40example.org` with the address that the provider proved.

```js
const tripReturn = providerTrip.takeReturn();
addressBook.takeKept();
transport.addEventListener("account", () => {
	const { resultWord, ...resultValues } = tripReturn ?? {};
	signInFlow.step === null ? signInFlow.open(resultWord, resultValues) : signInFlow.show();
});
```

- `takeReturn()` takes the result off the address, and gives `{ resultWord, wayName, refusedAddress }`, or `null` for any other start. Call it before `takeKept()`.
- **A refused address is shown only where it is one.** Anybody can write a link with a text in that place, so any other text gives an empty `refusedAddress`.
- `leave` asks the service first, and is refused as not sent where there is no answer or one with a status of 500 or more. An installed application would else end on an error page of the browser. `askAlive()` is a request of your own for it. `openPage(address)` leaves in place of `location.assign`.
- With `Application` all of this is joined. A refusal is also told where somebody is signed in all the same: `showStep("refused", …)` then has `isSignedIn`, and no act.

## The session

```js
const transport = new FrameTransport({ url: "/api", readRole: () => keptRole });
const session = new PersonSession({ transport, channelName: "shop.session", keptValues: new KeptValues("shop."), readAccount: ({ user }) => user.account });
roleButton.addEventListener("click", () => session.actAs("role:cashier"));
leaveButton.addEventListener("click", () => session.signOut());
```

- `readRole()` gives the role a session starts in. It goes with a restore and with a sign-in, and the service decides.
- `actAs(role)` asks for one role at a time. A second ask is dropped while the first waits, and `askedRole` names that one for the screen.
- **A sign-out counts at once, with a connection and without.** `signOut()` answers `true` where the service knows of it, and `false` where that has to wait. Tell the person in the second case.
- With no connection the session, the screen and the last lists go at once. Only the service can drop the kept session. So the browser keeps the mark `signed-out`, with nothing of the person in it, and the kept session is dropped at the next connection. Nobody is restored before that. The mark goes when the kept session is dropped, or replaced by that of the next person.
- With a connection the kept session goes first. Where the service refuses that, nobody is signed out, and the caller is told. After that nobody stays signed in here, also where the connection breaks half way.
- `keptValues` may be left out. The mark then stands under the name of the channel.
- The other windows of the browser with the same `channelName` and the same person end too, each with its own session. One with no connection leaves at once by `transport.forgetSession()`, and has no token to restore one with on its return.
- Each end comes as the event `account` of the transport. The application drops there what it holds of the person.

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
| `close()`, for instance while nobody is to be signed in | Nothing opens. The plane has the word `closed`, for which it needs no line |
| The return | The session is restored and the lists come anew, by the event `session` of the transport |

- `isOccupied()` is asked at each loss, so it answers for that moment.
- `openKept()`, where it is given, is called in place of the state `offline`. It says whether it had something to show. See "The last lists".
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
| A session starts, its connection is lost, or the page is hidden or shown again | They are written, with the time of that moment |
| A sign-out, in this window or in another, or a session that the service refuses | They go, and so do old ones on screen |
| Another person signs in | Theirs take the place |
| The end of the session, `expire` in seconds in `session-data`, or a week where the service names none | They are not shown any more, and go at the next start |

- `readPerson(sessionData)` gives what the application needs to show the lists of that person. **It gives no secret, and `null` for a person who did not choose to stay signed in.** Nothing is kept then.
- `openLists({ person, time })` shows them. The lists stand in `serviceLists` by then. Say on screen that they are old, and of what time.
- The token of the session is never among them. The return restores the session and brings the lists anew, by the event `session`.
- With old lists on screen every request is refused as `isUnsent`, as with any lost connection.
- An end of the session comes as the event `account` of the transport, also for old lists on screen.
