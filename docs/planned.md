# Planned

**Nothing on this page is there yet.** It says what is to come. Back to [README.md](../README.md).

Audience: developers who connect a web application to a service, or who change MPA.

- `new Application({ … })`: one call that makes the parts and joins them. Today the application joins them itself, as `example/lamps.js` does.
- The view state: one record of what is open and chosen, steered by the service and by the person, with an event at each change.
- Ready flows for a confirmation, for leaving with text that is not sent, for an install and for a new version. Today `signInSteps` alone comes ready.
- The return from a sign-in provider as steps of the sign-in flow. The exchange with the provider and its secrets stay in the service.
