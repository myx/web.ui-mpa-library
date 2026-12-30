// Runs in provider.html. A test passes when its function returns, and fails when it throws.

const { ProviderTrip, AddressBook, KeptValues, StepFlow, signInSteps } = await import(
	`${new URLSearchParams(location.search).get("library") || "../src/mpa261"}/mpa.js`
);

const testReport = document.getElementById("testReport"), startAddress = location.pathname + location.search;
let failedCount = 0;

function assertEqual(actualValue, expectedValue, checkedMatter) {
	const [actualText, expectedText] = [JSON.stringify(actualValue), JSON.stringify(expectedValue)];
	if (actualText !== expectedText) {
		throw new Error(`${checkedMatter}: expected ${expectedText}, got ${actualText}`);
	}
}

const visitValues = new KeptValues("test.trip.", "visit");
/** The page as the browser opens it at this address, with the trip of one application. `aliveStatus` is what the service answers before the page is left, or null where it cannot be reached. */
const openPage = (addressTail, aliveStatus = 200) => {
	history.replaceState(null, "", location.pathname + addressTail);
	const openedPages = [], addressBook = new AddressBook({ visitValues, openFirst() {}, openUnknown() {} });
	const providerTrip = new ProviderTrip({ visitValues, addressBook, serviceUrl: "/api", keepTime: "week", askAlive: async () => { if (aliveStatus === null) { throw new TypeError("no network"); } return { status: aliveStatus }; }, openPage: (pageAddress) => openedPages.push(pageAddress) });
	return { openedPages, addressBook, providerTrip };
};
const shownAddress = () => location.search + location.hash;

const testCases = {
	async "a person leaves for a provider by the address of the service, and the way and the asked address wait"() {
		const { openedPages, providerTrip } = openPage("?a=b#lamp:l1");
		await providerTrip.leave("big corp");
		assertEqual(openedPages, ["/api/sign-in/big%20corp?keep=week"], "the page that opens");
		const { providerTrip: nextTrip, addressBook } = openPage("?a=b&sign-in=expired");
		assertEqual(nextTrip.takeReturn(), { resultWord: "expired", wayName: "big corp", refusedAddress: "" }, "the return");
		addressBook.takeKept();
		assertEqual(shownAddress(), "?a=b#lamp:l1", "the address, with nothing of the return in it");
	},

	async "with no service at hand the page is not left, and nothing is kept"() {
		for (const aliveStatus of [null, 502]) {
			const { openedPages, providerTrip } = openPage("#lamp:l1", aliveStatus);
			const tripError = await providerTrip.leave("google").catch((caughtError) => caughtError);
			assertEqual([tripError?.detail, tripError?.isUnsent, openedPages, visitValues.get("way"), visitValues.get("asked")], ["offline", true, [], undefined, undefined], `an answer of ${aliveStatus}`);
		}
	},

	"a refusal names the address that the provider proved, and only an address"() {
		for (const [addressTail, refusedAddress] of [["?sign-in=refused#eve%2Bone%40example.org", "eve+one@example.org"], ["?sign-in=refused", ""], ["?sign-in=refused#call%20555%20now", ""], ["?sign-in=refused#%E0%A4%A", ""], ["?sign-in=refused#a@b.example call 555", ""]]) {
			assertEqual([openPage(addressTail).providerTrip.takeReturn(), shownAddress()], [{ resultWord: "refused", wayName: "", refusedAddress }, ""], addressTail);
		}
	},

	"a return is told once, and a start that is none keeps its address"() {
		const { providerTrip } = openPage("?sign-in=expired");
		assertEqual([providerTrip.takeReturn()?.resultWord, providerTrip.takeReturn()], ["expired", null], "told once");
		assertEqual([openPage("?a=b#lamp:l1").providerTrip.takeReturn(), shownAddress()], [null, "?a=b#lamp:l1"], "a start with an address");
		assertEqual([openPage("?sign-in=hello#lamp:l1").providerTrip.takeReturn(), shownAddress()], [null, "?sign-in=hello#lamp:l1"], "a word of another");
	},

	"the way of a sign-in that went well is forgotten"() {
		visitValues.set("way", "google");
		openPage("").providerTrip.takeReturn();
		assertEqual(visitValues.get("way"), undefined, "the way");
	},

	async "the flow begins at the step of the return, from where a person tries again or goes back"() {
		const leftWays = [], shownSteps = [], signInFlow = new StepFlow({ steps: signInSteps({ transport: {}, keepTime: "week", openKey: async () => null, leaveFor: async (wayName) => { leftWays.push(wayName); } }), firstStep: "ways", showStep: (stepName, flowData) => shownSteps.push([stepName, { ...flowData }]) });
		signInFlow.open("expired", { wayName: "google" });
		await signInFlow.take("sign-in", "google");
		await signInFlow.take("back");
		signInFlow.open("refused", { refusedAddress: "eve@example.org" });
		await signInFlow.take("back");
		signInFlow.open();
		assertEqual([leftWays, shownSteps.map(([stepName]) => stepName), shownSteps[0][1], shownSteps.at(-1)[1]], [["google"], ["expired", "ways", "refused", "ways", "ways"], { wayName: "google" }, {}], "the steps");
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
	visitValues.clear();
	try {
		await caseBody();
		reportItem.textContent = `PASS ${caseName}`;
	} catch (caughtError) {
		failedCount += 1;
		reportItem.textContent = `FAIL ${caseName}: ${caughtError.message}`;
	}
	testReport.append(reportItem);
}
history.replaceState(null, "", startAddress);
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 provider tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
