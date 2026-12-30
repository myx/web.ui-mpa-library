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

`ScreenTrail` holds the screens that led to the open one by a link. `stepsOn(screen, state)` gives the steps for what the link opens, and `enter(screen, steps)` is called with every screen that opens. `lastStep()` says where Back leads. Any other way lets the kept screens go, by their `release()`. Its `depth` is what `BackSteps` of MLT counts.
