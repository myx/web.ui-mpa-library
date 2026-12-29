// Runs in flows.html. A test passes when its function returns, and fails when it throws.

const { FrameError, StepFlow, signInSteps } = await import(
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

/** An answer that the test gives when it wants. */
const createAnswer = () => {
	const laterAnswer = {};
	laterAnswer.promise = new Promise((giveAnswer, failAnswer) => Object.assign(laterAnswer, { giveAnswer, failAnswer }));
	return laterAnswer;
};

/** What a promise came to: `["gave", value]` or `["failed", message]`. */
const resultOf = (startedAct) => startedAct.then((actAnswer) => ["gave", actAnswer], (actError) => ["failed", actError.message]);

/** A flow that notes each step shown, with its data as it was then. */
const createFlow = (flowSteps, firstStep) => {
	const shownSteps = [], stepFlow = new StepFlow({ steps: flowSteps, firstStep, showStep: (stepName, flowData) => shownSteps.push([stepName, { ...flowData }]) });
	return { stepFlow, shownSteps };
};

const CHALLENGE = { session: "S1", nonce: "N1", rig: "rig.example", request: "R1" };
/** The sign-in on a stand-in service. `answerProof` answers what a person proves. */
const createSignIn = (answerProof, ownSteps = {}) => {
	const askedFrames = [], keptTimes = [], leftWays = [];
	const transport = {
		async ask(commandName, commandValues) {
			askedFrames.push([commandName, commandValues.provider, commandValues.email ?? null, commandValues.code ?? null]);
			return { arguments: commandName === "sign-in-challenge" ? CHALLENGE : await answerProof(commandValues) };
		},
		keepSession: async (keepTime) => { keptTimes.push(keepTime); }
	};
	const ownKey = { publicLine: "ssh-ed25519 AAAA", fingerprint: async () => "SHA256:one", sign: async () => "signed" };
	const librarySteps = signInSteps({ transport, openKey: async (wayName) => wayName === "key" ? ownKey : null, leaveFor: async (wayName) => { leftWays.push(wayName); }, keepTime: "week" });
	return { askedFrames, keptTimes, leftWays, ...createFlow({ ...librarySteps, ...ownSteps }, "ways") };
};
const refuseProof = (reasonText) => () => { throw new FrameError("sign-in-verify", reasonText); };

const testCases = {
	async "an act leads to the next step, and what the flow holds goes with it"() {
		const { stepFlow, shownSteps } = createFlow({ ask: { give: (lampName) => ["check", { lampName }], count: () => undefined }, check: { back: () => ["ask"], done: async (_, { lampName }) => ["end", { said: `${lampName} is on` }] }, end: {} }, "ask");
		assertEqual([stepFlow.step, await stepFlow.take("give", "hall")], [null, undefined], "nothing is done before it opens");
		stepFlow.open();
		await stepFlow.take("count");
		await stepFlow.take("give", "hall");
		await stepFlow.take("back");
		await stepFlow.take("give", "roof");
		await stepFlow.take("done");
		assertEqual(shownSteps, [["ask", {}], ["check", { lampName: "hall" }], ["ask", { lampName: "hall" }], ["check", { lampName: "roof" }], ["end", { lampName: "roof", said: "roof is on" }]], "the steps shown");
		stepFlow.show();
		assertEqual([stepFlow.step, shownSteps.length, shownSteps.at(-1)[0]], ["end", 6, "end"], "shown once more");
		stepFlow.open();
		assertEqual(shownSteps.at(-1), ["ask", {}], "opened anew it holds nothing");
		assertEqual((await resultOf(stepFlow.take("done")))[1], "mpa: the step 'ask' has no act 'done'", "an act of another step");
	},

	async "an answer for a step that was left is dropped, and a failure is told also then"() {
		const givenAnswers = [createAnswer(), createAnswer(), createAnswer()], waitingAnswers = [...givenAnswers];
		const { stepFlow, shownSteps } = createFlow({ ask: { give: () => waitingAnswers.shift().promise, skip: () => ["other"] }, other: { back: () => ["ask"] }, late: {} }, "ask");
		stepFlow.open();
		const leftAct = resultOf(stepFlow.take("give"));
		await stepFlow.take("skip");
		givenAnswers[0].giveAnswer(["late"]);
		await stepFlow.take("back");
		const failedAct = resultOf(stepFlow.take("give"));
		stepFlow.end();
		givenAnswers[1].failAnswer(new Error("too late"));
		assertEqual([await leftAct, await failedAct, stepFlow.step], [["gave", undefined], ["failed", "too late"], null], "what the acts gave");
		assertEqual(shownSteps.map(([stepName]) => stepName), ["ask", "other", "ask"], "the steps shown");
		stepFlow.open();
		const heardAct = resultOf(stepFlow.take("give"));
		givenAnswers[2].failAnswer(new Error("refused"));
		assertEqual([await heardAct, stepFlow.step], [["failed", "refused"], "ask"], "a failure in the step on screen, which stays");
	},

	async "a sign-in by a code: asked, refused, asked again, right"() {
		const { stepFlow, shownSteps, askedFrames, keptTimes } = createSignIn(({ code: typedCode }) => { if (typedCode !== "22") { refuseProof("refused")(); } });
		stepFlow.open();
		await stepFlow.take("mail-code", "ada@example.org");
		await stepFlow.take("code-sign-in", "11");
		await stepFlow.take("mail-code", "ada@example.org");
		await stepFlow.take("back");
		await stepFlow.take("mail-code", "ada@example.org");
		assertEqual(keptTimes, [], "nothing is kept yet");
		await stepFlow.take("code-sign-in", "22");
		assertEqual(shownSteps.map(([stepName, { email: shownEmail, isRefused }]) => [stepName, shownEmail, isRefused]), [["ways", undefined, undefined], ["code", "ada@example.org", false], ["code", "ada@example.org", true], ["code", "ada@example.org", false], ["ways", "ada@example.org", false], ["code", "ada@example.org", false]], "the steps shown");
		assertEqual([askedFrames[0], askedFrames[1], askedFrames.length, keptTimes], [["sign-in-challenge", "email", "ada@example.org", null], ["sign-in-verify", "email", "ada@example.org", "11"], 5, ["week"]], "what was asked, and what is kept");
	},

	async "a key that the service does not know is shown, and any other fault is told"() {
		const unknownKey = createSignIn(refuseProof("refused")), brokenService = createSignIn(refuseProof("the rig could not answer")), knownKey = createSignIn(() => ({}));
		for (const { stepFlow } of [unknownKey, brokenService, knownKey]) { stepFlow.open(); }
		await unknownKey.stepFlow.take("sign-in", "key");
		assertEqual([unknownKey.shownSteps.at(-1), unknownKey.keptTimes], [["unregistered", { wayName: "key", keyLine: "ssh-ed25519 AAAA" }], []], "the line to register");
		await unknownKey.stepFlow.take("sign-in", "key");
		assertEqual(unknownKey.shownSteps.map(([stepName]) => stepName), ["ways", "unregistered", "unregistered"], "tried again from there");
		assertEqual([(await resultOf(brokenService.stepFlow.take("sign-in", "key")))[0], brokenService.stepFlow.step], ["failed", "ways"], "another fault");
		await knownKey.stepFlow.take("sign-in", "key");
		assertEqual([knownKey.shownSteps.length, knownKey.keptTimes, knownKey.leftWays], [1, ["week"], []], "a known one");
	},

	async "a way with no key of its own leaves for its provider"() {
		const { stepFlow, askedFrames, leftWays, keptTimes } = createSignIn(() => ({}));
		stepFlow.open();
		await stepFlow.take("sign-in", "google");
		assertEqual([leftWays, askedFrames, keptTimes], [["google"], [], []], "left, and nothing asked");
	},

	async "an application puts a step of its own in the place of one, and adds one"() {
		const { stepFlow, shownSteps, askedFrames } = createSignIn(() => ({}), { ways: { "sign-in": () => ["terms", { wayName: "key" }] }, terms: { agree: () => ["code", { email: "own@example.org", request: "OWN" }] } });
		stepFlow.open();
		await stepFlow.take("sign-in", "key");
		await stepFlow.take("agree");
		await stepFlow.take("code-sign-in", "33");
		assertEqual([shownSteps.map(([stepName]) => stepName), askedFrames], [["ways", "terms", "code"], [["sign-in-verify", "email", "own@example.org", "33"]]], "its own two, then the one of the library");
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 flow tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
