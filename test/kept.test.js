// Runs in kept.html. A test passes when its function returns, and fails when it throws.

const { KeptValues, PersonOffers } = await import(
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

/** The kept values of one application, one for each reach. */
const createValues = () => ["browser", "window", "visit"].map((valueReach) => new KeptValues("test.", valueReach));

const testCases = {
	"a value is kept for the browser, under the prefix of the application"() {
		const [browserValues] = createValues();
		assertEqual([browserValues.get("look", "plain"), browserValues.get("look")], ["plain", undefined], "nothing kept");
		browserValues.set("look", "soft");
		assertEqual([browserValues.get("look", "plain"), localStorage.getItem("test.look"), sessionStorage.getItem("test.look")], ["soft", "soft", null], "kept");
		browserValues.set("look", "");
		assertEqual(browserValues.get("look", "plain"), "", "an empty text is a value");
	},

	"a window has its own value, and a new window starts with the last one of any"() {
		const [browserValues, windowValues] = createValues();
		windowValues.set("role", "admin");
		localStorage.setItem("test.role", "client");
		assertEqual([windowValues.get("role"), browserValues.get("role")], ["admin", "client"], "another window chose since");
		sessionStorage.removeItem("test.role");
		assertEqual(windowValues.get("role"), "client", "a new window");
	},

	"a value of a visit is of this window alone, and is taken once"() {
		const [browserValues, windowValues, visitValues] = createValues();
		visitValues.set("asked", "#task:1");
		assertEqual([localStorage.getItem("test.asked"), visitValues.get("asked"), visitValues.get("asked")], [null, "#task:1", "#task:1"], "read");
		assertEqual([visitValues.take("asked"), visitValues.take("asked", "none"), sessionStorage.getItem("test.asked")], ["#task:1", "none", null], "taken");
		windowValues.set("role", "admin");
		assertEqual([windowValues.take("role"), windowValues.get("role"), browserValues.get("role")], ["admin", undefined, undefined], "of a window, in both places");
	},

	"data is kept whole, and what cannot be read is as if it were not there"() {
		const [browserValues] = createValues();
		browserValues.setData("typed", ["one", "two"]);
		assertEqual([browserValues.getData("typed", []), browserValues.getData("open", [])], [["one", "two"], []], "a list");
		localStorage.setItem("test.typed", '["one",');
		assertEqual(browserValues.getData("typed", []), [], "a broken one");
	},

	"clear takes the values of this application and no other"() {
		const [browserValues, windowValues, visitValues] = createValues();
		browserValues.set("look", "soft");
		windowValues.set("role", "admin");
		visitValues.set("asked", "#task:1");
		localStorage.setItem("tester.look", "of another");
		windowValues.clear();
		assertEqual([browserValues.get("look"), windowValues.get("role"), visitValues.get("asked"), localStorage.getItem("tester.look")], [undefined, undefined, undefined, "of another"], "what is left");
	},

	"with a full or closed storage the values hold as long as the page"() {
		const [browserValues, windowValues] = createValues(), { setItem } = Storage.prototype;
		browserValues.set("look", "soft");
		Storage.prototype.setItem = () => { throw new DOMException("full", "QuotaExceededError"); };
		try {
			browserValues.set("look", "plain");
			windowValues.set("role", "admin");
			assertEqual([browserValues.get("look"), windowValues.get("role"), browserValues.get("role")], ["plain", "admin", "admin"], "full");
		} finally {
			Storage.prototype.setItem = setItem;
		}
		browserValues.set("look", "simple");
		assertEqual([browserValues.get("look"), localStorage.getItem("test.look")], ["simple", "simple"], "with room again");
		const storePlaces = ["localStorage", "sessionStorage"].map((storeName) => [storeName, Object.getOwnPropertyDescriptor(window, storeName)]);
		for (const [storeName] of storePlaces) {
			Object.defineProperty(window, storeName, { configurable: true, get() { throw new DOMException("closed", "SecurityError"); } });
		}
		try {
			assertEqual(windowValues.get("side", "left"), "left", "closed, nothing kept");
			windowValues.set("side", "right");
			assertEqual([windowValues.get("side"), windowValues.take("side"), windowValues.get("side", "left")], ["right", "right", "left"], "closed");
			browserValues.set("look", "boring");
			windowValues.clear();
			assertEqual(browserValues.get("look", "none"), "none", "closed and cleared");
		} finally {
			for (const [storeName, storePlace] of storePlaces) {
				delete window[storeName];
				storePlace && Object.defineProperty(window, storeName, storePlace);
			}
		}
	},

	"an unknown reach is an error"() {
		let thrownError = null;
		try { new KeptValues("test.", "forever"); } catch (caughtError) { thrownError = caughtError; }
		assertEqual(thrownError?.message, "mpa: no reach 'forever'", "the error");
	},

	"the service alone says which commands and lists a person has"() {
		const personOffers = new PersonOffers({ listNames: ["sessions", "people", "asks"], listCommands: { asks: "asks-read" } }), { mayCall, isHidden } = personOffers;
		assertEqual([mayCall("launch"), isHidden("sessions"), isHidden("asks")], [false, true, true], "before a session");
		personOffers.take({ offers: ["launch", "asks-read"], lists: ["sessions"] });
		assertEqual([mayCall("launch"), mayCall("stop"), isHidden("sessions"), isHidden("people")], [true, false, false, true], "in a session");
		assertEqual([isHidden("asks"), isHidden("found")], [false, false], "a list that a command reads, and one of the application's own");
		personOffers.take({ offers: ["launch"], lists: ["people"] });
		assertEqual([isHidden("sessions"), isHidden("people"), isHidden("asks")], [true, false, true], "in another role");
		personOffers.take();
		assertEqual([mayCall("launch"), isHidden("people")], [false, true], "after a sign-out");
	}
};

for (const [caseName, caseBody] of Object.entries(testCases)) {
	const reportItem = document.createElement("li");
	localStorage.clear();
	sessionStorage.clear();
	try {
		await caseBody();
		reportItem.textContent = `PASS ${caseName}`;
	} catch (caughtError) {
		failedCount += 1;
		reportItem.textContent = `FAIL ${caseName}: ${caughtError.message}`;
	}
	testReport.append(reportItem);
}
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 kept values tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
