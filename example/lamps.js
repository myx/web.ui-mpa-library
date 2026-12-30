// A whole application on MLT and MPA: a sign-in, one list, one form, and the rows that the service pushes. Start a new application from it.

import { Plane, ScreenNamed, TemplateSet, addButtons, itemNode, syncList } from "../../ui-mlt-library/src/mlt261/index.js";
import { addForms, basicDialogs } from "../../ui-mlt-library/src/mlt261-forms/index.js";
import { ConnectionGuide, FrameTransport, KeptValues, MessageRouter, PersonSession, ServiceLists, StepFlow, followCommands, signInSteps } from "../src/mpa261/mpa.js";

export function startLamps({ url, createSocket }) {
	const templates = new TemplateSet();
	templates.adopt(document);
	const plane = new Plane(document.querySelector("plane"), { templates });
	addButtons({ key: ["sign-out"] });
	addForms({ lamp: { icon: "add", fields: [{ name: "place", kind: "text", required: true, max: 40 }], commands: ["add"] } });
	plane.addDialogs(basicDialogs());

	const transport = new FrameTransport({ url, createSocket });
	const session = new PersonSession({ transport, channelName: "lamps.session", keptValues: new KeptValues("lamps."), readAccount: ({ user }) => user.account });
	const serviceLists = new ServiceLists({ lamps: { rowName: "lamp", keyNames: ["id"] } });
	new MessageRouter({ transport, serviceLists, openScreen: () => plane.view });
	new ConnectionGuide({ transport, plane, isOccupied: () => plane.screen.name === "lamps", onConnect() {} });

	const signInFlow = new StepFlow({
		steps: signInSteps({ transport, keepTime: "visit", openKey: async () => null, leaveFor: async () => {} }),
		firstStep: "ways",
		showStep: (stepName, { isRefused }) => stepName === "code"
			? plane.openDialog("sign-in-code", { kind: isRefused ? "error" : undefined, send: ({ code }) => signInFlow.take("code-sign-in", code) })
			: plane.openDialog("sign-in-address", { send: ({ address }) => signInFlow.take("mail-code", address) })
	});
	transport.addEventListener("account", () => {
		serviceLists.load({});
		plane.enter(new ScreenNamed(templates, "guest", { icon: "key", buttons: ["sign-in"] }));
		// it comes again after each break of the connection
		signInFlow.step === null ? signInFlow.open() : signInFlow.show();
	});
	transport.addEventListener("session", ({ detail: sessionData }) => {
		signInFlow.end();
		plane.screen.name === "lamps" || plane.enter(new ScreenNamed(templates, "lamps", { buttons: ["add", "sign-out"] }));
		serviceLists.load(sessionData);
	});
	serviceLists.addEventListener("change", () => {
		plane.screen.name === "lamps" && syncList(plane.screen.screen.querySelector("index-list"), serviceLists.all("lamps"), { build: ({ place, state }) => itemNode({ icon: "info", name: place, state }) });
	});

	followCommands(plane, {
		"sign-in": () => signInFlow.show(),
		"sign-out": () => session.signOut(),
		add: () => plane.openDialog("ask-value", { formId: "lamp", send: (lampValues) => transport.ask("lamp-add", lampValues) }),
		retry: () => transport.open()
	}, (refusedError) => plane.openDialog("error", { detail: refusedError.message }));
	transport.open();
}
