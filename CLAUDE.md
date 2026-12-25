# whirl — Claude Code Instructions

> **Core rule**: this file is **preferences, process, and procedures** — durable
> rules that change rarely. Volatile state (current version, module line counts,
> supported backends, test counts, dep-gap status, consumers) lives in
> [`docs/development/state.md`](docs/development/state.md). Do not inline state here.

## Project Identity

**whirl** — `curl` + `wget` unified into one verb. HTTP / HTTPS / file transfer. English-wordplay naming lane (curl + wget = whirl; *the packet whirls out, the response whirls back*).

- **Type**: Binary (CLI tool)
- **License**: GPL-3.0-only
- **Language**: Cyrius (toolchain pinned in `cyrius.cyml [package].cyrius`)
- **Version**: `VERSION` at the project root is the source of truth — do not inline the number here
- **Genesis repo**: [agnosticos](https://github.com/MacCracken/agnosticos)
- **Standards**: [First-Party Standards](https://github.com/MacCracken/agnosticos/blob/main/docs/development/first-party/first-party-standards.md) · [First-Party Documentation](https://github.com/MacCracken/agnosticos/blob/main/docs/development/first-party/first-party-documentation.md)
- **Shared crates**: [shared-crates.md](https://github.com/MacCracken/agnosticos/blob/main/docs/development/planning/shared-crates.md)

## Goal

Own the **HTTP/HTTPS transfer surface** in the AGNOS network-tools family: fetch a URL (GET → stdout or file), follow redirects, POST (`-d`), arbitrary methods (`-X`), recursive fetch (`-r`, the wget side) — one tool, combined curl+wget feature set, smart defaults. Cyrius-native, **no POSIX `socket()` on the AGNOS backend** — consumes the kernel's sovereign `sock_*` (#47-50, #109) + `getrandom` (#45) + UDP-53 (#51-54) primitives and `tls_native` for HTTPS, per the kernel-grows-for-native-workloads rule.

**Strategic position — third `taar` consumer.** After `yo` (ICMP) and `dig` (DNS), whirl is the consumer that adds `taar`'s `tcp` / `tls` / `http` modules. whirl runs on taar's ipv4, socket and dns modules (tag in `cyrius.cyml`) and drove the growth of the last two; the `tls` / `http` modules remain unwritten.

## Conventions

- **Per-backend sovereignty**: unlike yo / dig there is **no `src/platform.cyr` split** — the dispatch is inline `#ifdef CYRIUS_TARGET_AGNOS` in `src/transport.cyr` and `src/output.cyr`. Sovereign syscalls on AGNOS, POSIX-via-taar on Linux.
- **No POSIX `socket()` on the AGNOS backend** — the v1.0 gate enforces this.
- **`tls_native` is transport-agnostic**: on agnos wire `tls_native_set_transport(read, write, now)` over taar's `taar_tcp_recv` / `taar_tcp_send`, with `now` = 0. That keeps its default clock, `time_unix`#46: the date is what certificate validity is checked against, and `uptime_ms`#40 is only the time since boot. On Linux its default transport reads and writes the socket.
- **CI/Release toolchain install MUST use the upstream `install.sh`** (reads the `cyrius.cyml [package].cyrius` pin) — never a hand-rolled curl+cp, which fails the `cyrius deps` pin-check (it lays files in a flat `~/.cyrius/lib` instead of `~/.cyrius/versions/<v>/`). patra is the reference.
- **Entry/exit idiom**: `var r = main(); syscall(SYS_EXIT, r);` at top level (same as dig).

## Current State

> Volatile state lives in [`docs/development/state.md`](docs/development/state.md) —
> current version, surface area, in-flight work, consumers, dep gaps.

## DO NOT

- Do not commit or push — the user handles all git operations.
- Do not add POSIX `socket()` to the AGNOS backend.
- Do not bump the `cyrius.cyml` pin to chase drift — it is held on a known-working version.
