// Runs in example.html: drives the example application as a person does, in a frame. It needs the project `ui-mlt-library` beside this one.

const testReport = document.getElementById("testReport"), exampleFrame = document.getElementById("exampleFrame");
let failedCount = 0;

function assertEqual(actualValue, expectedValue, checkedMatter) {
	const [actualText, expectedText] = [JSON.stringify(actualValue), JSON.stringify(expectedValue)];
	if (actualText !== expectedText) {
		throw new Error(`${checkedMatter}: expected ${expectedText}, got ${actualText}`);
	}
}

const exampleNodes = (nodeSelector) => [...exampleFrame.contentDocument.querySelectorAll(nodeSelector)];
/** Waits until the example shows what `readShown` looks for, and gives it. */
const waitShown = async (readShown, waitedMatter) => {
	for (const lastMoment = Date.now() + 5000; Date.now() < lastMoment; await new Promise((shortWait) => setTimeout(shortWait, 20))) {
		const shownThing = readShown();
		if (shownThing) { return shownThing; }
	}
	throw new Error(`${waitedMatter}: not shown. The page: ${exampleFrame.contentDocument.body.innerText.slice(0, 200)}`);
};
const press = async (nodeSelector) => (await waitShown(() => exampleNodes(nodeSelector).at(-1), nodeSelector)).click();
/** Fills the one field of the box and presses its command. */
const fillBox = async (fieldName, typedText, buttonName) => {
	const fieldInput = await waitShown(() => exampleNodes(`modal-screen label.label-${fieldName} ~ * input, modal-screen label.label-${fieldName} ~ input`).at(-1), fieldName);
	fieldInput.value = typedText;
	fieldInput.dispatchEvent(new exampleFrame.contentWindow.Event("input", { bubbles: true }));
	await press(`modal-screen form-commands button.button-${buttonName}`);
};
const shownLamps = () => exampleNodes("index-list > pane-block").map((lampNode) => lampNode.innerText.replace(/\s+/g, " ").trim());
const openExample = async () => {
	const frameLoaded = new Promise((loadDone) => { exampleFrame.onload = loadDone; });
	exampleFrame.src = "../example/index.html";
	await frameLoaded;
};

const testCases = {
	async "a person signs in with a code from the mail, and a wrong code is told"() {
		sessionStorage.clear();
		await openExample();
		await fillBox("address", "ada@example.org", "sign-in");
		await fillBox("code", "0000", "sign-in");
		await waitShown(() => exampleNodes('modal-screen[data-kind="error"]')[0], "the refused code");
		await fillBox("code", "1234", "sign-in");
		await waitShown(() => shownLamps().length === 2 && exampleNodes("modal-screen").length === 0, "the lamps, and no box over them");
	},

	async "every button has its picture and its word, and the list stands under the text"() {
		assertEqual(exampleNodes("view-commands button").map((shownButton) => ["::before", "::after"].map((partName) => exampleFrame.contentWindow.getComputedStyle(shownButton, partName)).map((partStyle) => partStyle.content + partStyle.maskImage.includes("/i/"))), [['""true', '"Add"false'], ['""true', '"Sign out"false']], "the buttons");
		assertEqual(exampleNodes("index-list")[0].getBoundingClientRect().top - exampleNodes("view-text.lamps")[0].getBoundingClientRect().bottom < 20, true, "the list");
	},

	async "a lamp that the service pushes joins the list"() {
		await waitShown(() => shownLamps().length === 3, "the third lamp");
		assertEqual(shownLamps().map((lampText) => lampText.split(" ")[0]), ["Hall", "Kitchen", "Garden"], "the lamps");
	},

	async "the form adds a lamp, and a refused place is marked at its field with the text still there"() {
		await press("view-commands button.button-add");
		await fillBox("place", "Hall", "add");
		await waitShown(() => exampleNodes("modal-screen")[0]?.innerText.includes("There is a lamp already."), "the refusal");
		assertEqual(exampleNodes("modal-screen input")[0].value, "Hall", "what is typed");
		await fillBox("place", "Cellar", "add");
		await waitShown(() => shownLamps().length === 4 && exampleNodes("modal-screen").length === 0, "the fourth lamp");
	},

	async "a lost connection is said in a line over the lamps, and a start with none by a screen that leads on"() {
		const lineShown = () => exampleNodes("net-line.connection")[0].getClientRects().length === 1;
		assertEqual(lineShown(), false, "no line while the service answers");
		exampleFrame.contentWindow.dispatchEvent(new Event("offline"));
		assertEqual([lineShown(), shownLamps().length], [true, 4], "the line, and the lamps still there");
		await press("net-line.connection > button.button-retry");
		await waitShown(() => !lineShown(), "the end of the line");
		sessionStorage.setItem("stand-in-away", "yes");
		await openExample();
		await waitShown(() => exampleNodes("screen.offline view-image[data-i=offline]")[0], "the screen with no connection");
		assertEqual(lineShown(), false, "no line over that screen");
		sessionStorage.removeItem("stand-in-away");
		await press("screen.offline button.button-retry");
		await waitShown(() => shownLamps().length > 1, "the lamps after the retry");
	},

	async "a reload keeps the person, and a sign-out ends it, also for the next reload"() {
		await openExample();
		await waitShown(() => shownLamps().length > 1, "the lamps after a reload");
		await press("view-commands button.button-sign-out");
		await waitShown(() => exampleNodes("view-text.guest").length === 1 && shownLamps().length === 0, "the way in");
		await openExample();
		await waitShown(() => exampleNodes("modal-screen label.label-address")[0], "the sign-in after a reload");
		assertEqual(shownLamps(), [], "the lamps");
	},

	async "a break of the connection keeps the step of the sign-in, so the code from the mail still counts"() {
		await fillBox("address", "ada@example.org", "sign-in");
		await waitShown(() => exampleNodes("modal-screen label.label-code")[0], "the box of the code");
		exampleFrame.contentWindow.dispatchEvent(new Event("offline"));
		await waitShown(() => exampleNodes("screen.offline")[0], "the screen with no connection");
		exampleFrame.contentWindow.dispatchEvent(new Event("online"));
		await waitShown(() => exampleNodes("modal-screen label")[0] && !exampleNodes("screen.offline")[0], "a box of the sign-in");
		assertEqual(exampleNodes("modal-screen label").map((labelNode) => labelNode.className), ["label-code"], "the step after the break");
		await fillBox("code", "1234", "sign-in");
		await waitShown(() => shownLamps().length > 1 && exampleNodes("modal-screen").length === 0, "the lamps");
	},

	async "the page and its script stand in under 150 lines"() {
		const lineCounts = await Promise.all(["index.html", "lamps.js"].map(async (fileName) => (await (await fetch(`../example/${fileName}`)).text()).trimEnd().split("\n").length));
		assertEqual(lineCounts.reduce((lineSum, lineCount) => lineSum + lineCount) < 150, true, `the lines ${lineCounts}`);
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 example tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
