// Runs in lists.html. A test passes when its function returns, and fails when it throws.

const { ConnectionGuide, FrameTransport, KeptLists, KeptValues, MessageRouter, PersonSession, ServiceLists } = await import(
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

const DAY_TIME = 86400000;
const nextTurn = () => new Promise((shortWait) => setTimeout(shortWait, 20));

/** One load of the page of an application, with stand-in sockets. Each of one `namePrefix` finds what the last one kept. `stage.told` has the states and the old lists that were opened. */
const startPage = (namePrefix) => {
	const sockets = [], told = [], serviceLists = new ServiceLists({ groups: {}, links: { rowName: "link", keyNames: ["device"] } });
	const transport = new FrameTransport({ url: "/api", createSocket: () => { sockets.push({ sent: [], send(messageText) { this.sent.push(JSON.parse(messageText)); }, close() {} }); return sockets.at(-1); } });
	transport.keepSession = async () => { if (transport.state === "offline") { throw new Error("no network"); } };
	const keptLists = new KeptLists({
		transport, serviceLists, keptValues: new KeptValues(namePrefix),
		readPerson: ({ user: signedUser }) => signedUser.isStaying ? { name: signedUser.name } : null,
		openLists: ({ person: keptPerson, time: keptTime }) => told.push({ name: keptPerson.name, groups: serviceLists.all("groups").map(({ id }) => id), isTimed: Math.abs(Date.now() - keptTime) < 5000 })
	});
	// after the lists that are kept, as an application may do it
	transport.addEventListener("session", ({ detail: sessionData }) => serviceLists.load(sessionData));
	transport.addEventListener("account", () => { serviceLists.load({}); told.push("sign-in"); });
	const personSession = new PersonSession({ transport, channelName: namePrefix, keptValues: new KeptValues(namePrefix), readAccount: ({ user: signedUser }) => signedUser.name });
	new MessageRouter({ transport, serviceLists, openScreen: () => null });
	new ConnectionGuide({ transport, plane: { showConnection() {}, openState: (stateName) => told.push(stateName) }, isOccupied: () => false, onConnect() {}, openKept: () => keptLists.open() });
	const push = (command, argumentData, sequence = 0) => sockets.at(-1).onmessage({ data: JSON.stringify({ sequence, command, arguments: argumentData }) });
	const answer = (command, argumentData) => push(command, argumentData, sockets.at(-1).sent.at(-1).sequence);
	return {
		transport, personSession, serviceLists, told, push, answer,
		lose: () => sockets.at(-1).onclose(),
		async connect(answerCommand, answerData) { transport.open(); sockets.at(-1).onopen(); answer(answerCommand, answerData); await nextTurn(); },
		enter(personName, groupIds, { isStaying = true, ...otherData } = {}) { return this.connect("session-data", { session: `TOKEN-${personName}`, user: { name: personName, isStaying }, groups: groupIds.map((id) => ({ id })), ...otherData }); }
	};
};
/** What a start with no connection shows after the first state, for the page that comes next. */
const startLost = (namePrefix) => {
	const nextPage = startPage(namePrefix);
	nextPage.transport.open();
	nextPage.lose();
	assertEqual(nextPage.told.shift(), "connecting", "the first state");
	return nextPage;
};
const newPrefix = () => `test.${crypto.randomUUID()}.`;
const keptText = (namePrefix) => Object.entries(localStorage).filter(([keptKey]) => keptKey.startsWith(namePrefix)).map(([, valueText]) => valueText).join();

const testCases = {
	async "a start with no connection shows the last lists with their person and their time, once, and no screen of the loss"() {
		const namePrefix = newPrefix(), firstPage = startPage(namePrefix);
		await firstPage.enter("ada", ["team"]);
		const nextPage = startLost(namePrefix);
		nextPage.transport.open();
		nextPage.lose();
		nextPage.transport.close();
		firstPage.transport.close();
		assertEqual(nextPage.told, [{ name: "ada", groups: ["team"], isTimed: true }], "opened");
	},

	async "with nothing kept such a start has the screen of the loss"() {
		const nextPage = startLost(newPrefix());
		nextPage.transport.close();
		assertEqual(nextPage.told, ["offline"], "opened");
	},

	async "what the service pushed since is kept at a loss, and when the page is hidden or left"() {
		const keepMoments = { loss: ({ lose }) => lose(), hidden: () => document.dispatchEvent(new Event("visibilitychange", { bubbles: true })), left: () => dispatchEvent(new Event("pagehide")) };
		for (const [momentName, bringMoment] of Object.entries(keepMoments)) {
			const namePrefix = newPrefix(), firstPage = startPage(namePrefix);
			await firstPage.enter("ada", ["team"]);
			firstPage.push("notify-groups", { groups: [{ id: "team" }, { id: momentName }] });
			assertEqual(keptText(namePrefix).includes(momentName), false, `${momentName}, not before it`);
			bringMoment(firstPage);
			const nextPage = startLost(namePrefix);
			[firstPage, nextPage].forEach(({ transport }) => transport.close());
			assertEqual(nextPage.told[0].groups, ["team", momentName], momentName);
		}
	},

	async "the session itself is never kept"() {
		const namePrefix = newPrefix(), firstPage = startPage(namePrefix);
		await firstPage.enter("ada", ["team"]);
		firstPage.transport.close();
		assertEqual([keptText(namePrefix).includes("team"), keptText(namePrefix).includes("TOKEN")], [true, false], "the lists, and the token");
	},

	async "old lists are not kept again as new ones"() {
		const namePrefix = newPrefix(), firstPage = startPage(namePrefix);
		await firstPage.enter("ada", ["team"]);
		firstPage.transport.close();
		const textBefore = keptText(namePrefix), nextPage = startLost(namePrefix);
		await nextTurn();
		dispatchEvent(new Event("pagehide"));
		nextPage.transport.close();
		assertEqual(keptText(namePrefix) === textBefore, true, "the same text, with its time");
	},

	async "the return brings the lists anew, and those are kept from then on"() {
		const namePrefix = newPrefix(), firstPage = startPage(namePrefix);
		await firstPage.enter("ada", ["old"]);
		firstPage.transport.close();
		const nextPage = startLost(namePrefix);
		await nextPage.enter("ada", ["new"]);
		nextPage.transport.close();
		const lastPage = startLost(namePrefix);
		lastPage.transport.close();
		assertEqual([nextPage.serviceLists.all("groups"), lastPage.told[0].groups], [[{ id: "new" }], ["new"]], "on screen, and at the next start");
	},

	async "nothing is left after a sign-out, whether the service answers it or not"() {
		for (const isAnswered of [true, false]) {
			const namePrefix = newPrefix(), firstPage = startPage(namePrefix);
			await firstPage.enter("ada", ["team"]);
			const signOut = firstPage.personSession.signOut();
			await nextTurn();
			isAnswered ? firstPage.answer("account-expected", {}) : firstPage.lose();
			await signOut;
			dispatchEvent(new Event("pagehide"));
			firstPage.transport.close();
			assertEqual(keptText(namePrefix), "", isAnswered ? "answered" : "with the connection lost half way");
		}
	},

	async "a sign-out with old lists on screen and no connection takes them away at once"() {
		const namePrefix = newPrefix(), firstPage = startPage(namePrefix);
		await firstPage.enter("ada", ["team"]);
		firstPage.transport.close();
		const nextPage = startLost(namePrefix);
		await nextPage.personSession.signOut();
		nextPage.transport.close();
		assertEqual([/ada|team/.test(keptText(namePrefix)), nextPage.serviceLists.all("groups"), nextPage.told.at(-1)], [false, [], "sign-in"], "kept, on screen, and what stands there");
		const lastPage = startLost(namePrefix);
		lastPage.transport.close();
		assertEqual(lastPage.told, ["offline"], "at the next start");
	},

	async "a session that the service refuses takes the lists with it, also those on screen"() {
		const namePrefix = newPrefix(), firstPage = startPage(namePrefix);
		await firstPage.enter("ada", ["team"]);
		firstPage.transport.close();
		const nextPage = startLost(namePrefix);
		await nextPage.connect("account-expected", {});
		const toldLast = nextPage.told.at(-1);
		nextPage.transport.close();
		assertEqual([keptText(namePrefix), nextPage.serviceLists.all("groups"), toldLast], ["", [], "sign-in"], "kept, on screen, and what stands there");
	},

	async "another person takes the place of the one before, and one who does not stay signed in leaves nothing"() {
		const namePrefix = newPrefix(), startAs = async (...enterWords) => { const openedPage = startPage(namePrefix); await openedPage.enter(...enterWords); openedPage.transport.close(); };
		await startAs("ada", ["secret"]);
		await startAs("bert", ["team"]);
		assertEqual([keptText(namePrefix).includes("bert"), /ada|secret/.test(keptText(namePrefix))], [true, false], "the next person");
		await startAs("cleo", ["home"], { isStaying: false });
		assertEqual(keptText(namePrefix), "", "one who does not stay");
	},

	async "where the storage is full the older lists of the same person stay, and nothing of the person before"() {
		const namePrefix = newPrefix(), firstPage = startPage(namePrefix), secondPage = startPage(namePrefix), { setItem } = Storage.prototype;
		await firstPage.enter("ada", ["secret"]);
		const textBefore = keptText(namePrefix);
		Storage.prototype.setItem = () => { throw new DOMException("full", "QuotaExceededError"); };
		try {
			firstPage.push("notify-groups", { groups: [{ id: "more" }] });
			firstPage.transport.close();
			assertEqual([textBefore.includes("secret"), keptText(namePrefix) === textBefore], [true, true], "of the same person");
			await secondPage.enter("bert", ["team"]);
			secondPage.transport.close();
		} finally { Storage.prototype.setItem = setItem; }
		assertEqual(keptText(namePrefix), "", "after another person came");
	},

	async "lists are not shown past the end of the session that the service named, nor after a week where it named none"() {
		const { now } = Date;
		for (const [expire, waitedDays, isShown] of [[now() / 1000 + 3 * 86400, 2, true], [now() / 1000 + 3 * 86400, 4, false], [undefined, 6, true], [undefined, 8, false]]) {
			const namePrefix = newPrefix(), firstPage = startPage(namePrefix);
			await firstPage.enter("ada", ["team"], { expire });
			firstPage.transport.close();
			Date.now = () => now() + waitedDays * DAY_TIME;
			try {
				const nextPage = startLost(namePrefix);
				nextPage.transport.close();
				assertEqual([nextPage.told[0].name ?? nextPage.told[0], keptText(namePrefix) !== ""], isShown ? ["ada", true] : ["offline", false], `after ${waitedDays} days`);
			} finally { Date.now = now; }
		}
	},

	async "old lists on screen go when the person signs out in another window"() {
		const namePrefix = newPrefix(), firstPage = startPage(namePrefix), otherWindow = document.createElement("iframe");
		await firstPage.enter("ada", ["team"]);
		firstPage.transport.close();
		const lostPage = startLost(namePrefix);
		document.getElementById("testStage").append(otherWindow);
		const otherStorage = otherWindow.contentWindow.localStorage;
		otherStorage.setItem(`${namePrefix}look`, "soft");
		await new Promise((longWait) => setTimeout(longWait, 200));
		assertEqual(lostPage.told.length, 1, "another value changes nothing");
		Object.keys(otherStorage).filter((keptKey) => keptKey.startsWith(namePrefix)).forEach((keptKey) => otherStorage.removeItem(keptKey));
		await new Promise((longWait) => setTimeout(longWait, 200));
		lostPage.transport.close();
		otherWindow.remove();
		assertEqual([lostPage.serviceLists.all("groups"), lostPage.told.at(-1)], [[], "sign-in"], "on screen");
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
localStorage.clear();
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 kept lists tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
