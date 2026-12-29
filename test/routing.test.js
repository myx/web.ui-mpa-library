// Runs in routing.html. A test passes when its function returns, and fails when it throws.

const { FrameTransport, MessageRouter, ServiceLists } = await import(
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

/** Lists as a service of this kind has them. */
const createLists = () => {
	const serviceLists = new ServiceLists({ groups: {}, members: { rowName: "member", keyNames: ["group", "account"] }, status: { rowMessage: "notify-status", keyNames: ["device"] } }), toldChanges = [];
	serviceLists.addEventListener("change", ({ detail: takenMessage }) => toldChanges.push(takenMessage?.command ?? "whole"));
	return { serviceLists, toldChanges };
};
const namesOf = (serviceLists) => serviceLists.all("members").map(({ group, account, name }) => `${group}/${account}/${name}`);

/** A router on a transport that is signed in, with a stand-in socket. `heard` tells who got which message. */
const createRouter = (screenCommands = []) => {
	const heard = [], { serviceLists } = createLists();
	let liveSocket = null;
	const transport = new FrameTransport({ url: "/api", createSocket: () => (liveSocket = { sent: [], send(messageText) { this.sent.push(JSON.parse(messageText)); }, close() {} }) });
	const push = (command, argumentData = {}, sequence = 0) => liveSocket.onmessage({ data: JSON.stringify({ sequence, command, arguments: argumentData }) });
	const stage = { heard, serviceLists, transport, push, openScreen: { takeMessage: ({ command }) => screenCommands.includes(command) && Boolean(heard.push(`screen ${command}`)) } };
	serviceLists.addEventListener("change", ({ detail: takenMessage }) => heard.push(`lists ${takenMessage.command}`));
	stage.router = new MessageRouter({ transport, serviceLists, openScreen: () => stage.openScreen });
	for (const commandName of ["notify-text", "notify-groups", "command-done"]) { stage.router.onMessage(commandName, (messageData) => heard.push(`application ${commandName} ${JSON.stringify(messageData)}`)); }
	transport.open();
	liveSocket.onopen();
	push("session-data", { session: "TOKEN" }, 1);
	stage.lastSequence = () => liveSocket.sent.at(-1).sequence;
	return stage;
};

const testCases = {
	async "the task that waits takes its answer, and nobody else hears of it"() {
		const { heard, transport, push, lastSequence } = createRouter(["command-done"]), startedTask = transport.ask("stop");
		push("command-done", { id: "s1" }, lastSequence());
		assertEqual([(await startedTask).arguments, heard], [{ id: "s1" }, []], "the answer, and who else heard");
	},

	async "a late answer reaches nobody"() {
		const { heard, transport, push, lastSequence } = createRouter(["command-done"]), startedTask = transport.ask("stop");
		push("command-done", {}, lastSequence());
		await startedTask;
		push("command-done", { id: "late" }, lastSequence());
		push("command-done", { id: "unknown" }, 99);
		assertEqual(heard, [], "who heard");
	},

	"a pushed message goes to the open screen, then to the lists, then to the application, and the first that takes it is the last"() {
		const stage = createRouter(["notify-text", "notify-groups"]);
		stage.push("notify-text", { text: "one" });
		stage.push("notify-groups", { groups: [{ id: "team" }] });
		assertEqual([stage.heard.splice(0), stage.serviceLists.all("groups")], [["screen notify-text", "screen notify-groups"], []], "the screen");
		stage.openScreen = { takeMessage: () => false };
		stage.push("notify-groups", { groups: [{ id: "team" }] });
		assertEqual([stage.heard.splice(0), stage.serviceLists.all("groups")], [["lists notify-groups"], [{ id: "team" }]], "the lists");
		stage.openScreen = null;
		stage.push("notify-text", { text: "two" });
		assertEqual(stage.heard, ['application notify-text {"text":"two"}'], "the application, with no screen open");
	},

	"a message that nobody takes is dropped, and the next one still comes"() {
		const { heard, push } = createRouter();
		push("notify-of-a-newer-service", { text: "?" });
		push("notify-text", {});
		assertEqual(heard, ["application notify-text {}"], "who heard");
	},

	"a list comes whole, and one with no rows in the answer is empty"() {
		const { serviceLists, toldChanges } = createLists();
		serviceLists.load({ groups: [{ id: "team" }], members: [{ group: "team", account: "ada", name: "Ada" }], session: "TOKEN" });
		assertEqual([serviceLists.all("groups"), namesOf(serviceLists), serviceLists.all("status")], [[{ id: "team" }], ["team/ada/Ada"], []], "loaded");
		serviceLists.take({ command: "notify-groups", arguments: { groups: [{ id: "home" }] } });
		assertEqual([serviceLists.all("groups"), namesOf(serviceLists)], [[{ id: "home" }], ["team/ada/Ada"]], "one list anew, and the other as it was");
		serviceLists.load({});
		assertEqual([serviceLists.all("groups"), serviceLists.all("members"), toldChanges], [[], [], ["whole", "notify-groups", "whole"]], "emptied, and each change told");
	},

	"a pushed row keeps its place, a new one goes to the end, and one that goes takes no other along"() {
		const { serviceLists } = createLists(), pushRow = (command, group, account, name) => serviceLists.take({ command, arguments: { member: { group, account, name } } });
		serviceLists.load({ members: [{ group: "team", account: "ada", name: "Ada" }, { group: "home", account: "ada", name: "Ada" }, { group: "team", account: "bert", name: "Bert" }] });
		pushRow("notify-member-add", "home", "ada", "Ada B.");
		pushRow("notify-member-add", "team", "cleo", "Cleo");
		assertEqual(namesOf(serviceLists), ["team/ada/Ada", "home/ada/Ada B.", "team/bert/Bert", "team/cleo/Cleo"], "changed and added");
		pushRow("notify-member-del", "team", "ada");
		pushRow("notify-member-del", "team", "nobody");
		assertEqual(namesOf(serviceLists), ["home/ada/Ada B.", "team/bert/Bert", "team/cleo/Cleo"], "gone");
		for (const stateWord of ["running", "paused"]) { serviceLists.take({ command: "notify-status", arguments: { device: "s1", state: stateWord } }); }
		assertEqual(serviceLists.all("status"), [{ device: "s1", state: "paused" }], "a message that is itself a row");
		assertEqual([serviceLists.take({ command: "notify-text", arguments: {} }), serviceLists.take({ command: "notify-groups", arguments: { groups: [] } })], [false, true], "what is taken");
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 routing tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
