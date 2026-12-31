// Runs in files.html. A test passes when its function returns, and fails when it throws.

const libraryFolder = new URLSearchParams(location.search).get("library") || "../src/mpa261";
const { KeptFiles } = await import(`${libraryFolder}/mpa.js`);
const workerText = await (await fetch(new URL(`${libraryFolder}/mpa-worker.js`, location.href))).text();

const testReport = document.getElementById("testReport");
let failedCount = 0;

function assertEqual(actualValue, expectedValue, checkedMatter) {
	const [actualText, expectedText] = [JSON.stringify(actualValue), JSON.stringify(expectedValue)];
	if (actualText !== expectedText) {
		throw new Error(`${checkedMatter}: expected ${expectedText}, got ${actualText}`);
	}
}

const SITE_ORIGIN = "https://shop.example";
const SHOP_FILES = { name: "shop", version: "v2", files: { "/": "sha256-page", "/shop.js": "sha256-script", "https://cdn.example/shop.css": "sha256-style" } };

/** The caches of a browser, by name. A file whose hash is in `changedHashes` comes from the network with another content. */
const createCaches = (cacheNames = [], changedHashes = []) => {
	const cacheMap = new Map(cacheNames.map((cacheName) => [cacheName, new Map()]));
	return {
		cacheMap, askedFiles: [],
		keys: async () => [...cacheMap.keys()],
		delete: async (cacheName) => cacheMap.delete(cacheName),
		match: async (askedAddress, { cacheName }) => cacheMap.get(cacheName)?.get(askedAddress),
		async open(cacheName) {
			cacheMap.has(cacheName) || cacheMap.set(cacheName, new Map());
			return {
				addAll: async (askedFiles) => {
					this.askedFiles.push(...askedFiles);
					if (askedFiles.some(({ integrity }) => changedHashes.includes(integrity))) { throw new TypeError("another content"); }
					askedFiles.forEach(({ url }) => cacheMap.get(cacheName).set(url, `kept ${url}`));
				},
				match: async (askedAddress) => cacheMap.get(cacheName)?.get(askedAddress)
			};
		}
	};
};

/** Runs the worker with its list filled in as a build does it. `raise` gives what the worker answers to an event, and `ask` to a request. */
const startWorker = ({ appFiles = SHOP_FILES, cacheNames, changedHashes } = {}) => {
	const workerCaches = createCaches(cacheNames, changedHashes), listeners = {}, startedWorker = { caches: workerCaches, isTakenOver: false };
	const filledText = workerText.replace(/^const APP_FILES = .*$/m, `const APP_FILES = ${JSON.stringify(appFiles)};`);
	assertEqual(filledText === workerText, false, "the list was filled in");
	new Function("caches", "location", "Request", "fetch", "addEventListener", "skipWaiting", filledText)(
		workerCaches, new URL(`${SITE_ORIGIN}/mpa-worker.js`),
		class { constructor(fileUrl, fileOptions) { Object.assign(this, { url: new URL(fileUrl, SITE_ORIGIN).href, ...fileOptions }); } },
		async ({ url }) => `network ${url}`,
		(eventName, eventListener) => { listeners[eventName] = eventListener; },
		() => { startedWorker.isTakenOver = true; }
	);
	startedWorker.raise = async (eventName, eventData = {}) => {
		let awaitedWork;
		const takeWork = (eventWork) => { awaitedWork = eventWork; };
		listeners[eventName]({ ...eventData, waitUntil: takeWork, respondWith: takeWork });
		return awaitedWork;
	};
	startedWorker.ask = (askedPath, { mode = "cors", method = "GET" } = {}) => startedWorker.raise("fetch", { request: { url: new URL(askedPath, SITE_ORIGIN).href, mode, method } });
	return startedWorker;
};

/** The files of an application in a browser with a stand-in worker. `bring` lets a new version come, and `told` has what was offered and done. */
const createFiles = ({ active = {}, waiting = null, registerError, cacheNames } = {}) => {
	const told = [], fileCaches = createCaches(cacheNames), registration = Object.assign(new EventTarget(), { active, waiting, installing: null, update: async () => { told.push("look"); }, unregister: async () => { told.push("unregister"); } });
	const createVersion = () => Object.assign(new EventTarget(), { state: "installing", postMessage: (workerWord) => told.push(workerWord), enter(stateName) { this.state = stateName; this.dispatchEvent(new Event("statechange")); } });
	registration.waiting = waiting && createVersion();
	const keptFiles = new KeptFiles({
		workerUrl: "/mpa-worker.js", filesName: "shop", offerVersion: () => told.push("offer"), reloadPage: () => told.push("reload"), cacheStore: fileCaches,
		workerHost: { register: async (...registerWords) => { told.push(registerWords); if (registerError) { throw registerError; } return registration; } }
	});
	return { keptFiles, registration, told, fileCaches, bring() {
		const newVersion = createVersion();
		registration.installing = newVersion;
		registration.dispatchEvent(new Event("updatefound"));
		registration.waiting = newVersion;
		newVersion.enter("installed");
		return newVersion;
	} };
};

const testCases = {
	async "worker: every file of the list is loaded anew, against its hash, and one that is another takes the whole version away"() {
		const goodWorker = startWorker();
		await goodWorker.raise("install");
		assertEqual(goodWorker.caches.askedFiles, [
			{ url: `${SITE_ORIGIN}/`, cache: "reload", integrity: "sha256-page" }, { url: `${SITE_ORIGIN}/shop.js`, cache: "reload", integrity: "sha256-script" }, { url: "https://cdn.example/shop.css", cache: "reload", integrity: "sha256-style" }
		], "what is asked for");
		assertEqual([...goodWorker.caches.cacheMap].map(([cacheName, keptFiles]) => [cacheName, keptFiles.size]), [["shop-files:v2", 3]], "what is kept");
		assertEqual(await startWorker({ changedHashes: ["sha256-script"] }).raise("install").catch((installError) => installError.message), "another content", "a wrong file");
	},

	async "worker: the page opens from what is kept, whatever its query and its hash say"() {
		const shopWorker = startWorker();
		await shopWorker.raise("install");
		assertEqual(await Promise.all(["/", "/?sign-in=refused", "/#order:7"].map((askedPath) => shopWorker.ask(askedPath, { mode: "navigate" }))), Array(3).fill(`kept ${SITE_ORIGIN}/`), "the page");
		assertEqual(await Promise.all(["/shop.js", "https://cdn.example/shop.css"].map((askedPath) => shopWorker.ask(askedPath))), [`kept ${SITE_ORIGIN}/shop.js`, "kept https://cdn.example/shop.css"], "its files");
	},

	async "worker: the service, the return of a sign-in, a change and an unknown address are left to the network"() {
		const shopWorker = startWorker();
		await shopWorker.raise("install");
		assertEqual(await Promise.all([shopWorker.ask("/api"), shopWorker.ask("/", { method: "POST" }), shopWorker.ask("/sign-in-return?code=1", { mode: "navigate" }), shopWorker.ask("/shop.js?other"), shopWorker.ask("/none", { mode: "navigate" })]), [undefined, undefined, undefined, undefined, undefined], "what the worker answers");
	},

	async "worker: a file that the browser has dropped comes from the network, and brings no empty cache back"() {
		const shopWorker = startWorker();
		await shopWorker.raise("install");
		shopWorker.caches.cacheMap.clear();
		assertEqual(await shopWorker.ask("/shop.js"), `network ${SITE_ORIGIN}/shop.js`, "the answer");
		assertEqual([...shopWorker.caches.cacheMap.keys()], [], "what is kept after it");
	},

	async "worker: a version waits until it is told to start, then drops the older ones of this application alone"() {
		const shopWorker = startWorker({ cacheNames: ["shop-files:v1", "shop-notes", "bar-files:v1"] });
		await shopWorker.raise("install");
		await shopWorker.raise("message", { data: "other" });
		assertEqual([shopWorker.isTakenOver, shopWorker.caches.cacheMap.has("shop-files:v1")], [false, true], "while it waits");
		await shopWorker.raise("message", { data: "take-over" });
		await shopWorker.raise("activate");
		assertEqual([shopWorker.isTakenOver, [...shopWorker.caches.cacheMap.keys()]], [true, ["shop-notes", "bar-files:v1", "shop-files:v2"]], "after the start");
	},

	async "worker: with no list filled in it keeps nothing and answers nothing"() {
		const emptyWorker = startWorker({ appFiles: { name: "", version: "", files: {} } });
		await emptyWorker.raise("install");
		assertEqual([emptyWorker.caches.askedFiles, await emptyWorker.ask("/", { mode: "navigate" })], [[], undefined], "files and answer");
	},

	async "a new version is offered once it is whole, and the first one of a browser is not"() {
		const knownBrowser = createFiles();
		assertEqual(await knownBrowser.keptFiles.start(), true, "started");
		assertEqual(knownBrowser.told, [["/mpa-worker.js", { updateViaCache: "none" }]], "what is registered, and nothing offered");
		knownBrowser.bring();
		assertEqual(knownBrowser.told.slice(1), ["offer"], "a version that came");
		const newBrowser = createFiles({ active: null });
		await newBrowser.keptFiles.start();
		newBrowser.bring();
		assertEqual(newBrowser.told.slice(1), [], "the first visit");
	},

	async "a version that waits already is offered at the start, and one that is on its way then"() {
		const waitingBrowser = createFiles({ waiting: true });
		await waitingBrowser.keptFiles.start();
		assertEqual(waitingBrowser.told.slice(1), ["offer"], "one that waits");
		const loadingBrowser = createFiles();
		const newVersion = Object.assign(new EventTarget(), { state: "installing" });
		loadingBrowser.registration.installing = newVersion;
		await loadingBrowser.keptFiles.start();
		newVersion.state = "installed";
		newVersion.dispatchEvent(new Event("statechange"));
		assertEqual(loadingBrowser.told.slice(1), ["offer"], "one on its way");
	},

	async "the page loads anew when the version has started, not before, and at once where another window started it"() {
		const { keptFiles, registration, told, bring } = createFiles();
		await keptFiles.start();
		const newVersion = bring();
		told.length = 0;
		keptFiles.startVersion();
		newVersion.enter("activating");
		assertEqual(told, ["take-over"], "while it starts");
		newVersion.enter("activated");
		assertEqual(told, ["take-over", "reload"], "started");
		registration.waiting = null;
		told.length = 0;
		keptFiles.startVersion();
		assertEqual(told, ["reload"], "started by another window");
	},

	async "a look for a new version asks the browser, and one that fails is no fault"() {
		const { keptFiles, registration, told } = createFiles();
		await keptFiles.look();
		assertEqual(told, [], "before the start");
		await keptFiles.start();
		await keptFiles.look();
		assertEqual(told.slice(1), ["look"], "after it");
		registration.update = async () => { throw new TypeError("no network"); };
		await keptFiles.look();
	},

	async "a return to the page looks for a new version, and leaving it does not"() {
		const { keptFiles, told } = createFiles();
		await keptFiles.start();
		try {
			for (const pageState of ["hidden", "visible"]) {
				told.length = 0;
				Object.defineProperty(document, "visibilityState", { configurable: true, value: pageState });
				document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
				assertEqual(told, pageState === "visible" ? ["look"] : [], pageState);
			}
		} finally {
			delete document.visibilityState;
		}
	},

	async "the kept files of this application are dropped with their worker, and nothing else"() {
		const { keptFiles, told, fileCaches } = createFiles({ cacheNames: ["shop-files:v1", "shop-files:v2", "bar-files:v1", "shop-notes"] });
		await keptFiles.start();
		await keptFiles.drop();
		assertEqual([told.slice(1), [...fileCaches.cacheMap.keys()]], [["unregister"], ["bar-files:v1", "shop-notes"]], "what is left");
	},

	async "a browser that keeps no files runs the application all the same"() {
		const keptFiles = new KeptFiles({ workerUrl: "/mpa-worker.js", filesName: "shop", offerVersion() {}, workerHost: null, cacheStore: null });
		assertEqual(await keptFiles.start(), false, "with no worker");
		await keptFiles.look();
		await keptFiles.drop();
		assertEqual(await createFiles({ registerError: new TypeError("refused") }).keptFiles.start(), false, "with a refused one");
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
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 files tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
