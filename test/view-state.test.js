// Runs in view-state.html. A test passes when its function returns, and fails when it throws.

const { ViewState, KeptValues, MessageRouter, ServiceLists } = await import(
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
/** The message of the error that `failingAct` throws. */
const errorOf = (failingAct) => { try { failingAct(); } catch (thrownError) { return thrownError.message; } return "no error"; };

const STORAGE_PREFIX = "test.view.";
const VIEW_FIELDS = {
	modeName: { startValue: "home", valueReach: "browser", clearedNames: ["findKind", "groupId"], isShared: true },
	groupId: { startValue: "", valueReach: "window", clearedNames: ["pickedPath"], isSteered: true },
	pickedPath: { startValue: null },
	findKind: { startValue: "" }
};
/** A view state with the names of the fields that each of its events tells. */
const makeView = (viewOptions = {}) => {
	const viewState = new ViewState({ storagePrefix: STORAGE_PREFIX, viewFields: VIEW_FIELDS, ...viewOptions }), toldChanges = [];
	viewState.addEventListener("change", ({ detail: changedNames }) => toldChanges.push([...changedNames]));
	return { viewState, toldChanges };
};
const readAll = (viewState) => Object.keys(VIEW_FIELDS).map((fieldName) => viewState.get(fieldName));

const testCases = {
	async "a field begins at its start, and several changes of one turn are told once"() {
		const { viewState, toldChanges } = makeView();
		assertEqual(readAll(viewState), ["home", "", null, ""], "the start");
		viewState.set({ pickedPath: "lamps/l1" });
		viewState.set({ findKind: "lamps" });
		assertEqual([readAll(viewState), toldChanges], [["home", "", "lamps/l1", "lamps"], []], "read at once, and not told yet");
		await null;
		assertEqual(toldChanges, [["pickedPath", "findKind"]], "told once");
	},

	async "the same value again is no change, also for a list and a record"() {
		const { viewState, toldChanges } = makeView();
		viewState.set({ pickedPath: ["a", { b: 1 }] });
		await null;
		viewState.set({ pickedPath: ["a", { b: 1 }], findKind: "" });
		await null;
		assertEqual(toldChanges, [["pickedPath"]], "the changes");
	},

	async "a change clears the fields that hang on it, and those that hang on these"() {
		const { viewState, toldChanges } = makeView();
		viewState.set({ groupId: "g1" });
		viewState.set({ pickedPath: "lamps/l1", findKind: "lamps" });
		await null;
		viewState.set({ modeName: "asks" });
		await null;
		assertEqual([readAll(viewState), toldChanges[1]], [["asks", "", null, ""], ["modeName", "findKind", "groupId", "pickedPath"]], "all of them");
		viewState.set({ pickedPath: "lamps/l2" });
		viewState.set({ modeName: "asks" });
		assertEqual(viewState.get("pickedPath"), "lamps/l2", "the same mode again clears nothing");
		viewState.set({ groupId: "g2", pickedPath: "lamps/l3" });
		assertEqual([viewState.get("groupId"), viewState.get("pickedPath")], ["g2", "lamps/l3"], "one that is given beside it stays");
	},

	"a kept field is there at the next start, for the browser or for the window"() {
		makeView().viewState.set({ modeName: "asks" });
		makeView().viewState.set({ groupId: "g1", pickedPath: "lamps/l1" });
		assertEqual(readAll(makeView().viewState), ["asks", "g1", null, ""], "the next start");
		sessionStorage.setItem(`${STORAGE_PREFIX}groupId`, "g2");
		assertEqual(readAll(makeView().viewState), ["asks", "g2", null, ""], "the window goes first, and a text is kept as it is");
		const listFields = { openIds: { startValue: [], valueReach: "browser" } };
		makeView({ viewFields: listFields }).viewState.set({ openIds: ["a", "b"] });
		assertEqual(makeView({ viewFields: listFields }).viewState.get("openIds"), ["a", "b"], "a list");
		localStorage.setItem(`${STORAGE_PREFIX}openIds`, "{broken");
		assertEqual(makeView({ viewFields: listFields }).viewState.get("openIds"), [], "a broken one counts as none");
	},

	"a value that is not allowed reads as the start, and is there again once it is allowed"() {
		let isOpen = false;
		const { viewState } = makeView({ viewFields: { modeName: { startValue: "home", isAllowed: (modeName) => modeName !== "asks" || isOpen } } });
		viewState.set({ modeName: "asks" });
		assertEqual(viewState.get("modeName"), "home", "not allowed");
		isOpen = true;
		assertEqual(viewState.get("modeName"), "asks", "allowed");
	},

	async "what is of a person goes with the person, also out of the browser, and the rest stays"() {
		const { viewState, toldChanges } = makeView();
		viewState.set({ modeName: "asks" });
		viewState.set({ groupId: "g1" });
		viewState.set({ pickedPath: "lamps/l1", findKind: "lamps" });
		await null;
		viewState.leavePerson();
		await null;
		assertEqual([readAll(viewState), toldChanges.at(-1)], [["asks", "", null, ""], ["groupId", "pickedPath", "findKind"]], "the fields");
		assertEqual([localStorage, sessionStorage].map((keptStore) => keptStore.getItem(`${STORAGE_PREFIX}groupId`)), [null, null], "the storage");
		assertEqual(readAll(makeView().viewState)[0], "asks", "the next start");
	},

	"a look as another person begins anew and keeps nothing, and the own choices stand again after it"() {
		const { viewState } = makeView(), keptGroup = () => [localStorage, sessionStorage].map((keptStore) => keptStore.getItem(`${STORAGE_PREFIX}groupId`));
		viewState.set({ modeName: "asks" });
		viewState.set({ groupId: "g1", findKind: "lamps" });
		viewState.startAnew(false);
		assertEqual([readAll(viewState), keptGroup()], [["asks", "", null, ""], ["g1", "g1"]], "the look begins");
		viewState.set({ groupId: "g2", pickedPath: "lamps/l1" });
		assertEqual(keptGroup(), ["g1", "g1"], "a choice in the look");
		viewState.set({ modeName: "runs" });
		assertEqual(localStorage.getItem(`${STORAGE_PREFIX}modeName`), "runs", "a shared one is kept also there");
		viewState.startAnew(true);
		assertEqual(readAll(viewState), ["runs", "g1", null, ""], "the look is over");
		viewState.set({ groupId: "g3" });
		assertEqual(keptGroup(), ["g3", "g3"], "a choice after it");
		viewState.startAnew(false);
		viewState.leavePerson();
		assertEqual(keptGroup(), [null, null], "a sign-out in the look takes the own ones too");
		viewState.set({ groupId: "g4" });
		assertEqual(keptGroup(), ["g4", "g4"], "the next person");
	},

	async "the service sets the fields that it may, and is refused any other whole"() {
		const transport = new EventTarget(), messageRouter = new MessageRouter({ transport, serviceLists: new ServiceLists({}), openScreen: () => null }), refusals = [];
		const { viewState, toldChanges } = makeView({ messageRouter, tellRefusal: ({ detail }) => refusals.push(detail) });
		const push = (pushedValues) => transport.dispatchEvent(new CustomEvent("notice", { detail: { command: "notify-view", arguments: pushedValues } }));
		push({ groupId: "g3" });
		assertEqual(viewState.get("groupId"), "g3", "one that it may set");
		push({ groupId: "g4", modeName: "asks" });
		push({ lampId: "l1" });
		await null;
		assertEqual([viewState.get("groupId"), viewState.get("modeName"), refusals, toldChanges], ["g3", "home", ["no steered field 'modeName'", "no steered field 'lampId'"], [["groupId"]]], "the others");
	},

	"a name that is no field is an error, and nothing is set"() {
		const { viewState } = makeView();
		assertEqual([errorOf(() => viewState.get("lampId")), errorOf(() => viewState.set({ findKind: "lamps", lampId: "l1" })), viewState.get("findKind")], ["mpa: no view field 'lampId'", "mpa: no view field 'lampId'", ""], "read and set");
		assertEqual(errorOf(() => makeView({ viewFields: { modeName: { startValue: "", clearedNames: ["lampId"] } } })), "mpa: no view field 'lampId'", "a field that clears one");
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
	["browser", "window"].forEach((valueReach) => new KeptValues(STORAGE_PREFIX, valueReach).clear());
}
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 view state tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
