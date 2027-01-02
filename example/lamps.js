// A whole application on MLT and MPA: a sign-in, one list, one form, and the rows that the service pushes. Start a new application from it.

import { Plane, ScreenNamed, TemplateSet, addButtons, itemNode, syncList } from "../../ui-mlt-library/src/mlt261/index.js";
import { addForms, basicDialogs } from "../../ui-mlt-library/src/mlt261-forms/index.js";
import { Application } from "../src/mpa261/mpa.js";

export function startLamps({ url, createSocket }) {
	const templates = new TemplateSet();
	templates.adopt(document);
	const plane = new Plane(document.querySelector("plane"), { templates });
	addButtons({ key: ["sign-out"] });
	addForms({ lamp: { icon: "add", fields: [{ name: "place", kind: "string", required: true, max: 40 }], commands: ["add"] } });
	plane.addDialogs(basicDialogs());

	const drawLamps = () => {
		plane.screen.name === "lamps" && syncList(plane.screen.screen.querySelector("index-list"), lampsApp.serviceLists.all("lamps"), { build: ({ place, state }) => itemNode({ icon: "info", name: place, state }) });
	};
	const lampsApp = new Application({
		storagePrefix: "lamps.", plane, service: { url, createSocket }, lists: { lamps: { rowName: "lamp", keyNames: ["id"] } },
		readAccount: ({ user }) => user.account,
		openHome() {
			plane.enter(new ScreenNamed(templates, "lamps", { buttons: ["add", "sign-out"] }));
			drawLamps();
		},
		openGuest: () => plane.enter(new ScreenNamed(templates, "guest", { icon: "key", buttons: ["sign-in"] })),
		signIn: {
			showStep: (stepName, { isRefused }) => stepName === "code"
				? plane.openDialog("sign-in-code", { kind: isRefused ? "error" : undefined, send: ({ code }) => lampsApp.signInFlow.take("code-sign-in", code) })
				: plane.openDialog("sign-in-address", { send: ({ address }) => lampsApp.signInFlow.take("mail-code", address) })
		},
		commands: { add: () => plane.openDialog("ask-value", { formId: "lamp", send: (lampValues) => lampsApp.transport.ask("lamp-add", lampValues) }) }
	});
	lampsApp.serviceLists.addEventListener("change", drawLamps);
	lampsApp.start();
}
