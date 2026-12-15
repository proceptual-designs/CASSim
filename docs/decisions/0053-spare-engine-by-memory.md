# 0053: The spare engine follows the device's memory, with a setting to override it

Status: accepted 2026-12-16 (Simon: "option 2 + 3"). Requirements: FR-EVAL-006, NFR-PERF-004, NFR-REL-002. Follows 0016 and 0027; closes the decision part of PLAN.md section 12, A6.

## Context

In the browser a device's engine runs in its own Pyodide worker, so Cancel can end it at once (0005, 0016). A spare worker, booted 3 s after the active one is ready (0027), makes the next calculation start at once after Cancel. It costs a whole Pyodide runtime, about 54 MB of wasm (0016), so each load boots three runtimes (Flet, the engine, the spare). On a phone that memory matters more than an instant restart: without a spare, Cancel still ends the busy worker at once, and the next calculation waits for a new engine to boot (2 to 4 s since 0027).

## Decision

1. **Automatic, by memory (the default).** The spare is kept when the browser reports at least 6 GB of memory (`SPARE_MEMORY_GB`) in `navigator.deviceMemory`, and not when it reports less. Chrome, Edge and Android report it, rounded to a power of two from 0.25 to 8 GB (so in practice the spare is kept at 8); Safari and Firefox report nothing. When nothing is reported, the spare is kept on a computer and not on a phone or tablet: the page's main pointer is a finger (`pointer: coarse`, which an iPad also reports, though its Safari says it is a Mac), or the page says it is Android or iOS.
2. **A setting overrides it.** At the bottom of CASSim's Settings dialog, **Spare engine**: Automatic (the default; it says what it chooses on this device, "Automatic (on here)"), On or Off, with one line: "A spare engine makes the next calculation start at once after Cancel, but uses more memory." It is kept per browser for every app (`cassim.spare_engine`). A change takes effect without a reload: Off ends the spare at once, On boots one as soon as the active engine is ready. On the desktop app, where the engine runs in the app's own process and there is no worker, the choice is greyed (SDD-15). Noether has it in its Settings dialog (and so in Handheld setup); Cauchy, which had no CASSim Settings, gets a Settings… item for it. Pseudocode and Scientific run no engine worker and do not show it.
3. **One policy for every app.** `cassim.app.spare_engine` holds the policy (`POLICY`) and the swap (`SpareEngine`, which `cassim.app.web.WorkerEngine` extends with the real worker); the shell tells the policy what the page reports and the saved choice. The memory reaches Python two ways: the Flet worker's own `navigator.deviceMemory` (Chrome exposes it in workers), and the page's `env` message (`memory`), which overrides it.

## Consequences

- A phone that reports 4 GB or less, or an iPhone or iPad, runs two runtimes instead of three. Cancel there restarts in the time an engine takes to boot; the Runner's existing path (reset replays the journals) is unchanged and tested without a spare.
- The Pixel 6 reports 8 GB, so Automatic keeps its spare. To measure the difference on it, choose Off in Settings and reload (or measure before and after the change: Off ends the spare at once).
- Still to do from A6: the start-up, memory and key-press timings on the phone, recorded in 0027.
