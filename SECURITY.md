# Security, ethics & responsible use

nexhunt is a **Wi-Fi security testing tool**. It can deauthenticate clients, capture WPA handshakes, and test them against wordlists. Those are legitimate, valuable security-testing capabilities — and they're also capabilities the law takes seriously.

## Authorized use only

**Only use nexhunt on:**

- A network **you own**, or
- A network you have **explicit, ideally written, permission** to test (e.g. a client engagement, a lab, a CTF you're registered for).

**Do not use it on any other network.** Deauthenticating devices, capturing handshakes, or cracking passwords on networks you don't own or aren't authorized to test is **illegal in most jurisdictions** (in the US, potentially the Computer Fraud and Abuse Act; elsewhere, equivalent computer-misuse and interception laws). Penalties can include fines and imprisonment. "I was just learning" is not a legal defense.

Jamming/deauth also disrupts real people's connectivity and, depending on where you are, can violate radio regulations independently of any computer-crime law.

**You are solely responsible for how you use this software.** The authors provide it under the [MIT License](LICENSE), which includes no warranty and no liability (see the license text).

## Good practice for testing your own network

- Test at a time when disrupting your own Wi-Fi is fine.
- Keep captures (`/root/handshakes/`) private — a handshake plus a weak password is a real credential.
- Use it to *verify your own network is strong*: if nexhunt can't crack your handshake against a large wordlist, your password is doing its job. If it can, change your password to something long and random.
- Delete captures you no longer need.

## Reporting a vulnerability in nexhunt

If you find a security issue **in nexhunt itself** (not in a network you're testing) — for example, something that could harm a user's device or leak their data — please report it privately first:

- Open a GitHub **security advisory** on the repository (Security → Report a vulnerability), or
- Contact the maintainers privately before public disclosure.

Please **don't** open a public issue for a genuine vulnerability until there's been a chance to address it. For ordinary bugs and feature requests, a normal issue is perfect.

## Scope note

nexhunt targets classic **WPA/WPA2-PSK** handshake capture on 2.4 GHz. It is not a tool for attacking WPA3, enterprise (802.1X) networks, or infrastructure you don't control, and it isn't designed for mass or covert use.
