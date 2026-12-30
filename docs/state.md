# The state of the application

What the application holds: the records, the choices of a person, and where they are. Back to [README.md](../README.md).

Audience: developers who connect a web application to a service.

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
- **Keep no secret and no record of the service here.** Any script of the page reads it, and it outlives a sign-out. The last lists have a part of their own that drops them in time, `KeptLists`, see [session.md](session.md).

## What is open and chosen

`ViewState` is one record of the view. The menus and the screens are drawn from it, at its event `change`.

```js
const viewState = new ViewState({
	storagePrefix: "shop.view.",
	viewFields: {
		modeName: { startValue: "home", valueReach: "browser", clearedNames: ["pickedId"], isShared: true, isAllowed: (modeName) => modes.includes(modeName) },
		groupId: { startValue: "", valueReach: "window", clearedNames: ["pickedId"], isSteered: true },
		pickedId: { startValue: null }
	}
});
viewState.addEventListener("change", ({ detail: changedNames }) => changedNames.has("modeName") ? drawAll() : drawList());
viewState.set({ groupId: "tools" });
```

| Field option | What it does |
|---|---|
| `startValue` | The value at the start, and after a clear. A field that starts with a text holds texts, and is kept as plain text |
| `valueReach` | Keeps the value for the `browser`, the `window` or the `visit`, as `KeptValues` does. Without it the value lasts as long as the page |
| `clearedNames` | The fields that go back to their start when this one changes, and those that hang on them |
| `isAllowed(value)` | Where it says no, the field reads as its start. The value comes back once it is allowed again, as after a change of role |
| `isShared` | The value stays when the person leaves. Any other goes, also out of the browser |
| `isSteered` | The service may set it |

- `get(name)` reads a field. `set({ … })` sets one or more, and a value given there is not cleared by another.
- The event comes once for all the changes of a turn, with the names of the changed fields as a `Set` in its `detail`. The same value again is no change.
- `startAnew(false)` begins a look at the application as another person: the fields of the person stand at their start, and nothing chosen in the look is kept. `startAnew(true)` ends it, and the own choices stand again as the browser kept them. A field without `valueReach` has nothing kept, so it goes back to its start. A shared field takes no part in it, unless a field of the person names it in `clearedNames`.
- A `ViewState` of your own takes two more options for steered fields: `messageRouter`, which brings it `notify-view`, and `tellRefusal(error)`. Without `messageRouter` the service steers nothing.
- With `Application`, `viewFields` is an option, and `viewState` stands on it with both of these. `leavePerson()` is called there at a sign-out and before another person.
- **The service sets a field by `notify-view`**, with the values by their names: `{ "groupId": "tools" }`. A name that is not steered refuses the whole message, and `tellRefusal` hears of it. Do not steer a field whose change takes typed text off the screen: a screen is opened by [`notify-open`](service.md), which waits for the person.

## Addresses and the way back

```js
const addressBook = new AddressBook({ visitValues, openFirst: showHome, openUnknown: () => plane.openState("unknown") });
addressBook.registerAddress("order", (orderId, isWanted) => showOrder(orderId));
transport.addEventListener("session", () => addressBook.open());
transport.addEventListener("account", () => addressBook.close());
```

- An address is `#<kind>:<text>`. A kind is made of letters, digits, `_` and `-`. `#<kind>=<text>` is read too, for the addresses that an older service has sent. `addressOf(kind, text)` writes a whole one, for a link or a copy button.
- `open()` opens what the address names. After that a changed address opens by itself, until `close()`. The option `signal` of the constructor, an `AbortSignal`, ends the listening for good.
- While nobody is signed in the book is closed. An address that comes then waits, and the sign-in stays on screen.
- An unknown kind, an empty text or a broken one goes to `openUnknown()`.
- An opener that has to ask the service first calls `isWanted()` before it shows the answer. It is false once another address stands or the book was closed.
- `keep()` holds the address while a sign-in leaves the page, and `takeKept()` brings it back at the next start. `clear()` takes it off, so that the same one opens again.

`ScreenTrail` holds the screens that led to the open one by a link. The last ten stay in the page, out of sight, whole and with their frames. An older one is taken out by its `release()`, and Back enters it again: its content and typed text are there, a frame loads anew, and a place in a list comes from the state that the application gave. `stepsOn(screen, state)` gives the steps for what the link opens. It sets `isKept` on the screen that is left, and MLT keeps such a screen in the page as a window. Then `enter(screen, steps)` is called with every screen that opens. `lastStep()` says where Back leads. Any other way lets the kept screens go, by their `release()`. Its `depth` is what `BackSteps` of MLT counts.

`screens` gives every screen that the trail holds, the first one first. A search in the page alone misses the ones that were taken out, and with them a form that is half filled in. So an application that looks for typed text looks there too:

```js
const hasUnsent = () => [document, ...screenTrail.screens].some((shownPart) => hasTypedText(shownPart));
```

`hasTypedText` is a function of the application. `UnsentGuard` and `Application` take `hasUnsent`, see [browser.md](browser.md#text-that-is-not-sent).
