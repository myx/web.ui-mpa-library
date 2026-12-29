// An authenticator in software, with the two calls of `navigator.credentials` a passkey needs. Its signatures are real, so a verifier accepts or refuses them as it would a device's.

function joinBytes(...partList) {
	return Uint8Array.from(partList.flatMap((partValue) => [...partValue]));
}

/** A number of a DER signature: shortest form, with a zero byte before a high first bit. */
function derNumber(numberBytes) {
	const firstAt = numberBytes.findIndex((byteValue) => byteValue !== 0);
	const shortBytes = numberBytes.slice(firstAt);
	const valueBytes = shortBytes[0] > 127 ? [0, ...shortBytes] : [...shortBytes];
	return [2, valueBytes.length, ...valueBytes];
}

/** `changes` puts one thing wrong: `host`, the host the reply is for, or `challenge`, the bytes it answers. */
export function createAuthenticator(changes = {}) {
	const credentialId = crypto.getRandomValues(new Uint8Array(16)).buffer;
	const calls = [];
	let keyPair = null;
	return {
		calls,
		changes,
		async create({ publicKey }) {
			calls.push(publicKey);
			keyPair = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, false, ["sign", "verify"]);
			const publicBytes = await crypto.subtle.exportKey("spki", keyPair.publicKey);
			return { rawId: credentialId, response: { getPublicKey: () => publicBytes } };
		},
		async get({ publicKey }) {
			calls.push(publicKey);
			const challengeText = btoa(String.fromCharCode(...(changes.challenge || publicKey.challenge)))
				.replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
			const clientData = new TextEncoder().encode(
				`{"type":"webauthn.get","challenge":"${challengeText}","origin":"${location.origin}","crossOrigin":false}`
			);
			const hostHash = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(changes.host || publicKey.rpId)));
			// The person is present and verified, and the key is one that is backed up, as phones make them.
			const authenticatorData = joinBytes(hostHash, [0x1d, 0, 0, 0, 0]);
			const clientHash = new Uint8Array(await crypto.subtle.digest("SHA-256", clientData));
			const rawSignature = new Uint8Array(await crypto.subtle.sign(
				{ name: "ECDSA", hash: "SHA-256" }, keyPair.privateKey, joinBytes(authenticatorData, clientHash)
			));
			const numberBytes = [...derNumber(rawSignature.slice(0, 32)), ...derNumber(rawSignature.slice(32))];
			return {
				rawId: credentialId,
				response: {
					authenticatorData: authenticatorData.buffer,
					clientDataJSON: clientData.buffer,
					signature: Uint8Array.of(0x30, numberBytes.length, ...numberBytes).buffer
				}
			};
		}
	};
}
