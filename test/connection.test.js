// Runs in connection.html. A test passes when its function returns, and fails when it throws.

const { ConnectionGuide, FrameTransport, ServiceLists } = await import(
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

/** A guide on a transport with stand-in sockets and a plane that only tells what was asked of it. Nothing is open until `stage.isOccupied` is set. */
const createGuide = () => {
	const sockets = [], shownWords = [], openedStates = [], stage = { sockets, shownWords, openedStates, isOccupied: false, connectCount: 0, serviceLists: new ServiceLists({ groups: {} }) };
	stage.transport = new FrameTransport({ url: "/api", createSocket: () => { sockets.push({ sent: [], send(messageText) { this.sent.push(JSON.parse(messageText)); }, close() {} }); return sockets.at(-1); } });
	stage.transport.addEventListener("session", ({ detail: sessionData }) => stage.serviceLists.load(sessionData));
	new ConnectionGuide({ transport: stage.transport, plane: { showConnection: (stateWord) => shownWords.push(stateWord), openState: (stateName) => openedStates.push(stateName) }, isOccupied: () => stage.isOccupied, onConnect: () => { stage.connectCount += 1; } });
	/** Connects, and the service answers with `answerCommand`. */
	stage.connect = (answerCommand, answerData) => { stage.transport.open(); sockets.at(-1).onopen(); sockets.at(-1).onmessage({ data: JSON.stringify({ sequence: sockets.at(-1).sent.at(-1).sequence, command: answerCommand, arguments: answerData }) }); };
	stage.lose = () => sockets.at(-1).onclose();
	return stage;
};

const testCases = {
	"the start shows that it connects, and the plane hears each state by its word"() {
		const stage = createGuide();
		stage.connect("session-data", { session: "TOKEN" });
		stage.isOccupied = true;
		stage.lose();
		stage.connect("account-expected", {});
		stage.transport.close();
		assertEqual([stage.openedStates, stage.shownWords], [["connecting"], ["connecting", "member", "offline", "connecting", "guest", "closed"]], "the screen, and the words");
	},

	"a connection closed on purpose is no loss: it has a word of its own and opens no screen, also between two tries"() {
		const stage = createGuide();
		stage.connect("account-expected", {});
		stage.transport.close();
		assertEqual([stage.openedStates.splice(0), stage.shownWords.splice(0), stage.transport.state], [["connecting"], ["connecting", "guest", "closed"], "closed"], "closed");
		stage.connect("account-expected", {});
		assertEqual([stage.openedStates, stage.connectCount], [[], 2], "opened again");
		stage.isOccupied = true;
		stage.lose();
		stage.transport.close();
		assertEqual(stage.shownWords, ["connecting", "guest", "offline", "closed"], "closed while it waited for the next try");
	},

	"a loss leaves what the person reads or types, and opens no screen"() {
		const stage = createGuide();
		stage.isOccupied = true;
		stage.connect("session-data", { session: "TOKEN" });
		stage.lose();
		stage.connect("session-data", { session: "TOKEN" });
		stage.transport.close();
		assertEqual(stage.openedStates, [], "opened");
	},

	"with nothing open a loss has its own screen, once for all the tries, and again at the next loss"() {
		const stage = createGuide();
		stage.connect("account-expected", {});
		for (let tryCount = 0; tryCount < 3; tryCount += 1) { stage.lose(); stage.transport.open(); }
		assertEqual(stage.openedStates.splice(0), ["connecting", "offline"], "through three tries");
		stage.connect("account-expected", {});
		stage.lose();
		stage.transport.close();
		assertEqual(stage.openedStates, ["offline"], "the next loss");
	},

	"a service that is not there at the start leads to the same screen"() {
		const stage = createGuide();
		stage.transport.open();
		stage.lose();
		stage.transport.close();
		assertEqual(stage.openedStates, ["connecting", "offline"], "opened");
	},

	"each connection that stands is told once, also of a person who is not signed in, and one that fails is not"() {
		const stage = createGuide();
		stage.connect("account-expected", {});
		assertEqual(stage.connectCount, 1, "the first");
		stage.lose();
		stage.transport.open();
		stage.lose();
		assertEqual(stage.connectCount, 1, "after one that failed");
		stage.connect("session-data", { session: "TOKEN" });
		stage.sockets.at(-1).onmessage({ data: JSON.stringify({ sequence: 0, command: "account-expected", arguments: {} }) });
		stage.transport.close();
		assertEqual(stage.connectCount, 2, "the return, and not the sign-out after it");
	},

	async "the return restores the session and brings the lists anew, and what was lost on its way is refused as unknown"() {
		const stage = createGuide();
		stage.connect("session-data", { session: "TOKEN", groups: [{ id: "old" }] });
		const lostError = stage.transport.ask("stop").catch((taskError) => taskError);
		stage.lose();
		const unsentError = await stage.transport.ask("stop").catch((taskError) => taskError);
		assertEqual([Boolean((await lostError).isUnsent), unsentError.isUnsent, stage.serviceLists.all("groups")], [false, true, [{ id: "old" }]], "lost on its way, not sent, and the lists meanwhile");
		stage.connect("session-data", { session: "TOKEN", groups: [{ id: "new" }] });
		const askedAgain = stage.sockets.at(-1).sent;
		stage.transport.close();
		assertEqual([askedAgain.map(({ command, arguments: argumentData }) => [command, argumentData.session]), stage.serviceLists.all("groups")], [[["restore-session", "TOKEN"]], [{ id: "new" }]], "asked with the session, nothing sent again, and the lists");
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 connection tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
