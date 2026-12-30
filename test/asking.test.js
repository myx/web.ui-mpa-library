// Runs in asking.html. A test passes when its function returns, and fails when it throws.

const { UnsentGuard, askedCommands, pageCommands, followCommands } = await import(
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

/** A plane whose boxes are answered by `answerBox(dialogId, dialogData)`, as a person would. It keeps what was opened. */
const makePlane = (answerBox = () => undefined) => ({
	openedBoxes: [],
	openDialog(dialogId, dialogData) {
		this.openedBoxes.push([dialogId, dialogData]);
		return Promise.resolve(answerBox(dialogId, dialogData));
	}
});
/** Presses the first command of a box, which sends where the box has something to send. */
const pressFirst = async (dialogId, { commands: [commandName] = [dialogId], send, values = {} }) => ({ command: commandName, values, result: await send?.(values, commandName) });

/** Whether the browser would ask before it leaves the page. */
const asksToLeave = () => !dispatchEvent(new Event("beforeunload", { cancelable: true }));

const testCases = {
	async "with nothing unsent an act is done at once, and the browser leaves the page"() {
		const plane = makePlane(), unsentGuard = new UnsentGuard({ plane, hasUnsent: () => false });
		assertEqual([await unsentGuard.leave(() => "left"), plane.openedBoxes.length, asksToLeave()], ["left", 0, false], "the act, the boxes, the browser");
		unsentGuard.release();
	},

	async "with something unsent the act waits for the person, and the browser asks too"() {
		let personAnswer, leftCount = 0;
		const plane = makePlane(() => personAnswer), unsentGuard = new UnsentGuard({ plane, hasUnsent: () => true });
		await unsentGuard.leave(() => { leftCount += 1; }, { text: "The letter is not sent." });
		assertEqual([leftCount, plane.openedBoxes, asksToLeave()], [0, [["leave", { text: "The letter is not sent." }]], true], "a closed box keeps the text");
		personAnswer = { command: "leave", values: {} };
		await unsentGuard.leave(() => { leftCount += 1; }, { dialogId: "own-leave" });
		assertEqual([leftCount, plane.openedBoxes[1]], [1, ["own-leave", {}]], "a yes, in a box of the application");
		unsentGuard.release();
		assertEqual(asksToLeave(), false, "a released guard lets the browser go");
	},

	async "what is unsent is read at the moment of the press"() {
		let isWriting = false;
		const plane = makePlane(), unsentGuard = new UnsentGuard({ plane, hasUnsent: () => isWriting });
		await unsentGuard.leave(() => {});
		isWriting = true;
		await unsentGuard.leave(() => {});
		assertEqual([plane.openedBoxes.length, asksToLeave()], [1, true], "one box");
		unsentGuard.release();
	},

	async "a command with a question asks first, and its work is sent from the box"() {
		const doneActs = [], plane = makePlane(pressFirst), pressedNode = document.createElement("button");
		const lampCommands = askedCommands(plane, {
			stop: async (...actArguments) => { doneActs.push(actArguments); return "stopped"; },
			show: () => "shown"
		}, { stop: (lampId) => ({ kind: "danger", text: `Stop ${lampId}?`, values: { reason: "late" } }) });
		assertEqual([lampCommands.show(), plane.openedBoxes.length], ["shown", 0], "one with no question");
		assertEqual(await lampCommands.stop("hall", pressedNode, { by: "menu" }), "stopped", "its answer");
		const [[dialogId, { send: _sentWork, ...dialogData }]] = plane.openedBoxes;
		assertEqual([dialogId, dialogData], ["confirm", { commands: ["stop"], kind: "danger", text: "Stop hall?", values: { reason: "late" } }], "the box");
		assertEqual([doneActs.length, doneActs[0][0], doneActs[0][1] === pressedNode, doneActs[0][2]], [1, "hall", true, { by: "menu", reason: "late" }], "what the act was given");
	},

	async "a closed box does nothing, and a question may be left out for one subject"() {
		let doneCount = 0;
		const plane = makePlane(), lampCommands = askedCommands(plane, { stop: () => { doneCount += 1; } }, { stop: (lampId) => lampId === "hall" ? { text: "Sure?" } : undefined });
		assertEqual([await lampCommands.stop("hall"), doneCount], [undefined, 0], "closed");
		await lampCommands.stop("cellar");
		assertEqual([doneCount, plane.openedBoxes.length], [1, 1], "with no question");
	},

	async "the application names another box and other commands"() {
		const plane = makePlane(pressFirst);
		await askedCommands(plane, { drop: () => {} }, { drop: () => ({ dialogId: "confirm-word", word: "hall", commands: ["remove"] }) }).drop("hall");
		const [[dialogId, { commands, word }]] = plane.openedBoxes;
		assertEqual([dialogId, commands, word], ["confirm-word", ["remove"], "hall"], "the box");
	},

	async "a refusal goes to the box, and is told once"() {
		const boxRefusals = [], toldRefusals = [], commandTakers = [];
		const plane = Object.assign(makePlane((dialogId, { send }) => send({}).catch((sendError) => { boxRefusals.push(sendError.message); })), { onCommand: (commandTaker) => commandTakers.push(commandTaker), waitFor() {} });
		followCommands(plane, askedCommands(plane, { stop: async () => { throw new Error("busy"); } }, { stop: () => ({}) }), (refusalError) => toldRefusals.push(refusalError.message));
		commandTakers[0]({ detail: { command: "stop", target: null } });
		await new Promise((shortWait) => setTimeout(shortWait, 20));
		assertEqual([boxRefusals, toldRefusals], [["busy"], []], "in the box, and nowhere else");
	},

	async "a new version starts at once, and after a yes where text is unsent"() {
		let isWriting = false, personAnswer, startCount = 0;
		const plane = makePlane(() => personAnswer), unsentGuard = new UnsentGuard({ plane, hasUnsent: () => isWriting });
		const { "new-version": loadVersion } = pageCommands({ plane, unsentGuard, keptFiles: { startVersion() { startCount += 1; } } });
		await loadVersion();
		assertEqual([startCount, plane.openedBoxes.length], [1, 0], "nothing typed");
		isWriting = true;
		await loadVersion();
		assertEqual([startCount, plane.openedBoxes.map(([dialogId]) => dialogId), asksToLeave()], [1, ["new-version"], true], "a closed box keeps the version that runs");
		personAnswer = { command: "new-version", values: {} };
		await loadVersion();
		assertEqual(startCount, 2, "a yes");
		unsentGuard.release();
	},

	async "an install shows its steps only where the browser does not ask itself"() {
		let stepsWord = null;
		const plane = makePlane(), { install: installPage } = pageCommands({ plane, installOffer: { ask: async () => stepsWord }, readInstallSteps: (askedWord) => `steps of ${askedWord}` });
		await installPage();
		assertEqual(plane.openedBoxes, [], "the browser asked");
		stepsWord = "ios";
		await installPage();
		assertEqual(plane.openedBoxes, [["install", { text: "steps of ios" }]], "by hand");
	},

	"a page has the commands of the parts it was given"() {
		assertEqual([Object.keys(pageCommands({ plane: makePlane(), installOffer: {} })), Object.keys(pageCommands({ plane: makePlane(), keptFiles: {}, unsentGuard: {} }))], [["install"], ["new-version"]], "the commands");
	}
};

const strayErrors = [];
addEventListener("unhandledrejection", ({ reason }) => strayErrors.push(reason.message));
addEventListener("error", ({ message }) => strayErrors.push(message));
testCases["nothing of it is left as an error of the page"] = async () => {
	await new Promise((shortWait) => setTimeout(shortWait, 100));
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 asking tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
