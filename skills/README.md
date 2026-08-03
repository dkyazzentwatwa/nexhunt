# Skills

Reusable Claude Code skills distilled from this project's work. Each is a folder
with a `SKILL.md` (the playbook, loaded when the skill triggers) plus a
`references/` folder of deeper docs (loaded on demand).

| Skill | What it's for |
|---|---|
| [`nexus5-security-app`](nexus5-security-app/SKILL.md) | Building professional Jetpack Compose + Material 3 apps that front a rooted-device / NetHunter / Kali-chroot backend over a JSON bridge. Theme, MVVM + pure reducer, the `su`/`chroot` bridge, safety gating, and on-device proof. |
| [`nexus5-nethunter`](nexus5-nethunter/SKILL.md) | Operating the Nexus 5 (hammerhead) NetHunter phones with a Nexmon BCM4339 radio: monitor mode, passive capture, shim-based injection, the chroot, Wi-Fi restore, and flashing from stock. |

Reference docs:
- `nexus5-security-app/references/patterns.md` — copy-ready backend/bridge/theme/reducer templates
- `nexus5-security-app/references/device-and-gotchas.md` — adb device-proof workflow + Compose/Kotlin compile-gotcha catalog
- `nexus5-nethunter/references/flashing-from-stock.md` — bone-stock → NetHunter flash + per-build Nexmon differences + old-Android-6 fixes
- `nexus5-nethunter/references/monitor-and-injection.md` — the deep radio matrix (channel-set per build, radiotap vs plain, gentle disassociate, shim injection staging)

## Where these live

These are the versioned copies. The same folders are also installed at
`~/.claude/skills/nexus5-security-app` and `~/.claude/skills/nexus5-nethunter`
so Claude Code auto-discovers them in **any** project (invoke with
`/nexus5-security-app` or `/nexus5-nethunter`). The two locations are kept in
sync by hand — edit here, then copy to `~/.claude/skills/`, or vice-versa.
