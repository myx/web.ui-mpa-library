// Stands in for the service of the example, inside the page. It speaks the frames of docs/service.md, "The frame". The code is always 1234.

const houseLamps = [{ id: "l1", place: "Hall", state: "on" }, { id: "l2", place: "Kitchen", state: "off" }];

// a real service keeps the session in a cookie that no script reads
const realFetch = globalThis.fetch;
globalThis.fetch = async (askedAddress, askedOptions) => {
	const keepTime = askedOptions?.headers?.["X-Portal-Keep"];
	if (!keepTime) { return realFetch(askedAddress, askedOptions); }
	keepTime === "none" ? sessionStorage.removeItem("stand-in-kept") : sessionStorage.setItem("stand-in-kept", "yes");
	return new Response("");
};

export function openStandIn() {
	const tell = (command, argumentData, sequence = 0) => setTimeout(() => socket.onmessage?.({ data: JSON.stringify({ sequence, command, arguments: argumentData }) }));
	const startSession = (sequence) => {
		tell("session-data", { session: "TOKEN", user: { account: "ada" }, lamps: houseLamps }, sequence);
		// somebody else in the house adds a lamp
		houseLamps.length === 2 && setTimeout(() => { houseLamps.push({ id: "l3", place: "Garden", state: "off" }); tell("notify-lamp-add", { lamp: houseLamps[2] }); }, 1500);
	};
	const commandAnswers = {
		"restore-session": (sequence, { session }) => session || sessionStorage.getItem("stand-in-kept") ? startSession(sequence) : tell("account-expected", { message: "sign in", providers: ["email"] }, sequence),
		"sign-in-challenge": (sequence) => tell("sign-in-challenge", { request: "r1" }, sequence),
		"sign-in-verify": (sequence, { code }) => code === "1234" ? startSession(sequence) : tell("notify-error", { detail: "refused" }, sequence),
		"invalidate-session": (sequence) => tell("account-expected", { message: "signed out", providers: ["email"] }, sequence),
		"lamp-add": (sequence, { place }) => {
			if (houseLamps.some((houseLamp) => houseLamp.place === place)) {
				tell("notify-error", { detail: "one lamp a place", fields: { place: "There is a lamp already." } }, sequence);
				return;
			}
			const newLamp = { id: `l${houseLamps.length + 1}`, place, state: "off" };
			houseLamps.push(newLamp);
			tell("notify-lamp-add", { lamp: newLamp });
			tell("command-done", { command: "lamp-add" }, sequence);
		}
	};
	const socket = {
		send(frameText) {
			const { sequence, command, arguments: argumentData } = JSON.parse(frameText);
			commandAnswers[command](sequence, argumentData);
		},
		close() {}
	};
	// a test takes the service away by this mark
	setTimeout(() => sessionStorage.getItem("stand-in-away") ? socket.onclose?.() : socket.onopen?.());
	return socket;
}
