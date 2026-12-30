// Runs in transport.html. A test passes when its function returns, and fails when it throws. The service is a stand-in socket.

import { createAuthenticator } from "./stand-in-authenticator.js";

const libraryUrl = `${new URLSearchParams(location.search).get("library") || "../src/mpa261"}/mpa.js`;
const { FrameTransport, FrameError, BrowserKey, Passkey, signInWithKey } = await import(libraryUrl);

const testReport = document.getElementById("testReport");
const SESSION = { session: "TOKEN", groups: [] };
let failedCount = 0;

function assertEqual(actualValue, expectedValue, checkedMatter) {
	const [actualText, expectedText] = [JSON.stringify(actualValue), JSON.stringify(expectedValue)];
	if (actualText !== expectedText) {
		throw new Error(`${checkedMatter}: expected ${expectedText}, got ${actualText}`);
	}
}

function pause(pauseTime) {
	return new Promise((resolve) => setTimeout(resolve, pauseTime));
}

async function catchError(waitedPromise) {
	const outcome = await Promise.race([waitedPromise.then(() => "resolved", (caughtError) => caughtError), pause(500).then(() => "nothing")]);
	if (!(outcome instanceof Error)) {
		throw new Error(`a rejection was expected: ${outcome}`);
	}
	return outcome;
}

/** A transport on stand-in sockets, each kept in `sockets` with the frames it was given. */
function createTransport(transportOptions = {}) {
	const sockets = [];
	const events = [];
	const transport = new FrameTransport({
		url: "/api",
		...transportOptions,
		createSocket(socketUrl) {
			const socket = {
				socketUrl,
				sent: [],
				isClosed: false,
				send(messageText) {
					this.sent.push(JSON.parse(messageText));
				},
				close() {
					this.isClosed = true;
				},
				answer(command, argumentData = {}, sequence = this.sent.at(-1).sequence) {
					this.onmessage({ data: JSON.stringify({ sequence, command, arguments: argumentData }) });
				}
			};
			sockets.push(socket);
			return socket;
		}
	});
	for (const eventName of ["state", "session", "account", "notice"]) {
		transport.addEventListener(eventName, (transportEvent) => events.push([eventName, transportEvent.detail]));
	}
	return { transport, sockets, events };
}

/** The same, signed in. */
function createMember(transportOptions) {
	const created = createTransport(transportOptions);
	created.transport.open();
	created.sockets[0].onopen();
	created.sockets[0].answer("session-data", SESSION);
	created.events.length = 0;
	return created;
}

/** A service that wants the session in every request, takes texts alone, and does not say which request failed. */
const PLAIN_DIALECT = {
	writeRequest: ({ sequence, command, arguments: argumentData, session }) => JSON.stringify({ sequence, command, arguments: Object.fromEntries(Object.entries({ ...argumentData, session: session ?? "" }).map(([argumentName, argumentValue]) => [argumentName, String(argumentValue)])) }),
	readFrames(messageText, waitingSequences) {
		const readFrame = JSON.parse(messageText);
		return readFrame.command ? [readFrame]
			: (waitingSequences.length ? waitingSequences : [0]).map((sequence) => ({ sequence, command: "notify-error", arguments: readFrame }));
	}
};

const testCases = {
	async "the library is one file, and knows no element of a page"() {
		const libraryText = await (await fetch(libraryUrl)).text();
		assertEqual(["import", "export .* from", "document", "customElements"].filter((wordPattern) => new RegExp(`^[^/*]*\\b${wordPattern}\\b`, "m").test(libraryText)), [], "what it uses");
	},

	async "a service with a dialect of its own: sign-in, answer, notice and failure"() {
		const { transport, sockets, events } = createTransport({ dialect: PLAIN_DIALECT });
		const failPlainly = (detailText) => sockets[0].onmessage({ data: JSON.stringify({ message: "error", detail: detailText }) });
		transport.open();
		sockets[0].onopen();
		assertEqual(sockets[0].sent, [{ sequence: 1, command: "restore-session", arguments: { session: "" } }], "the first request");
		sockets[0].answer("account-expected", { message: "sign in" });
		const signedReply = transport.ask("login", { token: "ID" });
		sockets[0].answer("session-data", SESSION);
		assertEqual([(await signedReply).command, transport.state], ["session-data", "member"], "signed in");
		const firstReply = transport.ask("set-limit", { limit: 5 });
		assertEqual(sockets[0].sent.at(-1).arguments, { limit: "5", session: "TOKEN" }, "a request carries the session, and texts alone");
		events.length = 0;
		sockets[0].answer("notify-status", { device: "d1" }, 0);
		assertEqual(events, [["notice", { command: "notify-status", arguments: { device: "d1" } }]], "a notice");
		failPlainly("too low");
		const caughtError = await catchError(firstReply);
		assertEqual([caughtError.command, caughtError.detail, caughtError.isUnsent], ["set-limit", "too low", false], "the one that waits failed");
		const waitedReplies = [transport.ask("one"), transport.ask("two")].map(catchError);
		failPlainly("busy");
		assertEqual((await Promise.all(waitedReplies)).map(({ command, detail }) => [command, detail]), [["one", "busy"], ["two", "busy"]], "all that wait failed");
		events.length = 0;
		failPlainly("late");
		assertEqual([events, transport.state], [[["notice", { command: "notify-error", arguments: { message: "error", detail: "late" } }]], "member"], "a failure nobody waits for");
	},

	async "a dialect names only what differs, and may read several frames in one message or none"() {
		const { transport, sockets, events } = createMember({ dialect: { readFrames: (messageText) => [JSON.parse(messageText)].flat() } });
		const askedReplies = [transport.ask("one", { count: 1 }), transport.ask("two")];
		assertEqual(sockets[0].sent[1], { sequence: 2, command: "one", arguments: { count: 1 } }, "written as ever");
		sockets[0].onmessage({ data: "[]" });
		sockets[0].onmessage({ data: JSON.stringify([{ sequence: 2, command: "one-done", arguments: {} }, { sequence: 3, command: "two-done", arguments: {} }, { sequence: 0, command: "notify-status", arguments: {} }]) });
		assertEqual([(await Promise.all(askedReplies)).map((frameReply) => frameReply.command), events.length], [["one-done", "two-done"], 1], "both answers and the notice");
	},

	"the first frame restores the session, and its answer opens it"() {
		const { transport, sockets, events } = createTransport();
		transport.open();
		assertEqual(sockets[0].socketUrl, `${location.origin.replace("http", "ws")}/api`, "address");
		sockets[0].onopen();
		assertEqual(sockets[0].sent, [{ sequence: 1, command: "restore-session", arguments: { session: null } }], "sent");
		sockets[0].answer("session-data", SESSION);
		assertEqual(events, [["state", "connecting"], ["state", "member"], ["session", SESSION]], "events");
	},

	"with no session it is a guest, and can still ask"() {
		const { transport, sockets, events } = createTransport();
		transport.open();
		sockets[0].onopen();
		sockets[0].answer("account-expected", { providers: ["key"] });
		assertEqual(events.slice(1), [["state", "guest"], ["account", { providers: ["key"] }]], "events");
		transport.ask("sign-in-challenge").catch(() => {});
		assertEqual(sockets[0].sent.at(-1).command, "sign-in-challenge", "sent");
	},

	async "each answer goes to its own request, in any order"() {
		const { transport, sockets, events } = createMember();
		const [firstReply, secondReply] = [transport.ask("one"), transport.ask("two")];
		sockets[0].answer("two-done", {}, 3);
		sockets[0].answer("one-done", {}, 2);
		assertEqual([(await firstReply).command, (await secondReply).command], ["one-done", "two-done"], "replies");
		assertEqual(events, [], "events");
	},

	"a notification is no answer, and an answer nobody waits for is dropped"() {
		const { sockets, events } = createMember();
		sockets[0].answer("notify-status", { device: "s1" }, 0);
		sockets[0].answer("late", {}, 99);
		assertEqual(events, [["notice", { command: "notify-status", arguments: { device: "s1" } }]], "events");
	},

	async "an error rejects its request with the reason"() {
		const { transport, sockets } = createMember();
		const askedReply = transport.ask("leave-group");
		sockets[0].answer("notify-error", { message: "leave-group", detail: "the last owner stays" });
		const caughtError = await catchError(askedReply);
		assertEqual([caughtError instanceof FrameError, caughtError.command, caughtError.detail, caughtError.isUnsent], [true, "leave-group", "the last owner stays", false], "error");
		assertEqual(caughtError.fields, null, "no field is named");
		const otherReply = transport.ask("create-group");
		sockets[0].answer("notify-error", { message: "create-group", detail: "refused", fields: { name: "Taken already" } });
		assertEqual((await catchError(otherReply)).fields, { name: "Taken already" }, "the fields it names");
	},

	async "a request that meets an ended session fails, and the sign-in is asked for"() {
		const { transport, sockets, events } = createMember();
		const askedReply = transport.ask("create-group");
		sockets[0].answer("account-expected", { message: "sign in" });
		assertEqual((await catchError(askedReply)).detail, "sign in", "error");
		assertEqual(events.map(([eventName]) => eventName), ["state", "account"], "events");
	},

	async "nothing is sent later: a request with no connection fails at once"() {
		const { transport, sockets } = createTransport();
		transport.open();
		const caughtError = await catchError(transport.ask("execute-action"));
		assertEqual(caughtError.isUnsent, true, "isUnsent");
		sockets[0].onopen();
		sockets[0].answer("session-data", SESSION);
		assertEqual(sockets[0].sent.map((frame) => frame.command), ["restore-session"], "sent");
	},

	async "a lost connection fails what waits, says it may have happened, and is opened again"() {
		const { transport, sockets, events } = createMember();
		const askedReply = transport.ask("execute-action");
		sockets[0].onclose();
		assertEqual((await catchError(askedReply)).isUnsent, false, "isUnsent");
		assertEqual(events, [["state", "offline"]], "events");
		await pause(1100);
		assertEqual(sockets.length, 2, "sockets");
		sockets[1].onopen();
		assertEqual(sockets[1].sent.map((frame) => [frame.command, frame.arguments]), [["restore-session", { session: "TOKEN" }]], "sent");
	},

	async "open again connects at once, and never twice"() {
		const { transport, sockets } = createMember();
		sockets[0].onclose();
		transport.open();
		assertEqual(sockets.length, 2, "sockets at once");
		transport.open();
		assertEqual(sockets.length, 2, "sockets with a living one");
		await pause(1100);
		assertEqual(sockets.length, 2, "sockets after the time of the retry");
	},

	async "a restore that fails keeps the token and tries again"() {
		const { transport, sockets } = createMember();
		sockets[0].onclose();
		await pause(1100);
		sockets[1].onopen();
		sockets[1].answer("notify-error", { detail: "the rig could not answer" });
		await pause(2100);
		assertEqual([transport.state, sockets[1].isClosed, sockets.length], ["connecting", true, 3], "state");
		sockets[2].onopen();
		assertEqual(sockets[2].sent[0].arguments, { session: "TOKEN" }, "token");
	},

	async "a socket that never opens is given up, and only that one"() {
		const { transport, sockets } = createTransport({ connectTime: 100 });
		transport.open();
		await pause(150);
		assertEqual([transport.state, sockets[0].isClosed], ["offline", true], "state");
		transport.close();
		transport.open();
		transport.close();
		transport.open();
		sockets[2].onopen();
		await pause(150);
		assertEqual(sockets[2].isClosed, false, "the socket after one that was closed while it opened");
	},

	async "a request with no answer ends the connection"() {
		const { transport, sockets } = createMember({ replyTime: 100 });
		assertEqual((await catchError(transport.ask("try-manage"))).detail, "no answer", "error");
		assertEqual(sockets[0].isClosed, true, "closed");
	},

	async "closed stays closed"() {
		const { transport, sockets } = createMember();
		transport.close();
		dispatchEvent(new Event("online"));
		await pause(1100);
		assertEqual([transport.state, sockets.length], ["closed", 1], "state");
	},

	"a session that the application kept itself is the one that is restored"() {
		const { transport, sockets } = createTransport({ session: "KEPT" });
		transport.open();
		sockets[0].onopen();
		assertEqual(sockets[0].sent.map(({ command, arguments: argumentData }) => [command, argumentData.session]), [["restore-session", "KEPT"]], "sent");
		transport.close();
	},

	async "the network's return opens it at once, and its loss closes it"() {
		const { transport, sockets } = createMember();
		dispatchEvent(new Event("offline"));
		assertEqual([transport.state, sockets[0].isClosed], ["offline", true], "state");
		dispatchEvent(new Event("online"));
		assertEqual(sockets.length, 2, "sockets");
		await pause(1100);
		assertEqual(sockets.length, 2, "sockets, after the wait of the retry");
		transport.close();
	},

	async "the key: made once, and its private half does not leave"() {
		const storeName = `test-key-${crypto.randomUUID()}`;
		const generateKey = crypto.subtle.generateKey;
		try {
			// The other window begins first and has its key made last, after the first window stored one.
			let releaseOther;
			const otherWaits = new Promise((resolve) => {
				releaseOther = resolve;
			});
			const otherMaking = new Promise((resolve) => {
				crypto.subtle.generateKey = async (...keyOptions) => {
					crypto.subtle.generateKey = generateKey;
					resolve();
					await otherWaits;
					return crypto.subtle.generateKey(...keyOptions);
				};
			});
			const otherLoad = BrowserKey.load(storeName);
			await otherMaking;
			const firstKey = await BrowserKey.load(storeName);
			releaseOther();
			const otherKey = await otherLoad;
			assertEqual(otherKey.publicLine, firstKey.publicLine, "two windows at once");
			assertEqual((await BrowserKey.load(storeName)).publicLine, firstKey.publicLine, "loaded again");
			assertEqual(/^ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI/.test(firstKey.publicLine), true, "the public line");
			const database = await new Promise((resolve) => {
				const openRequest = indexedDB.open(storeName);
				openRequest.onsuccess = () => resolve(openRequest.result);
			});
			const keptPair = await new Promise((resolve) => {
				const readRequest = database.transaction("keys").objectStore("keys").get("own");
				readRequest.onsuccess = () => resolve(readRequest.result);
			});
			database.close();
			await catchError(crypto.subtle.exportKey("pkcs8", keptPair.privateKey));
		} finally {
			crypto.subtle.generateKey = generateKey;
			indexedDB.deleteDatabase(storeName);
		}
	},

	async "a passkey: made for this host, with the person verified, and known after a reload"() {
		const storeName = `test-passkey-${crypto.randomUUID()}`;
		const authenticator = createAuthenticator();
		try {
			assertEqual(await Passkey.load({ storeName, credentials: authenticator }), null, "with none made");
			const madeKey = await Passkey.create("ada", { storeName, credentials: authenticator });
			assertEqual(madeKey.publicLine.split(" ")[0], "sk-ecdsa-sha2-nistp256@openssh.com", "the type");
			const loadedKey = await Passkey.load({ storeName, credentials: authenticator });
			assertEqual(loadedKey.publicLine, madeKey.publicLine, "loaded again");
			const signatureText = atob(await loadedKey.sign("space", "text"));
			assertEqual([signatureText.startsWith("SSHSIG"), signatureText.includes("webauthn-sk-ecdsa-sha2-nistp256@openssh.com")], [true, true], "the signature");
			const [createOptions, getOptions] = authenticator.calls;
			assertEqual([createOptions.rp.id, getOptions.rpId], [location.hostname, location.hostname], "the host");
			assertEqual([createOptions.authenticatorSelection.userVerification, getOptions.userVerification], ["required", "required"], "the person");
		} finally {
			indexedDB.deleteDatabase(storeName);
		}
	},

	async "the proof signs the five known lines, and a challenge cannot add to them"() {
		const signedTexts = [];
		const standInKey = {
			fingerprint: async () => "SHA256:abc",
			sign: async (namespaceName, messageText) => signedTexts.push([namespaceName, messageText]) && "c2ln"
		};
		const challengeData = { session: "p1", nonce: "n1", rig: "rig.example" };
		const askedFrames = [];
		const standInTransport = {
			async ask(commandName, argumentData) {
				askedFrames.push([commandName, argumentData]);
				return { command: commandName, arguments: challengeData };
			}
		};
		await signInWithKey(standInTransport, standInKey);
		assertEqual(signedTexts, [["rig-client-auth", "rig-client-auth 1\np1\nn1\nSHA256:abc\nrig.example\n"]], "signed");
		assertEqual(askedFrames[1], ["sign-in-verify", { provider: "key", nonce: "n1", fingerprint: "SHA256:abc", signature: "c2ln" }], "sent");
		challengeData.nonce = "n1\nmore";
		await catchError(signInWithKey(standInTransport, standInKey));
		assertEqual(signedTexts.length, 1, "signed after a wrong challenge");
	}
};

for (const [caseName, caseBody] of Object.entries(testCases)) {
	const reportItem = document.createElement("li");
	try {
		await Promise.race([caseBody(), pause(10000).then(() => {
			throw new Error("not finished in 10 seconds");
		})]);
		reportItem.textContent = `PASS ${caseName}`;
	} catch (caughtError) {
		failedCount += 1;
		reportItem.textContent = `FAIL ${caseName}: ${caughtError.message}`;
	}
	testReport.append(reportItem);
}
document.title = `${failedCount === 0 ? "PASS" : "FAIL"} mpa261 transport tests`;
document.documentElement.dataset.testResult = failedCount === 0 ? "pass" : "fail";
