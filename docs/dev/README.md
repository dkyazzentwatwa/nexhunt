# Developer notes

These are the internal working documents from nexhunt's development — kept for transparency and for anyone who wants the full reasoning behind the design. They are **not** user documentation (see the [main docs](../) for that).

| File | What it is |
|---|---|
| [design.md](design.md) | The approved design spec: problem, goals, architecture, module breakdown, data flow, safety, testing. |
| [plan.md](plan.md) | The task-by-task implementation plan (TDD steps with real code) used to build the tool. |
| [session-findings.md](session-findings.md) | The blow-by-blow research log: every discovery about this device — disk cleanup, the chroot swap, Nexmon monitor mode, the osdep/SIOCSIWMODE wall, the injection proof, the launcher trap, the `svc`-in-chroot finding, and more. |

If you're trying to understand *why* nexhunt is built the way it is, `session-findings.md` is the most interesting read — it captures the dead ends as well as the working paths.
