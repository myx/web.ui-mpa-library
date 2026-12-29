// Runs in model.html. A test passes when its function returns, and fails when it throws.

const { Model } = await import(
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

function assertThrows(calledBody, messagePattern, checkedMatter) {
	let thrownError = null;
	try {
		calledBody();
	} catch (caughtError) {
		thrownError = caughtError;
	}
	assertEqual(messagePattern.test(String(thrownError?.message)), true, `${checkedMatter}, thrown: ${thrownError?.message}`);
}

/** A model with two sessions, and the changes it told of, each as plain data. */
async function createModel() {
	const model = new Model();
	model.fill("sessions", [{ id: "a", name: "One", tags: ["x"] }, { id: "b", name: "Two", tags: [] }]);
	await null;
	const toldChanges = [];
	model.addEventListener("change", ({ detail }) => toldChanges.push(Object.fromEntries([...detail].map(([collectionName, changedKeys]) => [collectionName, [...changedKeys].sort()]))));
	return { model, toldChanges };
}

const testCases = {
	async "model: put merges fields, and the other records stay the same objects"() {
		const { model, toldChanges } = await createModel();
		const [oldFirst, oldSecond] = model.all("sessions");
		model.put("sessions", { id: "a", state: "running" });
		await null;
		assertEqual(model.get("sessions", "a"), { id: "a", name: "One", tags: ["x"], state: "running" }, "merged");
		assertEqual([model.get("sessions", "a") === oldFirst, model.get("sessions", "b") === oldSecond], [false, true], "same objects");
		assertEqual(oldFirst, { id: "a", name: "One", tags: ["x"] }, "the record before");
		assertEqual(toldChanges, [{ sessions: ["a"] }], "told");
	},

	async "model: the changes of one turn come in one event"() {
		const { model, toldChanges } = await createModel();
		model.put("sessions", { id: "a", state: "running" });
		model.put("people", { id: 7, name: "Seven" });
		model.drop("sessions", "b");
		assertEqual(toldChanges, [], "told within the turn");
		await null;
		assertEqual(toldChanges, [{ sessions: ["a", "b"], people: ["7"] }], "told");
		assertEqual([model.get("people", 7)?.name, model.get("people", "7")?.name], ["Seven", "Seven"], "a number as a key");
	},

	async "model: the same data again tells nothing"() {
		const { model, toldChanges } = await createModel();
		const oldRecords = model.all("sessions");
		model.put("sessions", { tags: ["x"], name: "One", id: "a" });
		model.fill("sessions", [{ id: "a", tags: ["x"], name: "One" }, { id: "b", name: "Two", tags: [] }]);
		model.drop("sessions", "none");
		await null;
		assertEqual(toldChanges, [], "told");
		assertEqual(model.all("sessions").every((record, index) => record === oldRecords[index]), true, "same objects");
	},

	async "model: fill tells what came, went, changed and moved"() {
		const { model, toldChanges } = await createModel();
		model.fill("sessions", [{ id: "a", name: "One", tags: ["x", "y"] }, { id: "c", name: "Three" }]);
		await null;
		model.fill("sessions", [{ id: "c", name: "Three" }, { id: "a", name: "One", tags: ["x", "y"] }]);
		await null;
		assertEqual(toldChanges, [{ sessions: ["a", "b", "c"] }, { sessions: ["a", "c"] }], "told");
		assertEqual(model.all("sessions").map((record) => record.id), ["c", "a"], "order");
	},

	async "model: load replaces everything, a collection it does not name too"() {
		const { model } = await createModel();
		model.put("people", { id: "p" });
		model.load({ sessions: [{ id: "c" }] });
		assertEqual([model.all("sessions"), model.all("people")], [[{ id: "c" }], []], "records");
	},

	async "model: a record cannot be changed in place, and needs its key"() {
		const { model } = await createModel();
		assertThrows(() => { model.get("sessions", "a").name = "Other"; }, /read ?only/, "a write into a record");
		assertThrows(() => { model.fill("people", [{ id: "p", name: "P" }]); model.get("people", "p").name = "Q"; }, /read ?only/, "a write into a filled record");
		assertThrows(() => { model.put("people", { id: "p", name: "R" }); model.get("people", "p").name = "Q"; }, /read ?only/, "a write into a merged record");
		assertThrows(() => model.put("sessions", { name: "No key" }), /'sessions' has no 'id'/, "no key");
		const otherModel = new Model({ keyFields: { people: "address" } });
		otherModel.put("people", { address: "a@example.org" });
		assertEqual(otherModel.get("people", "a@example.org") !== null, true, "another key field");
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 model tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
