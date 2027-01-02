// Runs in application.html. A test passes when its function returns, and fails when it throws.

const { Application, FeatureSet } = await import(
	`${new URLSearchParams(location.search).get("library") || "../src/mpa261"}/mpa.js`
);

const testReport = document.getElementById("testReport");
let failedCount = 0, appCount = 0;

function assertEqual(actualValue, expectedValue, checkedMatter) {
	const [actualText, expectedText] = [JSON.stringify(actualValue), JSON.stringify(expectedValue)];
	if (actualText !== expectedText) {
		throw new Error(`${checkedMatter}: expected ${expectedText}, got ${actualText}`);
	}
}
/** Lets everything that is under way end. It takes turns and no time, because a page with no window has slow timers. */
const settle = async () => {
	for (let turnCount = 0; turnCount < 20; turnCount += 1) {
		await new Promise((nextTurn) => {
			const turnChannel = new MessageChannel();
			turnChannel.port1.onmessage = nextTurn;
			turnChannel.port2.postMessage("");
		});
	}
};
globalThis.fetch = async () => new Response("");
/** The steps of the sign-in that were put on screen. */
const shownSteps = [];

const adaSession = { session: "t1", user: { account: "ada" }, lamps: [{ id: "l1", place: "Hall" }] };

/** An application on a stand-in plane and service. `tellLog` has what a person would see, in its order. `startAnswer` is what the service says to a start: a session, or nobody. */
const openApp = async ({ startAnswer = null, answers = {}, answerBox = () => undefined, ...appOptions } = {}) => {
	const tellLog = [], askedCommands = [], sockets = [], commandTakers = [], serviceState = { startAnswer }, balloonState = { clearCount: 0 };
	const plane = {
		view: { takeMessage: () => false },
		showConnection() {},
		showLine: (lineId, { level, command }) => tellLog.push(`line ${lineId} ${level} ${command}`),
		openState: (stateName) => tellLog.push(`state ${stateName}`),
		openDialog: async (dialogId, dialogData) => { tellLog.push(`box ${dialogId}`); return answerBox(dialogId, dialogData); },
		onCommand: (commandTaker) => commandTakers.push(commandTaker),
		waitFor() {},
		clearBalloons: () => { balloonState.clearCount += 1; },
		command: (commandName) => tellLog.push(`command ${commandName}`)
	};
	const tell = (command, argumentData, sequence = 0) => sockets.at(-1).onmessage?.({ data: JSON.stringify({ sequence, command, arguments: argumentData }) });
	const tellStart = (sequence) => serviceState.startAnswer ? tell("session-data", serviceState.startAnswer, sequence) : tell("account-expected", { message: "", providers: ["email"] }, sequence);
	const createSocket = () => {
		const newSocket = {
			close() {},
			send(frameText) {
				const { sequence, command, arguments: argumentData } = JSON.parse(frameText);
				askedCommands.push(command);
				queueMicrotask(() => {
					if (command === "restore-session") { tellStart(sequence); return; }
					if (command === "invalidate-session") { serviceState.startAnswer = null; tellStart(sequence); return; }
					const [answerCommand, answerData] = answers[command]?.(argumentData) ?? ["notify-error", { detail: `no ${command}` }];
					tell(answerCommand, answerData, sequence);
				});
			}
		};
		sockets.push(newSocket);
		queueMicrotask(() => newSocket.onopen?.());
		return newSocket;
	};
	const app = new Application({
		storagePrefix: `test${appCount += 1}.`, plane, service: { url: "/api", createSocket }, lists: { lamps: { rowName: "lamp", keyNames: ["id"] } },
		readAccount: ({ user }) => user.account,
		openHome: ({ user }) => tellLog.push(`home ${user.account} ${app.serviceLists.all("lamps").length}`),
		openGuest: () => tellLog.push("guest"),
		...appOptions
	});
	app.start();
	await settle();
	return {
		app, balloonState, tellLog, askedCommands, serviceState, tell,
		press: async (command, argumentText, commandData) => { commandTakers.forEach((commandTaker) => commandTaker({ detail: { command, target: { dataset: { arg: argumentText } }, data: commandData } })); await settle(); },
		breakConnection: () => sockets.at(-1).onclose(),
		returnConnection: async () => { app.transport.open(); await settle(); }
	};
};

const testCases = {
	async "a person who is signed in comes to the first screen, and its rows are there by then"() {
		const { app, tellLog } = await openApp({ startAnswer: adaSession });
		assertEqual(tellLog, ["state connecting", "home ada 1"], "what is shown");
		app.transport.close();
	},

	async "nobody signed in sees the screen of a guest and the first step of the sign-in"() {
		const { app, tellLog, tell } = await openApp({ signIn: { showStep: (stepName) => shownSteps.push(stepName) } });
		assertEqual([tellLog, shownSteps.splice(0), app.signInFlow.step], [["state connecting", "guest"], ["ways"], "ways"], "at the start");
		tell("session-data", adaSession);
		assertEqual([tellLog.at(-1), app.signInFlow.step], ["home ada 1", null], "signed in, and the flow is over");
		app.transport.close();
	},

	async "the application's logical command bus runs a command from a view or a service"() {
		const called = [];
		const { app } = await openApp({ startAnswer: adaSession, commands: { "say-hi": (argument, pressedNode, commandData) => { called.push([argument, pressedNode, commandData]); } } });
		assertEqual(app.commandBus.run("say-hi", "hall", { by: "service" }), undefined, "the command ran");
		assertEqual(called, [["hall", null, { by: "service" }]], "the command from a view or a service");
		app.transport.close();
	},

	async "features of a person carry whether they are held and their own attributes"() {
		const features = new FeatureSet(), changes = [];
		features.addEventListener("change", () => changes.push(features.all().length));
		features.take([
			{ id: "confluence", isOn: true, attributes: { defaultSpace: "ENG", spaces: ["ENG", "OPS"], writable: ["ENG"] } },
			{ id: "docs", isOn: false }
		]);
		assertEqual([features.isOn("confluence"), features.isOn("docs"), features.isOn("missing"), features.attributes("confluence").defaultSpace, features.attributes("missing"), features.all().length, changes], [true, false, false, "ENG", {}, 2, [2]], "the held features and their attributes");
		features.take([]);
		assertEqual([features.isOn("confluence"), features.all().length, changes], [false, 0, [2, 0]], "another person has none");
		const { app } = await openApp({ startAnswer: { ...adaSession, features: [{ id: "confluence", isOn: true, attributes: { defaultSpace: "ENG" } }] } });
		assertEqual([app.features.isOn("confluence"), app.features.attributes("confluence").defaultSpace], [true, "ENG"], "through the application");
		app.transport.close();
	},

	async "a lost connection leaves the open screen, and its return brings the rows anew and opens nothing"() {
		const { app, tellLog, serviceState, breakConnection, returnConnection } = await openApp({ startAnswer: adaSession });
		breakConnection();
		serviceState.startAnswer = { ...adaSession, lamps: [{ id: "l1" }, { id: "l2" }] };
		await returnConnection();
		assertEqual([tellLog, app.serviceLists.all("lamps").length], [["state connecting", "home ada 1"], 2], "the screens, and the rows");
		app.transport.close();
	},

	async "a guest who loses the connection is told, and comes back to the step"() {
		const { app, tellLog, breakConnection, returnConnection } = await openApp({ signIn: { showStep: (stepName) => shownSteps.push(stepName) } });
		breakConnection();
		assertEqual(tellLog.at(-1), "state offline", "the loss");
		await returnConnection();
		assertEqual([tellLog.at(-1), shownSteps.splice(0)], ["guest", ["ways", "ways"]], "the return");
		app.transport.close();
	},

	async "another person gets the first screen anew, and no answer that the one before asked for"() {
		let answerLate;
		const { app, tellLog, tell } = await openApp({ startAnswer: adaSession }), readRows = app.taskRunner.read("rows", () => new Promise((giveAnswer) => { answerLate = giveAnswer; }));
		tell("session-data", { ...adaSession, user: { account: "bob" }, lamps: [] });
		answerLate("the rows of ada");
		assertEqual([tellLog.at(-1), await readRows], ["home bob 0", undefined], "the screen, and the late answer");
		app.transport.close();
	},

	async "another role gets its first screen, and no answer that the one before asked for"() {
		let answerLate;
		const { app, tellLog } = await openApp({ startAnswer: adaSession, answers: { "act-as": () => ["session-data", { ...adaSession, lamps: [] }] } }), readRows = app.taskRunner.read("rows", () => new Promise((giveAnswer) => { answerLate = giveAnswer; }));
		await app.personSession.actAs("guard");
		answerLate("the rows of the role before");
		assertEqual([tellLog.at(-1), await readRows], ["home ada 0", undefined], "the screen, and the late answer");
		app.transport.close();
	},

	async "a sign-out takes the rows and shows the screen of a guest"() {
		const { app, tellLog, askedCommands, press } = await openApp({ startAnswer: adaSession });
		await press("sign-out");
		assertEqual([tellLog.at(-1), app.serviceLists.all("lamps"), askedCommands.at(-1)], ["guest", [], "invalidate-session"], "after it");
		app.transport.close();
	},

	async "a sign-out takes the balloons of that person away, and a start of a session does not"() {
		const { app, balloonState, press } = await openApp({ startAnswer: adaSession });
		assertEqual(balloonState.clearCount, 0, "signed in");
		await press("sign-out");
		assertEqual(balloonState.clearCount, 1, "signed out");
		app.transport.close();
	},

	async "typed text is asked about before a sign-out"() {
		let boxAnswer;
		const { app, tellLog, askedCommands, press } = await openApp({ startAnswer: adaSession, hasUnsent: () => true, answerBox: () => boxAnswer });
		await press("sign-out");
		assertEqual([tellLog.at(-1), askedCommands.includes("invalidate-session")], ["box leave", false], "a closed box");
		boxAnswer = { command: "leave" };
		await press("sign-out");
		assertEqual(tellLog.at(-1), "guest", "a yes");
		app.unsentGuard.release();
		app.transport.close();
	},

	async "the commands of the application run, ask first where they have a question, and take the place of one that is there"() {
		const doneActs = [];
		const { app, tellLog, press } = await openApp({
			startAnswer: adaSession, answerBox: (dialogId, { send }) => send?.({}),
			commands: { add: (lampId) => doneActs.push(`add ${lampId}`), stop: () => doneActs.push("stop"), "sign-out": () => doneActs.push("own sign-out") }, questions: { stop: () => ({ text: "Sure?" }) }
		});
		await press("add", "l9");
		await press("stop");
		await press("sign-out");
		assertEqual([doneActs, tellLog.slice(2)], [["add l9", "stop", "own sign-out"], ["box confirm"]], "the acts, and the boxes");
		app.transport.close();
	},

	async "a refusal opens the box of an error, or goes where the application says"() {
		const refusedCommand = { save: () => Promise.reject(new Error("busy")) }, boxDetails = [], ownRefusals = [];
		const firstApp = await openApp({ startAnswer: adaSession, commands: refusedCommand, answerBox: (dialogId, { detail }) => { boxDetails.push(`${dialogId} ${detail}`); } });
		await firstApp.press("save");
		firstApp.app.transport.close();
		const otherApp = await openApp({ startAnswer: adaSession, commands: refusedCommand, tellRefusal: ({ message }) => ownRefusals.push(message) });
		await otherApp.press("save");
		otherApp.app.transport.close();
		assertEqual([boxDetails, ownRefusals], [["error busy"], ["busy"]], "by itself, and its own");
	},

	async "what the service pushes reaches the lists, and then the application by its name"() {
		const ownMessages = [], { app, tell } = await openApp({ startAnswer: adaSession, messages: { "notify-word": ({ text }) => ownMessages.push(text) } });
		tell("notify-lamp-add", { lamp: { id: "l2" } });
		tell("notify-word", { text: "hello" });
		assertEqual([app.serviceLists.all("lamps").length, ownMessages], [2, ["hello"]], "the row, and the word");
		app.transport.close();
	},

	async "a view that the service names is opened, and an unknown one is told"() {
		const openedViews = [], refusals = [], { app, tell } = await openApp({ startAnswer: adaSession, views: { screens: { lamp: ({ id }) => openedViews.push(id) } }, tellRefusal: ({ detail }) => refusals.push(detail) });
		tell("notify-open", { kind: "screen", name: "lamp", data: { id: "l1" } });
		tell("notify-open", { kind: "screen", name: "cellar" });
		await settle();
		assertEqual([openedViews, refusals], [["l1"], ["no screen 'cellar'"]], "opened, and told");
		app.transport.close();
	},

	async "an address opens its screen once somebody is signed in, with the rows there"() {
		history.replaceState(null, "", `${location.pathname}${location.search}#lamp:l1`);
		const openedLamps = [], { app, tellLog, tell } = await openApp({ addresses: { lamp: (lampId) => openedLamps.push(`${lampId} of ${app.serviceLists.all("lamps").length}`) }, openUnknown: () => tellLog.push("unknown") });
		assertEqual([openedLamps, tellLog.at(-1)], [[], "guest"], "while nobody is signed in");
		tell("session-data", adaSession);
		assertEqual([openedLamps, tellLog.at(-1)], [["l1 of 1"], "guest"], "the screen of the address, and not the first one");
		location.hash = "#cellar:1";
		await settle();
		assertEqual(tellLog.at(-1), "unknown", "an address of nothing");
		app.addressBook.clear();
		tell("session-data", { ...adaSession, user: { account: "bob" } });
		assertEqual(tellLog.at(-1), "home bob 1", "with no address");
		await app.personSession.signOut();
		location.hash = "#lamp:l2";
		await settle();
		assertEqual([openedLamps.length, tellLog.at(-1)], [1, "guest"], "an address that comes after the sign-out waits");
		app.addressBook.clear();
		app.transport.close();
	},

	async "an address comes back after a provider took the page away"() {
		const openedLamps = [], leftWays = [], signInOptions = { storagePrefix: "test-left.", addresses: { lamp: (lampId) => openedLamps.push(lampId) }, signIn: { showStep() {}, leaveFor: (wayName) => leftWays.push(wayName) } };
		history.replaceState(null, "", `${location.pathname}${location.search}#lamp:l1`);
		const { app: leftApp } = await openApp(signInOptions);
		await leftApp.signInFlow.take("sign-in", "provider");
		leftApp.transport.close();
		leftApp.addressBook.clear();
		const { app } = await openApp({ ...signInOptions, startAnswer: adaSession });
		assertEqual([leftWays, openedLamps], [["provider"], ["l1"]], "the way, and the screen of the address");
		app.addressBook.clear();
		app.addressBook.close();
		app.transport.close();
	},

	async "a return from a provider opens the step of its result, and the asked address waits behind it"() {
		const startTail = location.search, returnOptions = { storagePrefix: "test-return.", addresses: { lamp: (lampId) => openedLamps.push(lampId) }, signIn: { showStep: (stepName, flowData) => shownSteps.push([stepName, flowData]) } }, openedLamps = [];
		const comeBack = (startAnswer) => {
			sessionStorage.setItem("test-return.asked", "#lamp:l1");
			sessionStorage.setItem("test-return.way", "google");
			history.replaceState(null, "", `${location.pathname}${startTail}${startTail ? "&" : "?"}sign-in=refused#eve@example.org`);
			return openApp({ ...returnOptions, startAnswer });
		};
		const { app: guestApp, breakConnection, returnConnection } = await comeBack(null);
		assertEqual([shownSteps.splice(0), guestApp.signInFlow.step, location.hash], [[["refused", { wayName: "google", refusedAddress: "eve@example.org" }]], "refused", "#lamp:l1"], "with nobody signed in");
		breakConnection();
		await returnConnection();
		assertEqual(shownSteps.splice(0).map(([stepName]) => stepName), ["refused"], "the same step after a return of the connection");
		guestApp.transport.close();
		const { app: memberApp, tell } = await comeBack(adaSession);
		tell("session-data", adaSession);
		assertEqual([shownSteps.splice(0), memberApp.signInFlow.step, openedLamps], [[["refused", { wayName: "google", refusedAddress: "eve@example.org", isSignedIn: true }]], null, ["l1"]], "told once beside the person who stays signed in");
		memberApp.transport.close();
		[guestApp, memberApp].forEach(({ addressBook }) => addressBook.close());
		memberApp.addressBook.clear();
	},

	async "what a person chose in the view goes with the person, and not at a return of the connection"() {
		const { app, tell, breakConnection, returnConnection } = await openApp({ startAnswer: adaSession, viewFields: { groupId: { startValue: "", isSteered: true }, modeName: { startValue: "home", isShared: true } } });
		app.viewState.set({ groupId: "g1", modeName: "asks" });
		breakConnection();
		await returnConnection();
		assertEqual(app.viewState.get("groupId"), "g1", "after a return");
		tell("notify-view", { groupId: "g2" });
		assertEqual(app.viewState.get("groupId"), "g2", "set by the service");
		tell("session-data", { ...adaSession, user: { account: "bob" } });
		assertEqual([app.viewState.get("groupId"), app.viewState.get("modeName")], ["", "asks"], "another person");
		app.viewState.set({ groupId: "g3" });
		await app.personSession.signOut();
		assertEqual(app.viewState.get("groupId"), "", "after a sign-out");
		app.transport.close();
	},

	async "the last lists stand in for a service that cannot be reached"() {
		const keptPrefix = "test-kept.", keptOptions = { storagePrefix: keptPrefix, lastLists: { readPerson: ({ user }) => ({ account: user.account }), openLists: ({ person }) => keptLog.push(`old lists of ${person.account}`) } }, keptLog = [];
		const firstApp = await openApp({ startAnswer: adaSession, ...keptOptions });
		firstApp.app.transport.close();
		const otherApp = await openApp({ startAnswer: adaSession, ...keptOptions, service: { url: "/api", createSocket: () => { const deadSocket = { close() {}, send() {} }; queueMicrotask(() => deadSocket.onclose?.()); return deadSocket; } } });
		assertEqual([keptLog, otherApp.tellLog, otherApp.app.serviceLists.all("lamps").length], [["old lists of ada"], ["state connecting"], 1], "what is shown");
		otherApp.app.transport.close();
		new Set(Object.keys(localStorage)).forEach((keptName) => keptName.startsWith(keptPrefix) && localStorage.removeItem(keptName));
	},

	async "two applications of one browser share no kept value"() {
		const firstApp = await openApp(), otherApp = await openApp();
		firstApp.app.keptValues.set("side", "left");
		assertEqual([firstApp.app.keptValues.get("side"), otherApp.app.keptValues.get("side")], ["left", undefined], "the value");
		firstApp.app.keptValues.take("side");
		firstApp.app.transport.close();
		otherApp.app.transport.close();
	},

	async "the page brings the commands of a new version and of the install where it has them"() {
		const { app, tellLog, press } = await openApp({ startAnswer: adaSession, install: { browser: { userAgent: "Firefox", maxTouchPoints: 0 }, readSteps: (stepsWord) => stepsWord }, answerBox: () => undefined });
		await press("install");
		assertEqual(tellLog.at(-1), "box install", "the steps");
		await press("new-version");
		assertEqual(tellLog.at(-1), "box install", "no kept files, no command");
		app.transport.close();
	},

	async "the browser asks no more once a new version loads the page, also with a reload of the application"() {
		let isAsking;
		const { app, press } = await openApp({
			startAnswer: adaSession, hasUnsent: () => true, answerBox: () => ({ command: "new-version" }),
			files: { workerUrl: "/w.js", filesName: "test", offerVersion() {}, workerHost: undefined, reloadPage: () => { isAsking = !dispatchEvent(new Event("beforeunload", { cancelable: true })); } }
		});
		await press("new-version");
		assertEqual(isAsking, false, "the question of the browser");
		app.transport.close();
	},

	async "a new version is offered in a line with nobody signed in, unless the application offers it itself"() {
		const fakeRegistration = () => Object.assign(new EventTarget(), { waiting: {}, installing: null, active: {}, update: async () => {} });
		const files = { workerUrl: "/w.js", filesName: "test", workerHost: { register: async () => fakeRegistration() } };
		const guestApp = await openApp({ files });
		assertEqual(guestApp.tellLog.filter((toldText) => toldText.startsWith("line")), ["line new-version info new-version"], "the line");
		const ownOffers = [], ownApp = await openApp({ files: { ...files, offerVersion: () => ownOffers.push("own") } });
		assertEqual([ownOffers, ownApp.tellLog.filter((toldText) => toldText.startsWith("line"))], [["own"], []], "an offer of the application");
		guestApp.app.transport.close();
		ownApp.app.transport.close();
	},

	async "kept files start with the application, and are looked at when the service answers"() {
		const fileCalls = [], fakeRegistration = Object.assign(new EventTarget(), { waiting: null, installing: null, active: {}, update: async () => { fileCalls.push("look"); } });
		const { app } = await openApp({ startAnswer: adaSession, files: { workerUrl: "/w.js", filesName: "test", offerVersion() {}, workerHost: { register: async (workerUrl) => { fileCalls.push(workerUrl); return fakeRegistration; } } } });
		assertEqual(fileCalls, ["/w.js", "look"], "the calls");
		app.transport.close();
	}
};

const strayErrors = [];
addEventListener("unhandledrejection", ({ reason }) => strayErrors.push(reason.message));
addEventListener("error", ({ message }) => strayErrors.push(message));
testCases["nothing of it is left as an error of the page"] = async () => {
	await settle();
	assertEqual(strayErrors, [], "errors");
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 application tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
