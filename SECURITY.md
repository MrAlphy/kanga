# Security

## Design

- **Local only.** The API binds to `127.0.0.1`. Requests with a non-loopback `Host` header are rejected (DNS rebinding) and state-changing requests from foreign origins are rejected (CSRF). The engine processes (llama.cpp, sd-server) also bind to loopback.
- **Vault.** Files are encrypted with AES-256-GCM using a random data key. The data key is wrapped with a key derived from your password via scrypt (N=2^15, r=8, p=1). The key lives in memory only while unlocked and is wiped on lock, auto-lock, quit and eject. There is no recovery mechanism by design.
- **API keys.** Keys for optional cloud services live in `data/keys.json`, encrypted by the vault when it is on. They are write-only from the UI - the API only ever returns `••••` plus the last four characters.
- **Agent.** The agent never types into password fields, is told never to enter payment or personal data or to buy, sign up, post or send, and may only open web addresses that appeared in search results, pages it read or your own message. Its browser profile stays on the drive.
- **Untrusted content.** Remote images in model answers are shown as links, not loaded, so a page or document cannot use them to track you.
- **Downloads.** Model and engine downloads are verified against the SHA-256 published by Hugging Face / GitHub before use.
- **No telemetry.** Kanga makes network requests only for downloads you start, Hugging Face search, the agent's web tools when you use the agent, stock footage when you enable it, and the cloud APIs you configure.
- **Host hygiene.** Temporary files, caches and the WebView profile are kept inside the drive's `data/` folder.

## Limits

- While the vault is unlocked, decrypted content is visible to anyone using that computer session.
- Model files are not encrypted (they are public data).
- A compromised host computer can read anything you open on it — encryption protects the drive at rest.

## Reporting

Please use GitHub's private vulnerability reporting (Security → Advisories) instead of public issues.
