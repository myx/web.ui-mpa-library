// Runs in views.html. A test passes when its function returns, and fails when it throws.

const { FrameTransport, MessageRouter, ServiceLists, ServiceViews } = await import(
	`${new URLSearchParams(location.search).get("library") || "../src/mpa261"}/mpa.js`
);

const testReport = document.getElementById("testReport");
let failedCount = 0;

function assertEqual(actualValue, expectedValue, checkedMatter) {
	const [actualText, expectedText] = [JSON.stringify(actualValue), JSON.stringify(expectedValue)];
	if (actualText !== expectedText) {
		throw new Error(`${checkedMatter}: expected ${expectedText}, got ${actualText}`);
	}
}

const nextTurn = () => new Promise((shortWait) => setTimeout(shortWait, 5));

/** Views on a transport that is signed in, with a stand-in socket and a plane that knows the dialog `ask-value`. `told` has what was opened, offered and refused. */
const createViews = () => {
	const told = [], stage = { told, isBusy: false, openNow: [], dialogData: null };
	let liveSocket = null;
	stage.transport = new FrameTransport({ url: "/api", createSocket: () => (liveSocket = { sent: [], send(messageText) { this.sent.push(JSON.parse(messageText)); }, close() {} }) });
	stage.push = (command, argumentData = {}, sequence = 0) => liveSocket.onmessage({ data: JSON.stringify({ sequence, command, arguments: argumentData }) });
	stage.lastSent = () => liveSocket.sent.at(-1);
	new ServiceViews({
		transport: stage.transport,
		router: new MessageRouter({ transport: stage.transport, serviceLists: new ServiceLists({}), openScreen: () => null }),
		plane: {
			async openDialog(dialogId, dialogData) {
				if (dialogId !== "ask-value") { throw new Error(`no dialog '${dialogId}'`); }
				stage.dialogData = dialogData;
				told.push(`dialog ${dialogData.text}`);
			},
			command: (commandName, pressedNode, commandData) => { told.push(`command ${commandName} ${pressedNode} ${JSON.stringify(commandData)}`); return true; }
		},
		commands: ["find", "refresh"],
		screens: { order: ({ id }) => told.push(`screen order ${id}`), broken: () => { throw new Error("not drawn"); } },
		windows: { site: async ({ link }) => { told.push(`window ${link}`); } },
		isBusy: () => stage.isBusy,
		offerView: ({ kind, name }, openNow) => { told.push(`offer ${kind} ${name}`); stage.openNow.push(openNow); },
		tellRefusal: (viewError) => told.push(`refused ${viewError.message}`)
	});
	stage.transport.open();
	liveSocket.onopen();
	stage.push("session-data", { session: "TOKEN" }, 1);
	return stage;
};

const testCases = {
	async "a screen, a window and a dialog open by the name that the service gives"() {
		const { told, push } = createViews();
		push("notify-open", { kind: "screen", name: "order", data: { id: "7" } });
		push("notify-open", { kind: "window", name: "site", data: { link: "https://shop.example" } });
		push("notify-open", { kind: "dialog", name: "ask-value", data: { text: "Which name?" } });
		await nextTurn();
		assertEqual(told, ["screen order 7", "window https://shop.example", "dialog Which name?"], "what opened");
	},

	async "a command of the list is raised with its data, and any other is told and never raised"() {
		const { told, push } = createViews();
		push("notify-open", { kind: "command", name: "find", data: { text: "lamp" } });
		push("notify-open", { kind: "command", name: "refresh" });
		push("notify-open", { kind: "command", name: "remove", data: { id: "7" } });
		await nextTurn();
		assertEqual(told, ["command find null {\"text\":\"lamp\"}", "command refresh null {}", "refused notify-open: no command 'remove'"], "raised");
	},

	async "a command waits as a view does while the person is busy"() {
		const stage = createViews();
		stage.isBusy = true;
		stage.push("notify-open", { kind: "command", name: "find", data: { text: "lamp" } });
		await nextTurn();
		assertEqual(stage.told, ["offer command find"], "offered");
		await stage.openNow[0]();
		assertEqual(stage.told.slice(1), ["command find null {\"text\":\"lamp\"}"], "raised by the press");
	},

	async "a name that nobody registered is told, whatever its kind"() {
		const { told, push } = createViews();
		for (const [viewKind, viewName] of [["screen", "none"], ["screen", "constructor"], ["window", "order"], ["dialog", "none"], ["panel", "order"]]) {
			push("notify-open", { kind: viewKind, name: viewName });
			await nextTurn();
		}
		assertEqual(told, ["refused notify-open: no screen 'none'", "refused notify-open: no screen 'constructor'", "refused notify-open: no window 'order'", "refused no dialog 'none'", "refused notify-open: no panel 'order'"], "what is told");
	},

	async "a view that fails to open is told, and the next one still opens"() {
		const { told, push } = createViews();
		push("notify-open", { kind: "screen", name: "broken" });
		push("notify-open", { kind: "screen", name: "order", data: { id: "8" } });
		await nextTurn();
		assertEqual(told.sort(), ["refused not drawn", "screen order 8"], "what is told and opened");
	},

	async "what is typed in a dialog goes to the command that the service named, with what the service gave along"() {
		const stage = createViews();
		stage.push("notify-open", { kind: "dialog", name: "ask-value", data: { text: "?" } });
		assertEqual(stage.dialogData.send, undefined, "a dialog that wants no answer");
		stage.push("notify-open", { kind: "dialog", name: "ask-value", data: { text: "?" }, answer: { command: "rename", arguments: { device: "d1" } } });
		const sentAnswer = stage.dialogData.send({ name: "Hall", device: "typed" }, "save");
		const { command: sentCommand, arguments: sentArguments, sequence: sentSequence } = stage.lastSent();
		assertEqual([sentCommand, sentArguments.name, sentArguments.action, sentArguments.device], ["rename", "Hall", "save", "d1"], "what is sent");
		stage.push("command-done", { id: "d1" }, sentSequence);
		assertEqual((await sentAnswer).arguments, { id: "d1" }, "what the dialog hears");
	},

	async "with something typed the view is offered, and opens once when the person says so"() {
		const stage = createViews();
		stage.isBusy = true;
		stage.push("notify-open", { kind: "screen", name: "order", data: { id: "9" } });
		await nextTurn();
		assertEqual(stage.told, ["offer screen order"], "offered");
		await stage.openNow[0]();
		await stage.openNow[0]();
		assertEqual(stage.told, ["offer screen order", "screen order 9"], "opened once");
	},

	async "an offer ends with the session it came in"() {
		const stage = createViews();
		stage.isBusy = true;
		stage.push("notify-open", { kind: "screen", name: "order", data: { id: "9" } });
		stage.push("account-expected", { message: "sign in" });
		await stage.openNow[0]();
		assertEqual(stage.told, ["offer screen order"], "after the end");
	}
};

for (const [caseName, caseBody] of Object.entries(testCases)) {
	const reportItem = document.createElement("li");
	try {
		await caseBody();
		reportItem.textContent = `PASS ${caseName}`;
	} catch (caughtError) {
		failedCount += 1;
		reportItem.textContent = `FAIL ${caseName}: ${caughtError.message}`;
	}
	testReport.append(reportItem);
}
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 views tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
