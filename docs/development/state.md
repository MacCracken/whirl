# whirl — Current State

> **⚠ NOT A LOG.** Live state with pointers — current truth only. Per-release history → [`../../CHANGELOG.md`](../../CHANGELOG.md). Milestone path → [`roadmap.md`](roadmap.md). Audits → [`../audit/`](../audit/).
>
> **Last refresh**: 2026-12-24 (0.8.0). Recent arc: 0.7.2 was whirl's first filed
> P(-1) audit ([`2026-11-09-audit.md`](../audit/2026-11-09-audit.md)): 23
> findings, all repaired, and `-r` mirrors into `./HOST[:PORT]/`. 0.8.0 moved the
> toolchain 6.7.18 → 6.7.24 and taar 0.6.2 → 0.10.0, and repaired the two
> symlink defects that audit left open in `-r`; on AGNOS a race remains (below).

---

## Snapshot

| Field | Value |
|---|---|
| Current version | **0.8.0** |
| Status | Working. `whirl [-X M] [-d DATA\|@file\|@-] [--data-binary D] [-H 'H: v'] [-A UA] [-i] [-I] [-f] [-r [-l N]] [-O\|-o FILE] [-C] [-L] [--retry N] http(s)://…`. HTTP/1.1 and HTTPS (certificate chain and hostname verified, fail-closed); redirects under `-L` with RFC 9110 method rules; `-C` resume with `Content-Range` checked; `-r` same-origin crawl mirrored under `./HOST[:PORT]/`, robots.txt per RFC 9309. Exit status 0 / 2 / 9 / 22, listed by `whirl -h`. |
| Module footprint | `src/{version,util,url,http,links,crawl,cli,transport,output,mirror,main}.cyr` (+ `test.cyr`): 12 files, ~2,750 lines. `crawl.cyr` is the pure half of `-r` (link resolution, path confinement, robots.txt parsing), reachable from the unit suite; `mirror.cyr` (0.7.2) is its I/O half. |
| Cyrius pin | **6.7.24**, as taar 0.10.0. |
| Deps | stdlib + **`[deps.taar]` 0.10.0** (default builds resolve `git`+`tag`; `path = "../taar"` is used only with `CYRIUS_LOCAL=1`) + the crypto/TLS libs (`chrono`/`ct`/`keccak`/`random`/`sigil`/`tls_native`/`tls`), all vendored by `cyrius lib sync`. `assert` and `bench` are `[test]` leaves (0.7.2). No stdlib `net`/`sandhi`. `cyrius.lock` (66 rows, taar commit-pinned, `cyrius 6.7.24` trailer; `--locked` passes) is the committed record; `lib/` is gitignored. |
| Limits | 1 MiB response buffer and request body (`WHIRL_RBUF_SZ`, `CLI_BODY_MAX`; exceeding either is a reported error). 10 redirect hops. `-r`: 64 fetches, 64 links per page, 256 robots.txt rules, 512 KiB robots.txt. 10 s connect / send / recv deadline; the AGNOS kernel ends a connect by itself after about 8 s. A name lookup gives up after 10 s against one silent nameserver, and never takes more than 20 s per nameserver (three at most), unless `options` in `resolv.conf` says otherwise. |
| Backends | **Linux**: raw-syscall TCP via taar; TLS through the `tls.cyr` facade. **AGNOS**: taar's sovereign `sock_*`#47-50, #109 / `udp_*`#51-54 / `getrandom`#45; HTTPS through `tls_native_*` directly (`_agnos_tls_native_connect`), with trust roots from `tls_native_set_ca_system`. The AGNOS dispatch is inline `#ifdef` in `transport.cyr` and `output.cyr`. |
| AGNOS validation | **End to end** (QEMU + KVM, agnos's `whirl-smoke.sh` from a throwaway tree): `--help`, HTTP and HTTPS (cert-verified) pass at 0.8.0 on agnos 1.58.2. By hand, the same binary: `-r` through a planted directory link and into a new directory (agnos 1.57.18, 1.58.0 and 1.58.2); `-C` on ext2 and ZFS (the same three) and on FAT32 and exFAT (1.58.2); and HTTPS with and without a readable clock, against a valid and an expired certificate (1.58.2). **Unit level**: `tests/agnos-probe.sh` runs `tests/agnos_probe.cyr` as `/bin/agnsh` (no keyboard) — trust store, verify good/bad, CA cost ≤ 16 KiB per connect (672 B measured), `-C` append (over 1 MiB, and on FAT), readlink#70 symlink detection, the mirror's refusal of links, and a reset told from a close: **30/30 at 0.8.0** on agnos 1.58.2, and 28/28 on 1.57.18 and 1.58.0, where the FAT part is one check, that `-C` starts over. On 1.57.17, below the floor, five fail. **Iron is still open.** |
| Tests | `tests/whirl.tcyr`: **139 assertions** (pure logic). `tests/behavior.py`: end to end against local test servers, gated in CI: **62 checks** standalone, **68** with `--baseline <older binary>`, whose version-tagged controls reproduce each defect first (skipped when the baseline already has the fix; 68 is with 0.7.2). `tests/agnos_probe.cyr`: 30 checks on a real kernel (manual). `benches/parse.bcyr`: 13 rows over the per-response CPU paths (`cyrius bench benches/`). |
| Family position | Third in the network-tools family (after yo and dig); third taar consumer, running on taar's `tcp` + `dns`; the candidate donor for taar's unwritten `tls` / `http` (roadmap C1). |
| Floors | **agnos ≥ 1.57.18** (the first to take a relative path in `mkdir`#9 and `readlink`#70, and to tell a reset from a close: on 1.57.17 `-r` makes no directory and writes through a directory link that is already there, and a body cut by a reset counts as whole). `-C` on FAT and exFAT resumes from 1.58.1; before that it fetches the whole file again, and those kernels take no file over 4096 bytes there · HTTPS needs a clock the kernel can read (`time_unix`#46 not 0) · **taar ≥ 0.10.0** (a reset is not a close on AGNOS) · **cyrius ≥ 6.7.22** (taar 0.10.0's own floor). |

## Carry-forward (dependent on other repos)

| Item | Blocked on | Owning repo |
|---|---|---|
| taar `tls` / `http` modules | the C1 decision: whether whirl's HTTP framing and TLS composition belong in a shared substrate | whirl + taar |
| Iron validation on archaemenid | a hardware run over the r8169 NIC, and a parity benchmark against `curl` | whirl + agnos |
| AGNOS: a link planted at a mirror directory between the check and the walk is followed (*Open defects*) | a directory open that honours `AO_NOFOLLOW` on ext2 as on ZFS (agnos issue `2026-12-24-kriya-a-directory-open-follows-a-link`, open at 1.58.2), and an open relative to it, which nobody has asked for yet | agnos |

## Needs testing — what has no executed coverage

Distinct from *Open defects*: nothing here is known to be broken. These paths
ship without having been run, or without a test that fails when they break.

| Gap | Status | What would close it |
|---|---|---|
| **Iron**: the whole tool on archaemenid | never run | roadmap A3 |
| **0.7.2 repairs without a dedicated test** | reviewed; every existing check passes | the chunk-size digit bound, stderr escaping, the 1xx skip, half header blocks under `-i`/`-I`, `Location` trimming, the crawl's case-insensitive host match and `?query` resolution, the deadline check, `Content-Length: 0` for an empty body. Roadmap 0.8.x |
| **`-C` resume end to end on AGNOS** | by hand only (0.8.0, all four filesystems) | the probe exercises `output_file_size` and `output_append`; no stored test resumes a download there |
| **aarch64** | emulated only | under qemu-user the unit suite (`cyrius test --aarch64`) and the behavioral suite pass, and planting x86_64's `O_NOFOLLOW` value fails the symlink checks as it should; CI builds it (0.7.2) and fails on any warning in `src/`. Never run on aarch64 hardware |
| **taar's DNS TC→TCP-53 fallback** on AGNOS | zero executed coverage | a truncated DNS reply; example.com never sets TC |
| **TLS failure modes on AGNOS** | one case stored | the probe refuses one self-signed chain; an expired certificate was refused by hand (0.8.0); wrong-host and truncated handshakes are covered on Linux only |
| **HTTPS over a stop, with an RSA-PSS certificate, or with no readable date** | by hand only (0.8.0) | the behavioral suite has no HTTPS server: whirl trusts the system's roots, so a test needs a mount namespace to put its own there |
| **The agnos probe and smoke in CI** | manual | they need QEMU, OVMF and sibling `agnos` / `gnoboot` checkouts. Deliberately manual: a step that always skips reads as coverage that does not exist |

> **The pattern worth keeping:** every AGNOS run after a stretch of compile-only
> checking has found something real — a complete response reported truncated,
> an `output_append` contract mismatch, a probe that could not build, a CA hook
> that had become the leak. Compile-verified is not verified.

## Open defects (confirmed, not yet fixed)

Current truth only. Each row says what is open, and why.

| Area | Defect |
|---|---|
| `-r` symlink race at a **directory** — **AGNOS only** | the file is opened with `AO_NOFOLLOW`, and a link already in place at a directory is refused (from agnos 1.57.18, the floor). But each directory is checked first and walked through afterwards (`_fs_open_tree`), so one swapped for a link in between is followed. Needs local write access to the mirror. agnos has no open relative to a directory, and on ext2 its directory open ignores `AO_NOFOLLOW` (on ZFS it honours it). Closed on Linux in 0.8.0 (a per-component `openat` walk) |

Behaviour that is bounded but not a defect (crawl caps without a flag, the 1 MiB
buffer, `-r` not following redirects, `--retry` not retrying HTTP 5xx) is
tracked in [`roadmap.md`](roadmap.md) § 0.8.x.

## Pointers

- [agnosticos shared-crates.md § whirl + network-tools family](https://github.com/MacCracken/agnosticos/blob/main/docs/development/planning/shared-crates.md)
- Siblings: [yo](https://github.com/MacCracken/yo) · [dig](https://github.com/MacCracken/dig) · [taar](https://github.com/MacCracken/taar)
