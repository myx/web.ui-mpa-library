// Runs in addresses.html. A test passes when its function returns, and fails when it throws.

const { AddressBook, KeptValues, ScreenTrail } = await import(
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

const startAddress = location.pathname + location.search;
/** Sets the address as a person does, and waits until the page was told. */
const goTo = (addressTail) => new Promise((addressTold) => {
	addEventListener("hashchange", () => addressTold(), { once: true });
	location.hash = addressTail;
});
const createBook = () => {
	history.replaceState(null, "", startAddress);
	const openedPlaces = [], closeBook = new AbortController(), visitValues = new KeptValues(`test.${crypto.randomUUID()}.`, "visit");
	const addressBook = new AddressBook({ visitValues, openFirst: () => openedPlaces.push("first"), openUnknown: () => openedPlaces.push("unknown"), signal: closeBook.signal });
	addressBook.registerAddress("lamp", (lampName) => { openedPlaces.push(`lamp ${lampName}`); });
	return { addressBook, openedPlaces, visitValues, end: () => { closeBook.abort(); history.replaceState(null, "", startAddress); } };
};
const createTrailScreen = (screenName) => ({ screenName, isKept: false, releaseCount: 0, release() { this.releaseCount += 1; } });

const testCases = {
	"an address opens what is registered for its kind, with the very text it was made of"() {
		const { addressBook, openedPlaces, end } = createBook(), oddName = "/hall/a?b=1&c=50%#ä:x y";
		history.replaceState(null, "", addressBook.addressOf("lamp", oddName));
		addressBook.open();
		end();
		assertEqual(openedPlaces, [`lamp ${oddName}`], "opened");
	},

	"a kind may have a hyphen, and an equals sign before its text, as older services write their addresses"() {
		const { addressBook, openedPlaces, end } = createBook();
		addressBook.registerAddress("lamp-light", (lampText) => { openedPlaces.push(`light ${lampText}`); });
		for (const addressTail of ["#lamp-light=ab%2Bc=", "#lamp-light:hall", "#lamp=yard"]) {
			history.replaceState(null, "", startAddress + addressTail);
			addressBook.open();
		}
		end();
		assertEqual(openedPlaces, ["light ab+c=", "light hall", "lamp yard"], "opened");
	},

	"with no address the first screen opens, and an unknown kind, an empty text and a broken one are told"() {
		const { addressBook, openedPlaces, end } = createBook();
		addressBook.open();
		for (const addressTail of ["#", "#moon:one", "#lamp:", "#lamp", "#lamp:50%", "#constructor:x"]) {
			history.replaceState(null, "", startAddress + addressTail);
			addressBook.open();
		}
		end();
		assertEqual(openedPlaces, ["first", "first", "unknown", "unknown", "unknown", "unknown", "unknown"], "opened");
	},

	async "an address that changes opens at once, and while the book is closed it waits"() {
		const { addressBook, openedPlaces, end } = createBook();
		await goTo("#lamp:early");
		assertEqual(openedPlaces, [], "before the first opening");
		addressBook.open();
		await goTo("#lamp:second");
		addressBook.close();
		await goTo("#lamp:third");
		assertEqual(openedPlaces.splice(0), ["lamp early", "lamp second"], "while nobody is signed in");
		addressBook.open();
		end();
		assertEqual(openedPlaces, ["lamp third"], "after the sign-in");
	},

	async "an opener that waits learns that another address stands, or that the person left"() {
		const { addressBook, end } = createBook(), askWanted = [];
		addressBook.registerAddress("slow", (slowName, isWanted) => { askWanted.push(isWanted); });
		await goTo("#slow:one");
		addressBook.open();
		assertEqual(askWanted[0](), true, "at first");
		await goTo("#slow:two");
		assertEqual([askWanted[0](), askWanted[1]()], [false, true], "after the second");
		addressBook.close();
		assertEqual(askWanted[1](), false, "after the person left");
		end();
	},

	"an address is kept while a sign-in leaves the page, comes back once, and one that is there already wins"() {
		const { addressBook, visitValues, end } = createBook();
		history.replaceState(null, "", `${startAddress}#lamp:hall`);
		addressBook.keep();
		history.replaceState(null, "", startAddress);
		addressBook.takeKept();
		assertEqual(location.hash, "#lamp:hall", "come back");
		addressBook.keep();
		history.replaceState(null, "", `${startAddress}#lamp:roof`);
		addressBook.takeKept();
		assertEqual(location.hash, "#lamp:roof", "the one that is there");
		history.replaceState(null, "", `${location.pathname}?place=one#lamp:roof`);
		addressBook.clear();
		assertEqual([location.hash, location.search], ["", "?place=one"], "cleared, and the rest stays");
		addressBook.takeKept();
		addressBook.keep();
		assertEqual([location.hash, visitValues.get("asked", null)], ["", null], "nothing is left to come back, and none is kept where there is none");
		end();
	},

	"a trail keeps the screens that led here, and Back takes them one by one"() {
		const longTrail = new ScreenTrail(), passedScreens = Array.from({ length: 40 }, (_unused, screenIndex) => createTrailScreen(`room ${screenIndex}`));
		passedScreens.slice(1).forEach((openedScreen, screenIndex) => longTrail.enter(openedScreen, longTrail.stepsOn(passedScreens[screenIndex], {})));
		assertEqual([longTrail.depth, passedScreens.find(({ releaseCount }) => releaseCount === 0).screenName], [39, "room 29"], "a long way keeps its last ten screens in the page, and every step");
		assertEqual(longTrail.screens?.map(({ screenName }) => screenName), passedScreens.slice(0, 39).map(({ screenName }) => screenName), "the held screens, those that left the page too");
		const backNames = [];
		while (longTrail.depth > 0) {
			const { screen: earlierScreen, trailSteps: earlierSteps } = longTrail.lastStep();
			longTrail.enter(earlierScreen, earlierSteps);
			backNames.push(earlierScreen.screenName);
		}
		assertEqual([backNames.length, backNames.at(-1)], [39, "room 0"], "and Back goes all the way");
		const screenTrail = new ScreenTrail(), [hallScreen, roofScreen, lastScreen] = ["hall", "roof", "last"].map(createTrailScreen);
		screenTrail.enter(roofScreen, screenTrail.stepsOn(hallScreen, { place: 30 }));
		screenTrail.enter(lastScreen, screenTrail.stepsOn(roofScreen, { place: 5 }));
		assertEqual([screenTrail.depth, hallScreen.isKept, roofScreen.isKept, hallScreen.releaseCount + roofScreen.releaseCount], [2, true, true, 0], "two links deep");
		const { screen: backScreen, state: backState, trailSteps } = screenTrail.lastStep();
		screenTrail.enter(backScreen, trailSteps);
		assertEqual([backScreen.screenName, backState, screenTrail.depth, hallScreen.releaseCount, roofScreen.releaseCount], ["roof", { place: 5 }, 1, 0, 0], "one step back");
		screenTrail.enter(lastScreen);
		assertEqual([screenTrail.depth, hallScreen.releaseCount, screenTrail.screens], [0, 1, []], "any other way lets the trail go");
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 address tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
