// Runs in install.html. A test passes when its function returns, and fails when it throws.

const { InstallOffer, followCount } = await import(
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

/** The offer of a browser to install the page. `asked` counts how often the person saw it. */
const bringOffer = () => {
	const browserOffer = Object.assign(new Event("beforeinstallprompt", { cancelable: true }), { asked: 0, async prompt() { this.asked += 1; } });
	dispatchEvent(browserOffer);
	return browserOffer;
};
const BROWSERS = {
	ios: { userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) Version/26.0 Mobile Safari/604.1", maxTouchPoints: 5 },
	"ios, an iPad that calls itself a Mac": { userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/26.0 Safari/605.1.15", maxTouchPoints: 5 },
	mac: { userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/26.0 Safari/605.1.15", maxTouchPoints: 0 },
	"other, Chrome on a Mac": { userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/143.0.0.0 Safari/537.36", maxTouchPoints: 0 },
	"other, Firefox": { userAgent: "Mozilla/5.0 (X11; Linux x86_64; rv:146.0) Gecko/20100101 Firefox/146.0", maxTouchPoints: 0 }
};

const testCases = {
	async "the offer of the browser waits until a person asks, and serves once"() {
		const installOffer = new InstallOffer(), browserOffer = bringOffer();
		assertEqual([browserOffer.defaultPrevented, browserOffer.asked], [true, 0], "held");
		assertEqual([await installOffer.ask(), browserOffer.asked], [null, 1], "asked");
		assertEqual([typeof await installOffer.ask(), browserOffer.asked], ["string", 1], "asked again, with no offer left");
	},

	async "with no offer it says which steps fit the browser"() {
		for (const [browserName, browserData] of Object.entries(BROWSERS)) {
			assertEqual(await new InstallOffer({ browser: browserData }).ask(), browserName.split(",")[0], browserName);
		}
	},

	"an install is possible in a tab alone, and no more once it was made"() {
		const { matchMedia } = globalThis, changes = [];
		try {
			globalThis.matchMedia = (mediaQuery) => ({ matches: mediaQuery === "(display-mode: standalone)" });
			assertEqual(new InstallOffer().isPossible, false, "in the installed application");
			globalThis.matchMedia = (mediaQuery) => ({ matches: mediaQuery === "(display-mode: browser)" });
			const installOffer = new InstallOffer({ onInstalled: () => changes.push(installOffer.isPossible) });
			assertEqual(installOffer.isPossible, true, "in a tab");
			dispatchEvent(new Event("appinstalled"));
			assertEqual([installOffer.isPossible, changes], [false, [false]], "after it");
		} finally { globalThis.matchMedia = matchMedia; }
	},

	async "the count follows the lists, and goes with the person"() {
		const transport = new EventTarget(), serviceLists = new EventTarget(), shownCounts = [];
		let openCount = 2;
		followCount({ transport, serviceLists, readCount: () => openCount, browser: { setAppBadge: async (shownCount) => { shownCounts.push(shownCount); throw new Error("not allowed"); } } });
		serviceLists.dispatchEvent(new Event("change"));
		openCount = 3;
		serviceLists.dispatchEvent(new Event("change"));
		transport.dispatchEvent(new Event("account"));
		assertEqual(shownCounts, [2, 3, 0], "what the icon shows");
		followCount({ transport, serviceLists, readCount: () => openCount, browser: {} });
		serviceLists.dispatchEvent(new Event("change"));
		assertEqual(shownCounts.length, 4, "a browser with no count is left alone");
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 install tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
