// Runs in trusted.html, whose security policy asks for Trusted Types. A test passes when its function returns, and fails when it throws.

import { KeptFiles } from "../src/mpa261/mpa.js";

const testReport = document.getElementById("testReport");
let failedCount = 0;

function assertEqual(actualValue, expectedValue, checkedMatter) {
	const [actualText, expectedText] = [JSON.stringify(actualValue), JSON.stringify(expectedValue)];
	if (actualText !== expectedText) {
		throw new Error(`${checkedMatter}: expected ${expectedText}, got ${actualText}`);
	}
}

/** Takes an address as the browser does here: a script that is never put into the page refuses a plain text. */
const takenAddress = (scriptAddress) => {
	const scriptNode = document.createElement("script");
	scriptNode.src = scriptAddress;
	return scriptNode.getAttribute("src");
};

const testCases = {
	"this page refuses a plain text as the address of a script"() {
		let refusedName = "";
		try {
			takenAddress("worker.js");
		} catch (caughtError) {
			refusedName = caughtError.name;
		}
		assertEqual(refusedName, "TypeError", "a plain text");
	},

	async "the worker is registered, also a second one of the page"() {
		const askedAddresses = [], workerHost = { register: async (workerAddress) => { askedAddresses.push(takenAddress(workerAddress)); return Object.assign(new EventTarget(), { waiting: null, installing: null, active: null }); } };
		for (const workerUrl of ["worker.js", "other-worker.js"]) {
			assertEqual(await new KeptFiles({ workerUrl, filesName: "test", offerVersion() {}, workerHost }).start(), true, workerUrl);
		}
		assertEqual(askedAddresses, ["worker.js", "other-worker.js"], "the addresses");
	}
};

for (const [caseName, caseBody] of Object.entries(testCases)) {
	let failureText = "";
	try {
		await caseBody();
	} catch (caughtError) {
		failedCount += 1;
		failureText = `: ${caughtError.message}`;
	}
	const reportItem = document.createElement("li");
	reportItem.textContent = `${failureText ? "FAIL" : "PASS"} ${caseName}${failureText}`;
	testReport.append(reportItem);
}

document.title = `${failedCount ? `FAIL ${failedCount} of` : "PASS"} ${testReport.childElementCount} trusted types tests`;
document.documentElement.dataset.testResult = failedCount ? "fail" : "pass";
