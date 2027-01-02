# Features of the person

What the service says of the features that belong to the current person and role. Back to [README.md](../README.md).

Audience: developers who show a feature only where the current person holds it, or use its own attributes for that person.

```js
const features = new FeatureSet();
features.take(sessionData.features ?? []);
features.addEventListener("change", () => drawFeatures(features.all()));
features.isOn("confluence");
features.attributes("confluence").defaultSpace;
```

Each row of `take(featureRows)` is `{ id, isOn, attributes }`. A feature that is not named, or whose `isOn` is not `true`, is off. `attributes` is the record of what that feature means for the person: for a Confluence feature, for one, the default space, the spaces the person sees and the spaces the person may write. How an attribute narrows what the application shows is the application's own use of it.

| Call | Does |
|---|---|
| `take(featureRows)` | Replaces every feature after a new session or another role, and raises `change` |
| `all()` | Gives every row of the person, each with `id`, `isOn` and its own fields |
| `get(id)` | Gives the row of that feature, or nothing |
| `isOn(id)` | Says whether the person holds the feature |
| `attributes(id)` | Gives the attributes of the feature, or an empty record |

`Application` keeps the set as `features`. It takes `sessionData.features` at each session, and empties the set at a sign-out or a change of account.
