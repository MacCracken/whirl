# Changelog

All notable changes to whirl are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/); versions are [SemVer](https://semver.org/).

## [Unreleased]

## [0.8.0] - 2026-12-25

**cyrius 6.7.24 and taar 0.10.0, and the two known symlink defects of `-r` repaired, except for a
race that remains on AGNOS.** A crawl now refuses a symlink at every directory of the path it
writes, not only at the file, and on AGNOS the kernel itself refuses one at the file. It is a minor
release because some answers change on purpose: they are listed under *Changed (user-visible)*.
"0.7.2" below is the release as published (cyrius 6.7.18, taar 0.6.2).

### Security

- **`-r` no longer writes through a symlinked directory.** 0.6.8 made the open of the *file* refuse a
  link, which says nothing about the directories above it. A link planted in the mirror, or in
  place of the `HOST[:PORT]` directory itself, sent every page below it to wherever it pointed, and
  the crawl exited 0. On Linux each directory is now opened from the one above it with
  `O_NOFOLLOW`, and the file from the last of them, so there is no moment between a check and a use.
  A page that would go through a link is skipped with "unwritable path (or a symlink in the way)",
  and the crawl exits 9.
- **AGNOS: the open of the file refuses a link by itself**, through the kernel's `AO_NOFOLLOW`. whirl
  used to ask `readlink` first and open afterwards, which left time to plant the link in between.
- **The AGNOS floor is now 1.57.18.** Only from that release on does the kernel take a relative path
  in `mkdir` and `readlink`, and the mirror's paths are relative. On 1.57.17 `-r` cannot make a
  directory (0.7.2 could not either), and it still writes through a directory link that is already
  there, because it cannot see it.
- **What is left on AGNOS**: the directories are checked and then walked through, so a link planted at
  a directory between the two is still followed. agnos has no open relative to a directory, and on
  ext2 its directory open does not honour `AO_NOFOLLOW` (an open agnos issue; on ZFS it does). A
  link that is already there is refused.
- **AGNOS: HTTPS is refused while the machine has no date** (cyrius 6.7.22). When the kernel could not
  read the clock, 0.7.2 left out the dates of a certificate, and an expired one passed. Every HTTPS
  request now ends with "TLS failed" and exit 9 until the clock can be read.
- **A DNS answer counts only for the name that was asked**, or for the end of its CNAME chain (taar
  0.8.1). 0.7.2 took the first address in the reply, whatever name it stood under, and connected
  to it.

### Changed (user-visible)

- **A `HOST[:PORT]` directory, or one below it, that you made a symlink on purpose is refused as
  well.** whirl cannot tell it from a planted one. Run the crawl from the directory you want the
  mirror in, or bind-mount it.
- **A plain-HTTP upload that the server cuts off exits 9 with "connection failed while sending"**
  (taar 0.9.0). Writing to a connection the server had closed ended whirl with SIGPIPE: no message,
  and status 141 in a shell.
- **AGNOS: an upload to a server that has stopped reading fails with that message** once nothing has
  moved for whirl's 10 s (taar 0.7.0). 0.7.2 was still waiting after three minutes, when the test
  was stopped.
- **AGNOS: a body without a length that is cut by a connection reset is reported as incomplete**, as on
  Linux. taar's AGNOS backend answered a reset like a clean close, so 0.7.2 took the part that had
  arrived for the whole body (taar 0.10.0). This too needs agnos 1.57.18.
- **AGNOS: `-C` writes at the end of the file.** It read the whole file, truncated it, and wrote it back
  with the new bytes added. So it refused a file over 1 MiB, and a write that failed could lose what
  was already there.
- **AGNOS: `-C` resumes on FAT and exFAT**, where it always fetched the whole file again, because the
  kernel's `stat` fails there. The size now comes from a seek. That needs agnos 1.58.1; on an older
  kernel `-C` still starts over on those two, where the kernel takes no file over 4096 bytes anyway
  ("write failed", exit 9).
- **A name lookup asks more than one server** (taar 0.8.0). When a nameserver in `resolv.conf` fails or
  stays silent, the next is asked, up to three; 0.7.2 gave up after the first. `options timeout:`
  and `attempts:` are honoured, and the default is two attempts of 5 s. So with one silent server and
  no options, whirl gives up after 10 s and no longer after 5; with `timeout:1 attempts:1` it takes
  1 s. On AGNOS the resolver from the DHCP lease comes before the file, and is then the only one asked.
- **Linux: with no nameserver configured at all, 127.0.0.1 is asked and no longer 8.8.8.8** (taar 0.8.2).
  A system without a resolver gets "could not resolve host" instead of an answer from a public one.
  AGNOS, which runs no resolver of its own, still falls back to 8.8.8.8.
- **An IPv4 address with a leading zero, such as `010.0.0.1`, is no longer taken as an address** (taar
  0.8.2). Some programs read `010` as octal 8, and whirl read it as 10. In a URL it is now looked up as
  a host name. The resolver decides what comes of that: systemd-resolved answers with the decimal
  reading, and one that knows no such name gives "could not resolve host". On a `nameserver` line of
  `resolv.conf` it makes that server unusable: the next one is asked, and if there is none, every
  lookup fails.
- **An HTTPS fetch takes less time**, and how much depends on the server's certificate. For a small page
  from a server on the same x86_64 machine over TLS 1.3 (the fastest of 20 runs each, taken in turn): 40 ms
  in place of 961 ms with an ECDSA P-256 certificate, 17 ms in place of 33 ms with an RSA-2048 one. The gain
  comes with the new toolchain, not from whirl's own code.

### Fixed

- **A resolver that returns the name in other letter case works** (taar 0.8.2). Every lookup through one
  failed.
- **Stopping and continuing whirl (Ctrl-Z, then `fg`) no longer ends the transfer.** On Linux a stop
  interrupts the network call in progress, and whirl took that for a failure wherever it came: in a
  connect, an upload, a download or a name lookup. The call is now made again. whirl does that for
  plain HTTP, the stdlib for HTTPS (cyrius 6.7.19) and taar for the lookup (0.8.0).
- **A server certificate signed with RSA-PSS is accepted** when its chain is valid (cyrius 6.7.19). It
  was refused with "TLS failed".

### Changed (toolchain and dependencies)

- **cyrius 6.7.18 → 6.7.24.** The images are less than half the size: x86_64 1,056,272 → 474,624
  bytes, AGNOS 1,037,200 → 461,240. Almost all of it is the compiler, which now removes dead code
  and the text only that code used; the roughly 300 KB of Unicode tables that state.md
  recorded are gone with it. The aarch64 image is 2,596,160 → 1,388,000 bytes. The compiler does not
  compact aarch64 images yet; of that saving, about 390 KB comes from the next entry.
- **`bayan`, `vec` and `str` are no longer declared in `[deps]`.** whirl calls none of them. `bayan` was
  there because `sigil` included it, which it stopped doing in 3.14.0.
- **taar 0.6.2 → 0.10.0**, and `taar_tcp_close` in place of the deprecated `taar_sock_close`. What it
  changes for whirl's users is listed above.
- whirl's own `O_NOFOLLOW` constants are gone. The stdlib has carried the right value for each
  architecture since cyrius 6.6.4.
- **CI and release download the toolchain installer before running it.** Piped into `sh`, a failed
  download ran an empty script, and the job only stopped later at `cyrius: not found`.

### Tests

- `tests/behavior.py`: 49 → 62 checks, 68 with `--baseline`. The three new sections cover the
  symlinked directories, a server that hangs up, and a transfer that is stopped and continued. Against
  the 0.7.2 binary they reproduce the two directory defects, the SIGPIPE, and a connect, an upload and
  a download given up after a stop. All 62 pass on x86_64, and on aarch64 under
  `qemu-aarch64`. Planting x86_64's `O_NOFOLLOW` value in the aarch64 build fails five of them.
- `tests/agnos_probe.cyr`: 14 → 30 checks on a real kernel (agnos 1.58.2 in QEMU). New: the mirror's
  writes against planted links (to a file, to nothing, to a directory), with a control that an
  ordinary write does follow one; a body cut by a reset beside one that ends normally; an append to a
  file over 1 MiB, in place of the two checks that such an append is refused; and an append on a FAT
  partition. All pass on 1.57.18 and 1.58.0 too, where the FAT part is one check, that `-C` starts
  over: 28. On 1.57.17 five fail.
- The AGNOS binary was also run by hand in QEMU: `-C` on ext2, ZFS, FAT32 and exFAT, `-r` through a
  planted directory link and into a new directory, and HTTPS with the clock readable and not, against a
  valid and an expired certificate.
- The suite has no HTTPS server. On Linux the stop during an HTTPS download and the RSA-PSS certificate
  were run by hand, on 0.7.2 and on this release.
- Unit suite unchanged: 139 assertions, on x86_64 and on aarch64 under `qemu-aarch64`.

## [0.7.2] - 2026-11-09

**A P(-1) audit of everything whirl ships: 23 findings (1 high, 10 medium, 8 low, 4 info),
all repaired.** The report, with method, evidence and the deferred items, is
[`docs/audit/2026-11-09-audit.md`](docs/audit/2026-11-09-audit.md). Two independent reviews ran
alongside the line-by-line one, and each confirmed its findings against a built binary before any
repair. Several behaviours change; they are listed first.

### Changed (user-visible)

- **`-r` mirrors into `./HOST[:PORT]/`, as wget does, and refuses hidden paths.** Before, it wrote
  straight into the cwd, so a crawled page could overwrite any file its links named there:
  `./Makefile`, `./.bashrc`, `./.ssh/authorized_keys`, `./.git/config`. Run from `$HOME` or a
  source tree, that is a path to code execution (audit A, **high**). A path segment that begins
  with `.` is now refused anywhere in the URL path. That covers `..` as before, and also `.git`,
  `.ssh` and `.well-known`.
- **`-r` exits 9** when the start URL fails, anything fails during the crawl, or nothing is saved.
  It always exited 0. A redirect inside a crawl is reported and skipped, but does not count as a
  failure.
- **robots.txt follows RFC 9309** (audit M). A 5xx, or no answer at all, means the site is
  disallowed, so the crawl stops with exit 9. Before, every failure meant "no rules". Grouping
  follows the RFC, and a `whirl` group takes precedence over `*`. Comments, tabs and trailing
  whitespace are handled, `*` and `$` wildcards work, the body is decoded, up to five redirects are
  followed, and up to 512 KiB is read.
- **Redirects keep the method the RFC says to keep** (audit I). 307 and 308 keep the method and
  body. 303 becomes GET, except for HEAD. 301 and 302 turn only a POST into GET. Before, every
  redirect became a bodyless GET, and `-I -L` sent a GET on the second hop.
- **`-L` that cannot finish is a failure.** Running out of hops ("too many redirects (10)") or
  reaching a `Location` it cannot follow exits 9. Before, the 3xx stub was written out with exit 0
  and "(use -L to follow)".
- **`--retry` no longer retries a TLS failure, or resends a POST once it was sent** (audit H). A
  failed certificate fails the same way every time. A consumed POST was sent four times under
  `--retry 3`. Retried: failures before the request went out, and an empty response to an
  idempotent method.
- **`-C` checks the 206 before appending** (audit C). The `Content-Range` must start at the file's
  end. A chunked 206 is decoded, and a short one is refused, leaving the file untouched. Before,
  all three were appended with exit 0. A 416 whose stated length differs from the local file is
  now an error, not "already complete". Range is sent on every redirect hop.
- **`-d @-` takes up to 1 MiB, as `@file` does, and refuses more** (audit D). It stopped at
  256 KiB without a word and sent the truncated body.
- **Write failures to stdout exit 9** (audit E): `whirl URL > /dev/full` exited 0.
- **Error messages name the cause**: `could not resolve host <name>`, `TLS failed (handshake or
  certificate verification)`, or `empty response`. Before, every one read "connection failed".
- **`#fragment` stays client-side** (RFC 9110 §7.1). It was sent in the request line, and `-r`
  saved `p.html#a` and `p.html#b` as two files.
- `-r` sends the `-H` headers, which is safe because every crawl request stays same-origin, and
  applies `--retry`.
- `whirl -h` lists the exit codes.

### Security and robustness (no behaviour change intended)

- **Chunk-size overflow** (audit B, medium). A chunk size of 16 or more hex digits wrapped i64
  negative. The completeness walk, which runs after every recv, then moved its cursor backwards. Any
  server could cause an endless loop at 100% CPU or a SIGSEGV. One bounded parser now serves both
  walkers: at most 15 digits, a chunk larger than the bytes present means "not yet", and the
  cursor only moves forward.
- **Server-controlled text on stderr is escaped** (audit N): `Location` values and crawled URLs.
  C0 controls and DEL print as `?`, the rule dig and cmdit use.
- **The crawl cap counts fetches** (audit G). Links are filtered and de-duplicated before they are
  queued. The cap counted queue entries, so one run reported "crawl cap reached (64 resources)"
  after saving 5 files.
- **Memory** (audit K). One 1 MiB decode buffer now serves the whole run. Before, `-r` allocated
  a fresh one for every chunked page on an allocator that never frees: 68.5 MB for 61 pages.
  `links_path_normalize` sizes its table from the path instead of 2 KiB per call, and the
  receive buffer is no longer allocated for `-r`, which has its own.
- **The completeness check is incremental** (audit L). It rescanned from offset 0 after every
  recv, which is quadratic when a server sends small pieces: 40,000 one-byte chunks cost 5.9 s
  of CPU.
- **Interim 1xx responses are skipped** (103 Early Hints was taken as the final response). A 204
  or 304 without a length completes at its headers instead of waiting out the 10 s deadline
  (audit P).
- **A half header block is truncation** (audit O). `-i` and `-I` wrote one and exited 0.
- URL parsing (audit Q):
  - the scheme is case-insensitive, so `HTTPS://` in a `Location` is followed;
  - the authority ends at `/`, `?` or `#`, so `http://h?x` no longer has the host `h?x`;
  - a `?query`-only link resolves against the page, not its directory.
- Smaller fixes (audit R, S, T):
  - trailing whitespace in `Location` is trimmed; it stopped the redirect;
  - the crawl compares hosts case-insensitively;
  - a socket that will not take the 10 s deadline is refused;
  - `-d ''` sends `Content-Length: 0`.
- The `-C` append and stdout writes loop over short writes.

### Refactor and dependencies

- **`src/mirror.cyr`** now holds the crawl's I/O half (fetch loop, robots.txt load, writes),
  moved out of `main.cyr`. `crawl.cyr` stays pure.
- **One copy of each shared path**: body decode (`http_decode_body`), the plain-or-TLS dispatch
  (`transport_fetch_url`), the case-insensitive matcher (`util_match_ci`), and the retry policy
  (`transport_fetch_retry`). Each existed two or three times. The two copies of the body decode
  that were missing it (the 206 append and robots.txt) are where audit findings C and M came
  from.
- **Named limits** replace magic numbers: `WHIRL_MAX_HOPS`, `MIRROR_MAX`,
  `MIRROR_LINKS_MAX`, `ROBOTS_*`, `TRANSPORT_TIMEOUT_MS`, `TRANSPORT_RETRY_BACKOFF_MS`,
  `CLI_BODY_MAX`.
- **`cyrius.cyml`**: `flags` (never called) was removed. `dynlib` and `fdlopen` were removed too:
  `tls.cyr` has included them itself since cyrius 6.6.9. `assert` and `bench` moved to a
  `[test]` section, so the shipping build no longer names them. The binary is 1,184 B smaller
  for it. A plain `cyrius build` of a `.tcyr` now lacks `assert`; use `cyrius test`, which CI
  already does.
- **CI builds aarch64** and fails on any warning in `src/`. A wrong per-arch `O_NOFOLLOW` now
  draws one, and before this step nothing in CI would have seen it.
- **Comments the code had outgrown** were corrected. "HTTPS … next bite" and "flat file" were
  still there. One claimed the TLS dispatch keyed on a global, when it keys on each ctx. One said
  O_NOFOLLOW was "out of scope", though `fs_write_no_follow` does it. The usage strings listed
  only a few flags. The README claimed binary/text auto-detection and redirect-following by
  default (neither exists) and taar `tls` / `http` modules (unwritten).

### Tests

- **`tests/behavior.py`: 26 → 49 checks**, 57 with a 0.7.1 baseline. Seven new groups ([16]–[22])
  cover the mirror directory and hidden paths, the crawl exit status and de-duplication, the
  stdin body cap, the `-C` 206 checks, redirect methods and the hop limit, robots.txt groups and
  failures, a sent POST under `--retry`, a 204 without a length, the fragment, and a stdout write
  failure. Each new check has a control that reproduces the defect on 0.7.1. Checks [6], [9] and
  [13] now read from, and plant into, the per-host directory. Without that change, [13] would have
  passed trivially and stopped exercising `O_NOFOLLOW`. The aarch64 negative control shows it
  still does.
- **`benches/parse.bcyr`** is new: thirteen rows over the per-response CPU paths, with a baseline
  taken before any repair. Two rows model the read loop, one completeness call per arriving
  chunk over 4096 chunks. The 0.7.2 incremental check takes ~141 µs; the pre-0.7.2 shape takes
  ~194 ms. Single-call rows moved by tens to hundreds of nanoseconds, the cost of the bounds and
  the RFC robots.txt handling (table in the audit report).

### Verified

- `cyrius audit` passes. `cyrius test` is 139/139 on x86_64 and on aarch64. `behavior.py` is
  49/49 standalone, 57/57 against 0.7.1, and 49/49 for the aarch64 build under qemu-user. The
  `O_NOFOLLOW` negative control fails exactly check [13].
- **AGNOS on a real kernel (QEMU + KVM).** The probe passes 14/14. agnos's `whirl-smoke.sh`, run
  from a throwaway tree, passes `--help`, HTTP and HTTPS. An added step ran `-r` on AGNOS for the
  first time, and it saved `example.com/index.html` under the per-host directory.
- **Memory:** peak RSS for a 61-page chunked crawl fell from 67,772 KB to 11,480 KB.
- **Live:** example.com over HTTP and HTTPS is byte-identical to 0.7.1, and
  `-L https://github.com` completes. A blackholed host fails in 10.2 s, and an unknown host
  reports `could not resolve host`. A local self-signed server is refused in 16 ms under
  `--retry 3`, so there was no retry.
- A CI-faithful build (tracked and new files only, no `lib/`, no siblings) wrote an identical
  lock and sha256-identical host and agnos binaries.

### Binary size

| | 0.7.1 | 0.7.2 |
|---|---|---|
| host `CYRIUS_DCE=1` | 1,044,064 B | 1,056,272 B (+12,208) |
| `--agnos` `CYRIUS_DCE=1` | 1,029,104 B | 1,037,200 B (+8,096) |
| `--aarch64` (no compaction) | 2,596,248 B | 2,596,160 B (−88) |

The growth is the new code: `mirror.cyr`'s checks, the RFC 9309 parser, redirect and resume
validation, and the incremental completeness state. It is net of the 1,184 B saved by dropping
the unused stdlib leaves.
- Not every repair has a test that fails without it. The audit report lists the gaps, and the
  roadmap carries them into 0.8.x.

## [0.7.1] - 2026-11-09

**Toolchain `6.7.9` → `6.7.18` and taar `0.6.0` → `0.6.2`, the latest of each, which puts whirl
back in line with yo, dig and taar. `cyrius audit` now passes, and `_agnos_ca_hook` is
retired.** The 7 lint warnings and all 55 undocumented public fns are fixed. `tests/agnos-probe.sh` could not run at all from 0.6.14 to 0.7.0. With it fixed, AGNOS passes on a real kernel again. That run showed the AGNOS trust-store hook had become the costly path, so it was replaced by the stdlib's `tls_native_set_ca_system`. That is the one logic change, and it is AGNOS-only: the Linux binary is byte-identical without it. Two Linux-visible behaviours change, both from taar 0.6.2.

### Changed (AGNOS): `_agnos_ca_hook` retired, trust roots from `tls_native_set_ca_system`

The hook was kept so whirl would *not* leak memory on every connect. By 0.7.1 it was the thing
leaking.

- **History.**
  - 0.6.2: written to work around `set_ca_system` opening the CA bundle with the Linux
    `sys_open` ABI on agnos. cyrius fixed that in v6.2.23.
  - 0.6.8: kept as a cache, because `set_ca_system` re-read 1 MiB per call and this allocator
    never frees. Measured at 0.6.11 (cyrius 6.5.35) as 1 MiB leaked per connect.
  - cyrius v6.5.36 made `set_ca_system` read the bundle once per process. 6.6.13 made it share
    one parsed root set across every ctx.
  - The hook still handed its cached bytes to `tls_native_set_ca_bundle`, which parses the
    whole bundle into each ctx.
- **Measured on a real kernel (QEMU + KVM, cyrius 6.7.18):** the hook cost **272,720 B** of
  no-free heap per TLS connect; `set_ca_system` costs **656 B**. That is ~17 MiB over a
  64-resource HTTPS crawl.
- **The change** (`src/transport.cyr`):
  - `_agnos_tls_native_connect` now calls `_agnos_ca_install(nctx)`, which is
    `tls_native_set_ca_system`. It searches the same four bundle paths in the same order the
    hook did.
  - If no bundle is readable, the connect now stops *before* any network I/O. The hook ignored a
    failed load and handshook anyway. That was still fail-closed (with no roots, the verifier
    returns `TLS_ERR_CERT_INVALID`), but the failure was hidden.
  - `_agnos_ca_load`, `_agnos_ca_hook` and their three globals are gone.
  - The Linux binary is byte-identical. The agnos image is +4,072 B, because the stdlib's
    shared-root-set code is now reachable there.
- **Probe reworked** (`tests/agnos_probe.cyr`). The B3-era checks compared the hook with
  `set_ca_system`. They now pin the behaviour whirl relies on:
  - `ca-load`: `_agnos_ca_install` finds a bundle.
  - `ca-shared`: a second ctx gets the same parsed root set.
  - `verify-good` / `verify-bad`: whirl's own `_agnos_tls_native_connect` verifies
    example.com's chain and refuses the harness's self-signed server. Before, this went through
    a probe-local re-implementation of the handshake.
  - `ca-cost-bounded`: 8 rounds of new ctx + `_agnos_ca_install` + close cost ≤ 16 KiB per
    connect.
- **Negative control:** a scratch copy with the hook's per-ctx `set_ca_bundle` put back into
  `_agnos_ca_install` fails exactly `ca-shared` and `ca-cost-bounded`, at 272,720 B per
  connect. Its verify checks still pass, as they should: the hook was correct, only costly.
  The control's first QEMU attempt stopped at the UEFI boot menu without booting the image,
  an environment flake, not a probe result. The re-run booted normally.

### Changed (user-visible, from taar 0.6.2)

- **A connect to an unreachable host now fails after about 10 s, not about 127 s.**
  `taar_tcp_set_timeout_ms` now sets `SO_SNDTIMEO` as well as `SO_RCVTIMEO`. whirl's existing
  10 s timeout therefore bounds the connect and the send too, where before it bounded only the
  recv. Measured against 192.0.2.1 (TEST-NET-1, which drops SYNs here): 0.7.1 exits 9 after
  **10.2 s**. 0.7.0 was still waiting when the harness killed it at 45 s, and the kernel's SYN
  retries alone run about 127 s. A send that writes nothing now returns `_TAAR_ERR_TIMEOUT`.
  `_transport_send_all`'s `w < 0` already maps that to `TRANSPORT_ERR_SEND`, so no whirl
  change was needed.
- **A resolv.conf that names only resolvers taar cannot use now fails the request.** Such a
  file lists, for example, only an IPv6 resolver or `0.0.0.0`. Before, every lookup quietly
  went to 8.8.8.8 instead, bypassing the host's chosen resolver. To check, a mount namespace
  bound a resolv.conf holding only `nameserver ::1`. 0.7.0 still answered, via 8.8.8.8, while
  0.7.1 exits 9. A missing resolv.conf, or one naming no nameserver, still falls back. This
  machine's `127.0.0.53` is unaffected. The error still reads `whirl: connection failed` (see
  *Still open*).
- Also from 0.6.2, and invisible to whirl's calls: only class-IN A records are taken as
  addresses, CRLF resolv.conf files parse, and on AGNOS UDP replies from anyone but the
  nameserver are dropped.

### Fixed: `cyrius audit` passes (it exited 1 on every earlier pin)

- **7 lint warnings → 0.** All seven were lines over 120 columns in `tests/`. Six were
  `assert_eq` calls in `tests/whirl.tcyr`, wrapped by moving the message argument to its own
  line. One was a `p_info` string in `tests/agnos_probe.cyr`, split into two `p_out` calls
  that emit the same bytes. CI's lint gate covers only `src/*.cyr`, which was already clean.
- **55 undocumented public fns → 0.** In `src/`: the 17 `cli_*` accessors, `url_new` and the
  four `url_*` field readers, `http_set_user_agent`, `http_set_no_body`, `links_found`,
  `transport_incomplete`, and both `main`s. `whirl`'s `main` now lists its exit codes:
  0, 2 usage or bad input, 9 transfer, response or write failure, 22 under `-f`. In `tests/`:
  17 test groups in `whirl.tcyr` and 10 helpers and probes in `agnos_probe.cyr`. Each comment
  was written against the function's body, not its name.
- **Comments that were wrong, fixed in passing.**
  - `probe_symlink`'s header still said AGNOS "cannot answer" and returns 0 by construction.
    B1 closed that at 0.6.12, and the function body already says so.
  - In `tests/whirl.tcyr`, the `# === HTTP ===` banner sat above `test_url_filename`, a URL
    test.
  - `src/output.cyr` said the stdlib does not export `O_NOFOLLOW`. That was true at 0.6.13
    (cyrius 6.5.35), but `lib/syscalls_{x86_64,aarch64}_linux.cyr` have exported it per arch
    since **6.6.4**, with the same values whirl defines. whirl keeps its own definitions, and
    the comment now says why. It also records a new safety net: at 6.7.18 a value that
    disagrees with the stdlib draws a build warning (`duplicate symbol 'O_NOFOLLOW' redefined
    with conflicting value`). That was checked by planting 131072 in the aarch64 arm. CI builds
    no aarch64 image, so the warning only appears locally.
- `cyrius audit` now reports `format clean`, `lint clean`, `docs complete`, the tests passing
  and the bench skipped, and exits **0**.
- **`tests/agnos-probe.sh` could not run since 0.6.14.** Its build guard grepped for a bare
  `OK` line, but cyrius has printed `OK (<n> bytes)` since at least 6.6.2, so every
  successful build was rejected with `ERROR: probe build failed`. It was also broken the other
  way: any line containing "error" counted as success, so a failed build would have passed.
  The guard now uses cyrius's exit status (1 on failure, 0 on success, both checked), and the
  full build log is printed on failure.

### Changed

- **Toolchain pin `6.7.9` → `6.7.18`.** CI reads it from `cyrius.cyml`, so no workflow edit.
- **`[deps.taar]` `0.6.0` → `0.6.2`.** `lib/taar.cyr` is byte-identical to taar@0.6.2's
  `dist/taar.cyr`. The sidecar is still `syscalls` + `fmt`.
- **`lib/` re-vendored from the 6.7.18 snapshot.** All 65 stdlib `.cyr` files and the 7 files
  under `lib/unicode/` are byte-identical to `~/.cyrius/versions/6.7.18/lib`. bayan 1.11.1
  brings in `math.cyr` and `unicode/` transitively.
- **`cyrius.lock` re-pinned.** Resolving under the old lock kept the taar 0.5.2 and 0.6.0
  commit lines alongside 0.6.2's ("fail-closed; delete cyrius.lock to re-pin"). The lock was
  regenerated and now carries only taar 0.6.2 = `d203629`, checked against the tag. That
  matches yo's and dig's locks. Its 73 file rows are identical to the pre-regeneration lock,
  `--verify` passes 73/73, and `--locked` passes.
- `cyrius.cyml`'s taar comment describes 0.6.2's three effects on whirl.
- **Local re-vendor order.** At a pin move, `cyrius lib sync` refuses while the old `lib/` is
  still present. It exits 1 and copies nothing, naming 13 transitive files whose bytes differ.
  Run `cyrius deps` first (or `rm -rf lib`), then `lib sync`. Reproduced here. CI is
  unaffected, because its checkout starts with no `lib/`.

### From the 6.7.10–6.7.18 stdlib (no whirl change needed)

Every 6.7.10–6.7.18 migration note was checked against the stdlib symbols whirl's `src/` and
`tests/` reference. Of about 560 notes, about 20 touch something whirl uses, and none required
a code change. The ones that change behaviour:

- **TLS 1.2 keeps the server's intermediate certificates (6.7.18).** Before, a TLS 1.2 server
  that sent an intermediate failed verification. This is a real fix on both targets.
- **nameConstraints are enforced, and a trailing-dot hostname matches with one dot dropped
  (6.7.18).**
- **The native TLS client refuses protocol violations** (6.7.12, 6.7.14, 6.7.15): extensions
  it did not offer, repeated extensions, trailing bytes, an unoffered ALPN. whirl reports
  these as `TRANSPORT_ERR_TLS`, exit 9.
- **`tls_native_close` zeroises the ctx's secrets (6.7.18).** whirl never touches a ctx after
  `tls_close` or the failure-path `tls_native_close`, so this is safe.
- **The AGNOS TLS shim still matches.** `_agnos_tls_native_connect` hand-builds a 40-byte
  facade ctx, `[nctx, 0, sock, TLS_BACKEND_NATIVE]`. That was checked against 6.7.18's
  `lib/tls.cyr`, whose own `_tls_native_alloc_in` builds exactly that layout.
  `TLS_BACKEND_NATIVE` (1), `TLS_OK` (0) and the `tls_native_*` signatures whirl calls are
  unchanged.
- **B4 was answered, and it led to retiring `_agnos_ca_hook`.** See *Changed (AGNOS)* above.
- `docs/development/roadmap.md`: the `file:line` citations into `cli.cyr`, `main.cyr` and
  `test.cyr` moved with the added comments, and the cmdit note's tag is `1.5.1`, the cmdit tag
  pinned to 6.7.18.

### Verified

Baseline: 0.7.0 built CI-style at 6.7.9.

- `cyrius test`: **139/139** on x86_64. `tests/behavior.py`: **26/26** standalone and 26/26
  against 0.7.0, with the 15 controls skipped because the baseline already has those fixes.
- **Builds:** x86_64, `--agnos` and `--aarch64` all build with **no warnings**. The sigil
  frame-budget warning is gone, because sigil 3.13.12's fix arrived with 6.7.10. So is the
  large-static-data note. The agnos arm is selected. The agnos probe builds for both targets,
  and its host build reports 0 failures.
- **aarch64 under qemu-user:** unit suite 139/139, `behavior.py` 26/26, live
  `https://example.com` (the first HTTPS run on this arch) and a `-C` resume all pass. The
  `O_NOFOLLOW` negative control (x86_64's value planted in the aarch64 arm) still fails exactly
  check [13]'s two assertions (24/26).
- **Live:** `http://example.com` and `https://example.com` are sha-identical to 0.7.0, and
  `-L https://github.com` completes.
- **TLS fail-closed:** a local self-signed `openssl s_server` is rejected with exit 9 by 0.7.0
  and 0.7.1. Every accept was consumed, so the rejection happened at the TLS layer.
- **`-C` resume** against a local Range server, on 0.7.0, 0.7.1 and aarch64. Each result is
  byte-identical to the source, and the already-complete case gets 416 and leaves the file
  intact.
- **AGNOS on a real kernel (QEMU + KVM):** `tests/agnos-probe.sh` passes **14 checks, 0 failures**
  at 6.7.18, both before and after the hook was retired. After it, the checks cover:
  - the trust store: load, the shared root set, whirl's connect verifying a good chain and
    refusing a self-signed one, and the per-connect cost (656 B);
  - the `-C` resume append and the >1 MiB guard;
  - readlink#70 symlink detection against a planted link.

  This is the first QEMU run since 0.6.13, so it also covers 0.6.14 through 0.7.0, which
  shipped with the AGNOS arm compile-checked only. It also exercises sigil 3.13.14/15's
  reworked TLS internals on agnos.
- **AGNOS end to end, hook retired:** agnos's `scripts/smoke/whirl-smoke.sh` was run from a
  throwaway copy of its tree with this build as `/bin/whirl`, so the agnos repo was not
  touched. `whirl --help`, `whirl http://example.com` and `whirl https://example.com` all
  pass. Both fetches returned the complete Example Domain page, HTTPS cert-verified through
  `tls_native` over taar, each on its first attempt.
- **Blackholed connect** and **IPv6-only resolv.conf**: see *Changed (user-visible)* above.
- A CI-faithful run (tracked tree only, no `lib/`, no siblings) wrote an identical lock and
  sha256-identical host and agnos binaries.

### Binary size: +120 KB, and nearly all of it is dead Unicode data

| | 0.7.0 @ 6.7.9 | 0.7.1 @ 6.7.18 |
|---|---|---|
| host `CYRIUS_DCE=1` | 923,576 B | 1,044,064 B (+120,488) |
| `--agnos` `CYRIUS_DCE=1` | 908,568 B | 1,029,104 B (+120,536; +4,072 of it from the retired hook, below) |
| `--aarch64` (no compaction) | 2,250,464 B | 2,596,248 B (+345,784) |
| unreachable fns (host) | 2,725 | 3,101 |

taar 0.6.2's share is **+32 B**, measured by building 0.7.1 at 6.7.18 against taar 0.6.0. The
rest comes from the stdlib. bayan 1.11 includes all three Unicode tables
(`lib/unicode/_categories_data.cyr`, `_casefold_data.cyr`, `_normalize_data.cyr`). Together
they hold **307,252 B** of hex string literals, and the 0.7.1 binary carries 309,644 B of long
hex runs where 0.7.0 carried 2,560 B. whirl reaches **none** of the 32 `unicode_*` fns: DCE
lists every one as dead, but it keeps the string literals that only they reference. sigil's
fix removed its 256 KB static buffer, which offsets most of that. That is why the net is
+120 KB and not +300 KB. This is not whirl's to fix, and it is recorded in `state.md`
*Carry-forward*.

### Still open

- **The resolve-failure message.** `main` reports every transport error as
  `whirl: connection failed`, so a DNS failure reads like a connect failure. taar 0.6.2's
  fail-closed resolv.conf makes that path more likely to be hit. `TRANSPORT_ERR_RESOLVE`
  already exists to tell them apart. This is recorded in `state.md`, not fixed here, because
  it is a behaviour change.

## [0.7.0] - 2026-11-09

**Toolchain `6.6.20` → `6.7.9` (the 6.7 language minor) and taar `0.5.2` → `0.6.0`, the last
taar tag pinned to 6.7.9.** whirl's own source is unchanged apart from the version string, and
there is no behaviour change. The aarch64 build is executed for the first time, under
qemu-user.

### Changed

- **Toolchain pin `6.6.20` → `6.7.9`.** CI reads it from `cyrius.cyml`, so no workflow edit.
  CI already uses `cyrius test`, not the `cyrius tests` alias that 6.7.12 removes, and it runs
  no bare `bench` / `fuzz` / `smoke`, which exit 1 when empty from 6.7.9. whirl's `src/` and
  `tests/` were scanned for every 6.7.x migration hazard, with strings and comments stripped
  first. The scanner was checked against a planted sample containing each pattern. There were
  **zero hits**:
  - no lone `!` (before 6.7.3 the lexer dropped it, so `!x` meant `x`);
  - no unary `-` / `~` on an operand followed by an operator. 6.7.9 fixed a fold that made
    `-K + 10` read as 15 on 6.6.10–6.7.8, a range that includes 0.6.15's 6.6.20. **0.6.15's
    arithmetic was not affected;**
  - no identifier that 6.7.x reserved (`trait`, `const`, `true`, `false`, `do`, `dyn`,
    `impl`, `bool`);
  - none of the other constructs the 6.7.0–6.7.9 migration notes change: no structs, typed
    pointers, `impl`, `async fn`, `fncall*`, exec-family calls, or writes to the stdlib's
    now-inert bound vars (`TLS_CA_MAX_ROOTS`, `TLOCAL_MAX_SLOTS`, …).
- **`[deps.taar]` `0.5.2` → `0.6.0`.** Toolchain only. The bundle differs from 0.5.2 in its
  version line alone, and `lib/taar.cyr` is byte-identical to taar@0.6.0's `dist/taar.cyr`.
- **`path = "../taar"` restored.** From cyrius 6.7.6, `path` beside `git` / `tag` is a dev
  override, read only in local mode (`CYRIUS_LOCAL=1` or `--local`). A default resolve builds
  the tag and prints `hint: 1 dep has a local checkout not in use (taar)`. That removes the
  reason 0.6.15 commented the line out. Local mode was checked. It reports
  `local: taar <- ../taar @d203629, 2 commits past 0.6.0 — CI builds 0.6.0` and resolves into
  `build/local-deps/`. `lib/` and `cyrius.lock` stayed byte-identical. dig made the same move
  at its 0.5.0.
- **`lib/` re-vendored from the 6.7.9 snapshot.** It was cleared and re-synced. All 64 stdlib
  files are byte-identical to `~/.cyrius/versions/6.7.9/lib`, and the file set is unchanged
  from 0.6.15. 43 files changed content, taar included. `cyrius deps --verify` passes 65/65,
  and `cyrius deps --locked` reports "lib/ and cyrius.lock are exactly what the tags resolve".
  The lock commit-pins taar 0.6.0 = `2c02641`, checked against the tag. It keeps the 0.5.2
  line too. That is by design since 6.6.20: a re-pointed old tag fails closed.
- `cyrius.cyml` comments rewritten to match: the taar `path` paragraph, and the
  `dynlib` / `fdlopen` note, re-checked at 6.7.9 (still redundant, still builds without them at
  the same size).

### Verified

Baseline: 0.6.15 built CI-style at 6.6.20.

- `cyrius test`: **139/139** on x86_64. `tests/behavior.py`: **26/26** standalone and 26/26
  against the 0.6.15 baseline, with the 15 controls skipped because the baseline already has
  those fixes. CI's lint gate over `src/*.cyr` is clean.
- **Builds:** x86_64, `--agnos` and `--aarch64` all build. The agnos image differs from the
  host one, so the `#ifdef` arm is selected. The only warning is the sigil one under *Not
  changed*. `tests/agnos_probe.cyr` builds for both targets. Its host build reports
  **0 failures** in a writable root.
- **aarch64, executed for the first time** (qemu-user on an x86_64 host; the binary does not
  run natively here). The unit suite passes **139/139**. `behavior.py` passes **26/26**
  through a `qemu-aarch64` wrapper, including check [13], whose two assertions exercise
  `O_NOFOLLOW`. Negative control: the same build with the x86_64 value (131072, which is
  `O_LARGEFILE` on aarch64) planted in the aarch64 arm fails exactly those two assertions,
  24/26. So the suite detects a wrong value, and the shipped 32768 is right. qemu-user maps
  open flags by their aarch64 meaning, which is what makes this a real test of the constant.
  A live `-I http://example.com` and a `-C` resume also run correctly under qemu. This is
  emulation on an x86_64 kernel, not aarch64 hardware.
- **Live:** `http://example.com` and `https://example.com` return the complete page,
  sha-identical to 0.6.15. `-L https://github.com` completes (525 KB).
- **TLS fail-closed:** a local self-signed `openssl s_server` on 127.0.0.1 is rejected with
  exit 9 by 0.6.15 and 0.7.0. The server consumed every accept, so each client connected and
  refused at the TLS layer. The `https://example.com` positive control returns exit 0.
- **`-C` resume, end to end** against a local Range server, on 0.6.15, 0.7.0 and the aarch64
  build. Each sent `Range: bytes=123457-` and the reassembled file is byte-identical to the
  source. `-C` on an already-complete file gets 416, reports `already complete`, and leaves
  the file intact.
- A CI-faithful run (tracked tree only, no `lib/`, no siblings) wrote an identical lock and
  sha256-identical host and agnos binaries.

### Binary size: −2.3 KB on every target

| | 0.6.15 @ 6.6.20 | 0.7.0 @ 6.7.9 |
|---|---|---|
| host `CYRIUS_DCE=1` | 925,880 B | 923,576 B (−2,304) |
| `--agnos` `CYRIUS_DCE=1` | 910,864 B | 908,568 B (−2,296) |
| `--aarch64` (no compaction) | 2,252,784 B | 2,250,464 B (−2,320) |
| unreachable fns (host) | 2,722 | 2,725 |
| static data (host) | 376,560 B | 374,256 B |

On host the whole drop is static data: 376,560 → 374,256 B is the same −2,304 B.

### Not changed

- The **sigil frame-budget warning** remains (`lib/sigil.cyr:28103` at this snapshot). It is
  benign, as at 0.6.15. The sigil fix (3.13.12) ships in cyrius **6.7.10**, one release past
  this pin.
- `cyrius audit` reports **7 lint warnings** and **55 undocumented public fns**, the same as
  0.6.14 and 0.6.15. Its bench stage is now a non-fatal `skip:`, but `audit` still exits 1, as
  it did on both earlier pins. CI does not run `audit`.
- `dynlib` / `fdlopen` stay listed in `[deps].stdlib` (see 0.6.15).

## [0.6.15] - 2026-11-09

**Maintenance: toolchain `6.6.2` → `6.6.20`, taar moved to its 6.6.20-pinned tag, and the local
build stops compiling a different taar than CI.** No source change beyond the version string.

### Changed

- **Toolchain pin `6.6.2` → `6.6.20`.** CI reads it from `cyrius.cyml`, so no workflow edit.
  This also covers the roadmap's "move to 6.6.6" item, since 6.6.20 includes 6.6.6.
- **`[deps.taar]` `0.5.0` → `0.5.2`.** 0.5.2 is the last taar tag pinned to 6.6.20 (0.6.x is
  6.7.x-pinned). It is a toolchain-only release with no behaviour change. Two shape changes
  reach whirl. The bundle now opens with a compile-verified `# Requires` block, and
  `dist/taar.deps` lists only `syscalls` and `fmt`. whirl declares both itself, so nothing
  changes here. `lib/taar.cyr` is byte-identical to taar@0.5.2's `dist/taar.cyr`.
- **`path = "../taar"` is commented out.** `path` wins over `tag` whenever the sibling checkout
  exists, so local builds vendored the sibling's *working tree*. The 0.6.14 lock recorded taar
  **0.5.1** while the manifest said 0.5.0 and CI, which has no sibling, built 0.5.0. Today the
  override would pull taar 0.6.2, pinned to 6.7.18. With it off, the local build resolves the
  same `git`+`tag` CI does. dig made the same change at its 0.4.2.
- **`lib/` re-vendored from the 6.6.20 snapshot.** It was cleared and re-synced rather than
  overlaid, so no 6.6.2 file lingers. Every stdlib file is byte-identical to
  `~/.cyrius/versions/6.6.20/lib`. Transitively, `alloc_cx`, `poison`, `sys` and `tls_hostid`
  came in and `fs` / `fs_win` dropped out. 56 of the 61 carried-over rows changed hash.
  `cyrius.lock` went from 63 to 65 rows and is now commit-pinned (taar 0.5.2 = `74cb83c`,
  checked against the tag) with the `cyrius 6.6.20` trailer. The 0.6.14 lock had neither.
  `cyrius deps --verify` passes all 65 rows.
- **The `dynlib` + `fdlopen` comment in `cyrius.cyml` was stale.** It said both had to be named
  or the Linux build failed. Since cyrius 6.6.9, `tls.cyr` includes `fdlopen.cyr` itself, which
  includes `dynlib`. Dropping them now still builds, at the same size, but the include order
  changes and the binary is not byte-identical. They stay listed for this toolchain-only
  release, and the comment now says why.

### Verified

Baseline: 0.6.14 built CI-style (tracked tree only, no `lib/`, no siblings) at its declared
taar 0.5.0.

- `cyrius test`: **139/139** assertions. `tests/behavior.py`: **26/26** standalone and 26/26
  against the 0.6.14 baseline. The 15 controls are skipped there, because the baseline already
  has every fix they reproduce. CI's lint gate over `src/*.cyr` is clean.
- **Builds:** x86_64, `--agnos` and `--aarch64` all build. The only new diagnostic is the sigil
  warning under *Not changed*. The agnos image differs from the host one, so the `#ifdef` arm
  is selected. `tests/agnos_probe.cyr` builds for both targets.
  Its host build reports **0 failures** when run in a writable root (`unshare -r chroot`),
  including all six resume-append checks. The same 0 holds on 0.6.14. Run from a normal cwd it
  fails `resume-setup` on both versions, because the probe writes to `/`, the agnos image root.
- **Live:** `http://example.com` and `https://example.com` return the complete page,
  sha-identical to 0.6.14. `-L https://github.com` completes (525 KB).
- **TLS fail-closed:** a local `openssl s_server` with a self-signed cert on 127.0.0.1 is
  rejected with exit 9 by both 0.6.14 and 0.6.15. The server consumed one accept per client,
  so each one connected and refused at the TLS layer. It was not an unreachable-host false
  pass. Positive control: `https://example.com` returns exit 0.
- **`-C` resume, end to end on Linux** (roadmap verify step 2). A Range-honouring local server
  was given a 123,457-byte partial of a 300,000-byte file. whirl sent `Range: bytes=123457-`,
  took the 206, and the result is byte-identical to the source. `-C` on an already-complete
  file gets 416, reports `already complete`, and leaves the file intact. 0.6.14 behaves
  identically.

### Binary size: +82 KB on both targets

| | 0.6.14 @ 6.6.2 | 0.6.15 @ 6.6.20 |
|---|---|---|
| host `CYRIUS_DCE=1` | 843,408 B | 925,880 B (+82,472) |
| `--agnos` `CYRIUS_DCE=1` | 828,096 B | 910,864 B (+82,768) |
| unreachable fns (host) | 2,445 (856,408 B NOPed) | 2,722 (961,898 B NOPed) |
| static data (host) | 374,784 B | 376,560 B |

The toolchain has no size map, so the growth is measured but not attributed. It survives DCE
and appears on the agnos image too, so it is not only the Linux-only libssl bridge.

### Not changed

- **New build warning, benign:** `lib/sigil.cyr:28046: array local over the per-fn frame budget
  gets STATIC storage`. The buffer was static on 6.6.2 as well, because sigil banks it per
  thread on purpose. cyrius 6.6.5 only promoted the existing `note:` to a `warning` and scoped
  the name. sigil fixed it upstream in 3.13.12 (cyrius 6.7.10), which is past this pin.
- `cyrius audit` reports **7 lint warnings** and **55 undocumented public fns** on both pins.
  The bump did not add them. Both runs exit 1 at the bench step, because the repo ships no
  benchmarks. CI does not run `audit`.

## [0.6.14] - 2026-09-11

### Changed

- **Toolchain `6.5.35` → `6.6.2`.** No source change; the value form needed none.
  Build, tests, and any bench/fuzz/distlib target the repo ships re-verified at the new pin.


## [0.6.13] — 2026-08-27 (B2, Linux half: the symlink refusal moved inside the open)

Roadmap **B2** — the check-then-write race in `_save_tree`. Since 0.6.8 whirl has
refused to write through a symlink by *checking first* (`lstat` on Linux,
`readlink`#70 on agnos since 0.6.12) and then writing. That ordering is the
window: between the check and the open, anything that can write to the output
directory can replace the path with a symlink, and the write lands wherever it
points. `-r` writes many files into a directory whirl does not own, so an
attacker gets unlimited retries.

### Security
- **Linux: the race is closed.** `fs_write_no_follow` opens with `O_NOFOLLOW`,
  making the refusal part of the open itself — there is no window to lose. The
  separate pre-check is gone on that target; keeping both would have left the
  slower path deciding.
- **AGNOS: unchanged, and cannot be fixed here.** `open`(7) has no no-follow flag
  and no `O_EXCL` either, so the pre-check remains the best available and the
  race remains. Filed as agnos issue
  `2026-08-27-open-ao-nofollow-flag` — the kernel already has the machinery
  (`ext2_path_lookup_ex(..., follow_last=0)`, `kernel/core/ext2.cyr:3032`, used
  by `readlink`#70); the ask is to expose it on `open`.
- `O_NOFOLLOW` is **not exported** by `lib/syscalls_*.cyr` — sigil writes the
  x86_64 literal inline and says so. Its Linux value is **arch-dependent**
  (`0400000` = 131072 on x86_64, `0100000` = 32768 on aarch64), so it is defined
  per-arch here under `CYRIUS_ARCH_AARCH64` rather than copied as a single
  constant. Getting that wrong would not fail loudly: it would pass some *other*
  flag and silently drop the guarantee the call exists for.

### Residual, stated rather than papered over
`O_NOFOLLOW` guards only the **final** path component — POSIX's semantics, and
`readlink`#70's too (*"mid-path symlinks still resolve"*). A symlinked
*intermediate directory* inside the output tree is still followed. `tree_relpath`
rejects `..` segments, so reaching that state means planting a symlinked
directory in the crawl output — narrower than the case this closes, and **not**
claimed as covered.

### Tests
- **`tests/behavior.py` check [13] now exercises `O_NOFOLLOW` directly.** With
  the Linux pre-check removed, nothing else would catch a wrong or dropped flag —
  if the per-arch value were incorrect, that check fails and no other test would
  notice.
- Added a **dangling-symlink** case: the target does not exist, so a plain
  `O_CREAT` would *create* it at the attacker's chosen path rather than merely
  overwrite. Tagged **0.6.8**, not 0.6.13 — the pre-check already covered it, and
  claiming it as evidence for this release would be false. It is a regression
  guard. (Tagging it 0.6.13 first made the control fail against a 0.6.11
  baseline, which is what that machinery is for.)
- **What is not demonstrated:** the atomicity itself. Both the planted and
  dangling cases pass on 0.6.12 too, because the pre-check caught them. What
  changed is the *mechanism*, and the absence of a race is not something a
  deterministic test can show. The evidence here is that the refusal still holds
  with the pre-check removed — i.e. that `O_NOFOLLOW` is genuinely doing it.

### Still open
- **B2's AGNOS half** — blocked on the agnos flag above.
- The mid-path residual, above.
- **Iron on archaemenid** — the critical path to 1.0.

## [0.6.12] — 2026-08-27 (B1 closed: `-r` detects symlinks on AGNOS too)

Roadmap **B1** — "`-r` writes through a symlink on AGNOS" — was recorded since
0.6.8 as a gap that needed a **kernel change**: agnos has no `lstat`, and
`stat`#33 follows the final component, so whirl's `fs_is_symlink` returned 0 by
construction there and the crawl could be redirected through a planted link.

That framing was wrong, and filing it upstream would have compounded the error.
**agnos already shipped the primitive.** `readlink`#70 resolves the final path
component **no-follow** and returns -1 when it is not a symlink — so success
*is* the detection. The ABI documents choosing it over an `lstat` variant of #33
deliberately: *"`readlink` alone gives a symlink manager BOTH what it needs —
detect (success vs -1) and the target text to byte-compare — in one call"*.
cyrius ships the `sys_readlink` peer (`lib/syscalls_x86_64_agnos.cyr:728`), the
issue requesting it is archived, and `hapi` already uses it as a no-follow
pre-check. Nothing was blocked; whirl was calling the wrong syscall.

### Security
- **`-r` now refuses to write through a symlink on AGNOS**, closing the last
  target-specific hole from the 0.6.6 path-traversal work. `fs_is_symlink`'s
  agnos branch calls `sys_readlink` and treats success as "is a link". Linux
  (via `lstat`, 0.6.8) is unchanged. The behaviour is now the same on both
  targets, so the crawl's confinement no longer depends on which one it runs on.
- The readlink scratch buffer is allocated **once** and reused. `fs_is_symlink`
  runs per saved file in a crawl, and this allocator has no `free` — the same
  trap 0.6.11 measured in `set_ca_system`. One block is the kernel's own ceiling
  for an ext2 symlink target, so a real target cannot be truncated into a false
  "not a symlink".

### Validated on AGNOS (QEMU + KVM) — 14 checks, 0 failures
The harness plants a real symlink and a real regular file in the image before
boot, so the probe proves **detection**, not merely that the call returns:

```
PROBE: INFO symlink-planted-link 1 planted-regular 0
PROBE: PASS symlink-detects-real-link (readlink#70 says yes)
PROBE: PASS symlink-regular-not-a-link (no false positive)
```

Both halves matter. The previous check only asserted the call returned 0 without
faulting — which the old stub, incapable of ever saying yes, passed just as
happily. A detection test that cannot fail on a broken implementation is not a
test, and this one now fails on the 0.6.11 binary.

### Not filed upstream, deliberately
The plan was to file B1 against agnos as an `lstat` ask. It was not filed: the
kernel already provides `readlink`#70, chose it over `lstat` on the record, and
the cyrius peer for it is done. Filing would have been a wrong ask duplicating a
resolved one, against a bar that asks whether anyone is actually blocked. Nobody
was.

### Still open
- **`_save_tree` TOCTOU** (both targets): the check runs before the write.
  Closing it needs `O_NOFOLLOW` on the write itself — and note agnos's `open`
  has no no-follow flag at all, which is a genuine kernel gap if that race ever
  needs closing. Recorded, not filed: nothing is working around it today.
- **Iron on archaemenid** — the critical path to 1.0.

## [0.6.11] — 2026-08-27 (B3 resolved: the hook stays, and now we know why)

Roadmap **B3** was "retire `_agnos_ca_hook`". Investigating it properly says
**don't** — and the reason is not the one B3 assumed. No functional change to
whirl; the deliverable is a measurement, a corrected rationale in the code, and
a closed roadmap item.

### The premise, and why it was incomplete
B3 rested on one claim: the hook exists *only* to work around a cyrius defect
where `tls_native_set_ca_system` opened the trust bundle with the Linux
`sys_open(path, flags, mode)` ABI while agnos `sys_open` is
`(name, namelen, flags)` — so every candidate path opened an empty filename and
the TLS ctx was built with no roots. Fix the ABI, retire the hook.

The ABI **is** fixed (cyrius v6.2.23 routes through `file_open`), and 0.6.10's
probe confirmed `set_ca_system` returns 0 on a real kernel. What the premise
missed is that the hook picked up a **second job at 0.6.8**: it caches the
bundle. That job is still load-bearing.

### Measured on real AGNOS
`set_ca_system` allocates a fresh 1 MiB buffer on every call and caches nothing
(`lib/tls_native_hs12.cyr`), against a bump allocator with no `free`. Over 4
handshakes:

| path | 4 rounds | per connect |
|---|---|---|
| `_agnos_ca_hook` (cached) | 1,072,320 B | TLS ctx only |
| `tls_native_set_ca_system` | 5,266,624 B | ctx **+ 1 MiB bundle** |

The difference is 4,194,304 bytes — exactly 1 MiB per connect, permanently
retained. An HTTPS `-r` crawl at the 64-resource cap would leak ~64 MiB.
**Retiring the hook would have reintroduced the leak 0.6.8 removed.**

### Verified before deciding
Retiring on a return code alone would have been unsound — `set_ca_system`
returning 0 proves it loaded *something*, not that the roots are real or that
verification still enforces. So the probe now does two real handshakes on agnos
using **only** `set_ca_system` for roots, with the hook out of the path:

- **valid chain** (`example.com:443`) → `TLS_OK`. Roots are real.
- **self-signed chain** → **rejected** (`-6`). Verification still enforces.

Both were needed: the positive alone cannot distinguish a real trust store from
a permissive one, and the negative alone cannot distinguish enforcement from an
empty store. The bad-cert endpoint is a self-signed `openssl s_server` on the
QEMU **host**, reached by the guest at `10.0.2.2` through SLIRP — the public
`*.badssl.com` hosts are unreachable from this network, and a probe that cannot
connect proves nothing. Its cert **names** `10.0.2.2`, so the rejection is
attributable to the untrusted issuer rather than a hostname mismatch.

So the conclusion is not "the hook might still be needed" — it is: the trust
path would have worked, and the memory cost is what makes retiring wrong.

### Changed
- **`src/transport.cyr` — the hook's rationale rewritten.** Its comment still
  said it existed because `set_ca_system` fails on agnos. That is now false, and
  a false comment on a security-relevant path is worse than no comment: it would
  send the next reader to delete the hook the moment they noticed the ABI was
  fixed. It now records what is true — the ABI is fixed, the hook is the cache,
  here is the measurement, and here is the condition under which retiring
  becomes correct (cyrius caching the bundle itself).
- **`tests/agnos_probe.cyr`** gained `b3-verify` (the two handshakes) and
  `b3-cost` (the allocation measurement, via `alloc_used()`). Its old verdict
  line asserted "REDUNDANT, retire it" from the return code alone; that was the
  incomplete conclusion this release corrects, so it now reports the ABI result
  and defers the decision to the cost check.
- **`tests/agnos-probe.sh`** stands up the self-signed server on the host before
  boot and tears it down after. If `openssl` is absent it says so and the
  negative check reports **inconclusive rather than passing** — a bad-cert test
  that cannot reach its endpoint must never read as a pass.

### Validated on AGNOS (QEMU + KVM) — 13 checks, 0 failures
The 11 checks from 0.6.10 plus the two B3 handshakes.

### Roadmap
**B3 closes as "won't do", with evidence.** It is replaced by an upstream ask:
*cyrius should cache the system trust bundle in `set_ca_system`* — the same
defect exists for every agnos TLS consumer, not just whirl, and fixing it there
is what makes the hook genuinely retirable.

## [0.6.10] — 2026-08-27 (A2: the AGNOS paths the smoke never reached — and B3 answered)

Roadmap **A2**. The QEMU smoke drives three typed commands, so three
`#ifdef CYRIUS_TARGET_AGNOS` regions had shipped for several releases without
ever being *executed*. They are executed now, on a real kernel: **11 checks, 0
failures.** Doing so found a latent defect and settled roadmap **B3**.

### Added
- **`tests/agnos_probe.cyr`** — a probe that exercises the agnos-only paths
  directly: the trust-store multi-path search and its load-once cache, the
  `-C` resume append and its >1 MiB refusal, and `fs_is_symlink`'s agnos branch.
  It builds for **both** targets — the agnos-only sections are `#ifdef`-guarded
  and report `SKIPPED` on a host build — so the target-independent logic can be
  checked locally before committing a QEMU run to it. That paid for itself
  twice: the host run caught two probe bugs (an assertion that `/etc/ssl/cert.pem`
  is not a symlink — on the host it is — and one asserting the agnos >1 MiB
  refusal on Linux, which has real `O_APPEND` and no cap, where asserting the
  refusal would have been asserting a bug).
- **`tests/agnos-probe.sh`** — the QEMU harness for it. **It uses no keyboard.**
  The agnos smoke types into agnsh through a USB-xHCI HID that drops characters,
  so it retries and judges only attempts whose command line echoed intact —
  right for a shell, unnecessary here. The probe takes no input, so it is staged
  **as `/bin/agnsh`** in a *throwaway copy* of the rootfs, which makes kybernet
  exec it at boot. No keyboard, no retries, no typos, deterministic pass/fail.
  The agnos repo's own staged rootfs is never modified.

### Fixed
- **`output_append`'s agnos arm violated its own contract.** It returned
  `file_write_all`'s **byte count** where the documented contract — and the
  Linux arm — return `0` on success. No caller was broken (`main.cyr` tests
  `< 0`), but the two arms disagreeing about their own return contract is
  precisely what a future `== 0` check would trip over. Found by executing the
  path for the first time; the probe reported the append as *correct* (file grew,
  original bytes preserved) while its return code was wrong, which is the sort of
  split only a real run surfaces.

### Changed
- `_path_is_symlink` moved from `main.cyr` to `output.cyr` as **`fs_is_symlink`** —
  it is a filesystem predicate and `output.cyr` owns the fs `#ifdef` split. This
  is also what made it reachable from the probe.
- `_agnos_ca_load` now records **which** trust-store path opened
  (`_agnos_ca_path`), so the probe can report it rather than infer it.

### Validated on AGNOS (QEMU + KVM) — 11 checks, 0 failures
- **Trust store**: opens `/etc/ssl/cert.pem` (the first probed path) and reads
  **185,311 bytes** — byte-for-byte the staged bundle. Size sanity-checked.
- **Trust-store cache** (the 0.6.8 fix): a second `_agnos_ca_load()` reuses the
  same buffer pointer and length — the ~1 MiB-per-connect leak is confirmed gone
  **on the target it was fixed for**, not just by reading the code.
- **`-C` resume**: `output_file_size` correct; append returns 0, grows the file,
  and **preserves the original bytes** (the agnos arm rebuilds the whole file, so
  a bug there would silently rewrite what was already downloaded).
- **`-C` resume >1 MiB guard** (the 0.6.7 fix): a file larger than the read cap
  is refused **and survives the refusal intact**.
- **`fs_is_symlink` agnos branch**: reachable, returns without faulting, and
  answers 0 by construction — the documented B1 gap, now observed rather than
  assumed.

### Roadmap B3 — answered
`tls_native_set_ca_system` returns **0 (success)** on agnos. cyrius v6.2.23's fix
for the agnos `sys_open` ABI is real and effective, so **`_agnos_ca_hook` is
redundant** and can be retired. Not retired here: it is the trust-root path for
HTTPS on agnos, and removing it deserves its own change with its own validation
(an agnos HTTPS fetch with the hook disabled, proving `set_ca_system` alone
establishes the roots). B3 moves from "unanswered" to "answered, ready to do".

### Still not validated
- **Iron on archaemenid** — unchanged; the critical path to 1.0.
- The probe covers the agnos paths *as units*. It does not prove the resume path
  end-to-end through a real `-C` download on agnos, only that its pieces behave.

## [0.6.9] — 2026-08-27 (QEMU validation on AGNOS — and the defect it found)

**The first execution of the AGNOS arm since 0.6.2.** Six releases of
agnos-affecting change had accumulated behind compile-only verification, and the
run found a real defect on the first attempt: a complete response was being
reported as truncated. Fixed here, with the failure reproduced on Linux so it
stays fixed.

`taar` needed no repair — see *Where the fault was not* below.

### Fixed
- **A complete response is no longer reported as truncated.** whirl read every
  response until the peer closed the socket, even when the response's own
  framing already said it was whole. On Linux that is invisible: `read(2)`
  returns 0 the instant the peer closes. On AGNOS the close is not surfaced
  promptly, so a **complete** chunked body burned taar's full 10 s receive
  deadline, came back as `_TAAR_ERR_TIMEOUT`, and 0.6.6's truncation check
  correctly reported the result as an incomplete response — `exit 9`, no body.
  The response was never incomplete; whirl was asking the socket a question only
  the framing can answer.

  `http_response_complete()` now decides: a chunked body ends at its terminating
  chunk, a `Content-Length` body at its length, and a HEAD response at its
  headers. Only a genuinely close-delimited body (no length, no chunking) still
  ends at EOF. The read loop stops as soon as the framing says the response is
  whole, and the truncation check consults the same predicate.

  **This was reachable on Linux too**, not only AGNOS — masked because whirl
  sends `Connection: close` and most servers honour it. Against a server that
  holds the connection open after a complete body, 0.6.8 stalls **10.4 s** and
  then exits 9 with no output; 0.6.9 returns the body in **0.0 s**, exit 0.
- **Every fetch is faster.** Not waiting for a close it does not need removes a
  wasted round trip per request on Linux and a whole receive deadline per
  request on AGNOS.

### Validated on AGNOS (QEMU + KVM, virtio-net + SLIRP)
Re-staged `rootfs/bin/whirl` — the previously staged binary was **`whirl/0.5.3`
at 13.9 MB**, predating the 0.6.5 shrink and the UA fix; it is now this release
at 2.0 MB.

- **HTTP PASS and HTTPS PASS** on the shipped artifact (version string `0.6.9`,
  2,011,416 bytes): `whirl http://example.com` and `whirl https://example.com`
  each returned the **complete** Example Domain page — full document through
  `</html>`, not merely a recognisable prefix — over the sovereign stack (taar
  DNS via `udp_*`#51-54 → `sock_connect`#47 → `tls_native` over taar → HTTP
  framing), cert-verified. Zero `incomplete response` errors in the run.
- **The pre-fix run is the evidence the fix was needed**: identical harness,
  same kernel, HTTP failed with `incomplete response` / exit 9 while HTTPS
  passed. HTTPS was unaffected because TLS `close_notify` gives `tls_read` a
  clean 0 without needing socket EOF — which is why the plain-HTTP path failed
  alone, and why testing only HTTPS would have declared a broken build good.
- **Harness note:** the smoke's `whirl --help` step reports FAIL in every run.
  It is an input-layer artifact — the xHCI keyboard drops characters, and agnsh
  received `-help` with the `whirl ` prefix lost. The binary demonstrably execs:
  the same run fetched over both schemes.

### Where the fault was **not**
Worth recording, because two plausible suspects were investigated and cleared:
- **taar is correct.** Its AGNOS `taar_tcp_recv` polls `sock_recv`#49 and maps
  the kernel's `-1` (EOF) to a clean `0`, returning `_TAAR_ERR_TIMEOUT` only on
  deadline expiry. That timeout/EOF split, added in taar 0.5.0, is what made the
  defect *visible* rather than silent — before it, a deadline expiry also
  returned 0 and whirl could not tell a stalled read from a finished one. **No
  taar change was made or needed.**
- **The agnos kernel ABI is correct as specified**: `sock_recv`#49 documents
  `bytes / 0 = WOULD_BLOCK / -1 = EOF`. Whether the close is surfaced *promptly*
  is a separate question this run did not settle — and now does not need to,
  since whirl no longer depends on the answer for a framed response.

### Tests
- **130 → 139 assertions.** New group `response-complete`: `Content-Length`
  satisfied vs short, chunked terminated vs unterminated vs mid-chunk,
  close-delimited (never complete without EOF), and HEAD complete at its headers
  while the identical bytes are incomplete for a GET.
- **`tests/behavior.py` 21 → 25 standalone checks.** `[15]` reproduces the AGNOS
  failure on Linux without QEMU: a server that sends a complete body and then
  holds the connection open. Covers chunked, `Content-Length` and `-I` — plus
  the complement, that an **unterminated** chunk stream followed by a close must
  still fail, so the fix cannot be mistaken for weakening the truncation check.
  Paired against 0.6.8 the control reproduces the stall-then-error.

### Still not validated
- **Iron on archaemenid** — unchanged, still open, and now the critical path to 1.0.
- The agnos-only CA-hook cache, resume guard and `_path_is_symlink` branch are
  still **not executed** by the smoke; the harness only drives `--help`, an HTTP
  fetch and an HTTPS fetch. Recorded as roadmap item **A2**. In particular this
  run does *not* settle whether `_agnos_ca_hook` is redundant: the hook runs on
  the HTTPS path that passed, so it is reachable, but nothing here shows
  `set_ca_system` would succeed without it.

## [0.6.8] — 2026-08-27 (P-3 tier: dedup, checked allocation, no silent caps)

The last tier from the 0.6.6 audit. Mostly cleanup — but two items turned out to
have teeth: `alloc()` failure was unchecked at 39 call sites, and two caps were
dropping work silently. Three of the original P-3s (the integer-overflow bounds
on `_url_parse_uint`, `_cli_atoi` and `http_content_length`) already landed in
0.6.7 and are not repeated here.

### Security
- **`-r` refuses to write through a symlink.** A symlink planted in the crawl
  directory redirected a mirrored file anywhere the user could write — the same
  outcome as the 0.6.6 traversal bug by a different route. `_save_tree` now
  `lstat`s the target and refuses if it is a link.
  **Linux only, and deliberately not faked on agnos:** agnos has no `lstat`
  peer, and its path-based `sys_stat`#33 *follows* the final symlink, so the
  check cannot be expressed there. Using `sys_stat` anyway would have answered
  about the target rather than the link — a check that looks like coverage and
  is not. The gap is recorded in `state.md` instead.
  A pre-write `lstat` is also TOCTOU-racy; closing that needs `O_NOFOLLOW` on
  the write itself, which means bypassing `file_write_all`. This removes the
  whole pre-planted-link class, which is the realistic one.

### Fixed — silent caps
- **The crawl no longer drops work silently.** Two separate caps discarded links
  with no signal, so a partial mirror was indistinguishable from a complete one:
  the 64-resource fetch cap, and `links_extract`'s 64-per-page array. Both are
  now counted and reported on stderr. Against a 200-link page whirl now says
  `crawl cap reached (64 resources) — 1 link(s) not followed` **and**
  `136 link(s) past the 64-per-page extractor limit were not seen`; previously
  it said nothing at all. `links_extract` gained `links_found()`, which reports
  the true total while the return value stays clamped to the caller's array —
  changing the return to the unclamped count would have let a caller index past
  the end of its own buffer.

### Hardening
- **`alloc()` failure is checked.** It returns 0 on a request past `ALLOC_MAX`
  or an mmap that cannot extend the heap, and all 39 call sites in `src/` stored
  straight into address 0. They now go through `xalloc`, which fails loudly with
  `whirl: out of memory` and exit 9. There is no useful recovery in a one-shot
  transfer tool, and faulting at address 0 says nothing about the cause.

### Refactor
- **`src/util.cyr`** — a cstr prefix test, a case-insensitive prefix test, a
  case-insensitive string compare, a bounded cstr dup and a two-part concat each
  existed in three or four near-identical copies across `url` / `http` / `crawl`
  / `main`. Now one copy each. Not cosmetic: the case-insensitive compare is
  exactly the kind of routine where one copy gets a bounds fix and the others do
  not — the short-input safety that mattered for credential-header matching in
  0.6.6 had to be reasoned about per copy.
- **`src/version.cyr`** — the version lived inline in the User-Agent, where it
  went stale for six releases before 0.6.5 caught it. It is now a single
  constant, and CI asserts it equals the root `VERSION` file. (Cyrius has no
  build-time define to inject the value, so a mirror plus a gate is the honest
  arrangement — a mirror alone is what created the original problem.)
- **`src/output.cyr` uses named syscalls and constants.** Its Linux arms used
  bare syscall numbers (`syscall(2, …)`, `syscall(1, …)`, `syscall(3, …)`,
  `syscall(8, …)`) and a bare flag word (`1089`) where the rest of whirl uses
  the `sys_*` wrappers and io.cyr's `O_*`. Same instructions; the numbers now
  say what they do and the agnos stat offsets come from the `Stat` enum rather
  than being hardcoded.

### Tests
- **107 → 130 assertions.** New groups: `util` (every shared helper, including
  the short-input cases that must not overrun) and `links-found` (the clamped
  return vs the true total, and that the counter resets per call).
- **`tests/behavior.py` 19 → 21 standalone checks**: the symlink refusal, and
  both crawl caps being reported. Against a 0.6.6 baseline: 27/27 with all six
  0.6.7/0.6.8 controls reproducing and the seven 0.6.6 controls skipped.
- CI gained the `src/version.cyr` vs `VERSION` check.

### Known latent (still open)
- **`-r` writes through a symlink on the AGNOS target** — no `lstat` peer
  exists. Would need a kernel-side `lstat` or an `O_NOFOLLOW` open.
- The pre-write `lstat` on Linux is TOCTOU-racy (above).
- `_agnos_ca_hook` may be redundant since cyrius v6.2.23 fixed the
  `set_ca_system` agnos ABI it works around — retiring it needs a run on real
  agnos, not a code read.
- The 64-resource crawl cap and 64-per-page link cap are now *reported* but not
  configurable; there is no flag to raise them.

### Not validated here
- **AGNOS runtime**, as with 0.6.6 and 0.6.7. This release changes `output.cyr`
  on both arms and adds an agnos-only branch to `_path_is_symlink`; both are
  compile-verified only. The `output.cyr` syscall rewrite is behaviour-preserving
  by construction but is exactly the kind of change a QEMU run should confirm.
- The behavioural suite runs over plain HTTP against local servers; the TLS arm
  is covered only by live fetches and a fail-closed check.

## [0.6.7] — 2026-08-27 (P-2 tier: origin confinement, port correctness, overflow hardening)

The second tier from the 0.6.6 audit — the "Known latent" list that release
recorded, plus its remaining P-2 findings. One is security-relevant (a cleartext
downgrade a hostile page could force); the rest are correctness, data-loss and
hardening. Two refactors close out the tier, both motivated by defects rather
than taste. Verified the same way as 0.6.6: paired against an older binary that
reproduces each defect first.

### Security
- **The crawl is confined to an ORIGIN, not a host.** `-r` compared hostnames
  only, so a page fetched over `https` could point at same-host `http://` links
  and whirl would follow them **in cleartext** — a downgrade the page controls,
  on every resource it names. It could also wander from `:8443` onto `:80`.
  Scheme, host and port must now all match the starting URL; a link that fails
  is skipped and named on stderr.
- **`robots.txt` is fetched from the port being crawled**, not from 80/443. On a
  non-default port whirl consulted a *different origin's* policy — or, where
  nothing was listening, none at all — and then crawled as though unrestricted.

### Fixed
- **`-r` works on non-default ports at all.** `_resolve_link` built resolved
  URLs from the bare hostname, dropping the port, so on `:8080` every relative
  and root-relative link resolved to `:80`. Combined with the same-host check
  this made recursive fetch silently useless off the default ports. It now
  builds the authority with `_authority`, the same helper 0.6.6 added for
  `Location:` resolution.
- **`Host:` carries a non-default port** (RFC 9110 §7.2). A bare host made
  virtual-host routing on a non-default port resolve to the wrong site.
- **`-i` emits a decoded body.** With `-i` the whole receive buffer was written
  verbatim, so every chunked response carried raw hex chunk framing into stdout
  — and into the `-o` file. Headers and decoded body are now joined and written
  **once**: `output_write` truncates a file sink on each call, so the obvious
  two-call fix would have left `-i -o` containing only the body. There is a
  regression check for exactly that.
- **`--retry` fires on a zero-byte response.** The retry loop treated `total >= 0`
  as success, and a zero-byte read is `total == 0` — so `--retry` never fired on
  a peer that accepted the connection and sent nothing, which is precisely the
  transient failure it exists for. No valid HTTP response is empty.
- **An oversized request is no longer sent malformed.** `_http_puts` clamps at
  `bufmax` and returns as though it wrote, so a request that did not fit (many
  `-H` headers, a long crawl path) went out with a half-written header line and
  no terminating CRLFCRLF, and no caller could tell. `http_build_request` now
  returns `HTTP_REQ_TOOBIG`; all three call sites check it.
- **AGNOS `-C` resume no longer destroys the file it is resuming.** The agnos
  append path read-modify-writes (no `O_APPEND` in the frozen FS surface) with a
  1 MiB read cap, so a *larger* file was read to 1 MiB and written back at
  1 MiB + len — silently discarding everything past the cap. It now refuses, and
  the caller reports it. (Linux uses real `O_APPEND` and was never affected.)

### Hardening
- **`_agnos_ca_hook` no longer leaks 1 MiB per TLS connect.** It allocated a
  fresh 1 MiB bundle buffer on every connection against a bump allocator with no
  `free` — ~1 MiB per redirect hop and per crawled resource. The bundle is now
  loaded once and cached. It also checks the allocation instead of storing into
  address 0 on failure, and probes the four common trust-store layouts rather
  than only `/etc/ssl/cert.pem` (an image with a Debian/RHEL layout had no roots
  at all, so every handshake failed closed — correct, but for the wrong reason).
- **Integer-overflow bounds on the three numeric parsers.** `_url_parse_uint`
  rejects more than 10 digits — a long run wrapped i64 and could land back
  inside 1..65535, defeating the port range check. `http_content_length` rejects
  more than 18 digits, since a wrapped-negative length would sail through the
  0.6.6 "body shorter than promised" comparison. `_cli_atoi` clamps, so a
  wrapped-negative `--retry` cannot silently disable retries or `-l` recursion.

### Refactor
- **`src/crawl.cyr`** — link resolution, path confinement and robots.txt parsing
  carved out of `main.cyr` (which drops ~230 lines). Not tidying: this is where
  the 0.6.6 security fixes live, and while it sat inside `main.cyr` the only way
  to exercise any of it was end-to-end through a real binary and a real server.
  It is now reachable from `tests/whirl.tcyr`, which is what took the unit suite
  from 69 to 107 assertions. `_save_tree`'s pure half became `tree_relpath`, so
  the confinement boundary itself is directly testable.
- **One response read loop, not two.** `transport_fetch` and
  `transport_fetch_tls` each carried a copy, and 0.6.6 had to fix the same
  error-vs-EOF bug in both. `_transport_read_all` now holds the policy once. It
  selects the reader with a **direct call on a mode flag rather than a function
  pointer** — the AGNOS arm has no executed test coverage, so its hot path stays
  on the mechanism it already ships.

### Tests
- **69 → 107 assertions** in `tests/whirl.tcyr`. New groups: `tree-relpath` (the
  confinement boundary, including the `//tmp/x` form that defeated the original
  one-slash strip, and `..hidden` which must *not* be treated as traversal),
  `authority`, `abs-location`, `same-origin` and `resolve-link-port`.
- **`tests/behavior.py` 12 → 19 standalone checks**, covering origin
  confinement, crawling on a non-default port, the `Host` port, `-i` decoding
  (including `-i -o`), and `--retry` on an empty response.
- **Controls are now version-aware.** Each is tagged with the release that fixed
  its defect, and the baseline's version is read off the `User-Agent` it puts on
  the wire. A control whose fix the baseline already has is *skipped* rather
  than failed — without this, every future release would report phantom failures
  for every fix older than its baseline. Against 0.6.6: 23/23 with 7 skipped.
  Against a pre-0.6.6 binary: 30/30 with all 11 controls reproducing.

### Known latent (still open, deliberately)
- `_save_tree` follows symlinks and truncates pre-existing files. Fixing it
  properly needs `O_NOFOLLOW` (or an `lstat` pre-check) on Linux and has no
  clean equivalent in the frozen agnos FS surface, so it would mean a behavioural
  split between targets — more than a hardening cut should take on unannounced.
- `alloc()` failure is still unchecked at most `src/` call sites. The CA hook is
  now guarded because it had a concrete NULL-write; a general sweep is its own
  change with its own failure-mode design.
- The crawl's 64-resource cap, dedup and depth bound are unchanged.

### Not validated here
- **AGNOS runtime**, again. This release touches the shared read loop, the
  agnos-only CA hook and the agnos-only resume path — the last two are
  `#ifdef CYRIUS_TARGET_AGNOS` and are therefore **compile-verified only**; no
  test in this repo executes them. The resume guard and the CA cache in
  particular want a QEMU run against a re-staged rootfs before being trusted.
- Everything in the behavioral suite runs over plain HTTP against local servers.
  The TLS arm is covered only by live fetches and a fail-closed check.

## [0.6.6] — 2026-08-27 (P-1 security + correctness sweep; CI compiles the AGNOS arm)

A hardening cut. A multi-lens audit of `src/` produced findings that were then
adversarially re-checked; the survivors are fixed here. **Three are genuine
remote-attacker security defects** — one of them a remote arbitrary file write.
Every fix below was proven by running the 0.6.5 binary against a local test
server to reproduce the defect, then the 0.6.6 binary against the same server to
show it closed (17 paired checks, plus positive controls that the fixes do not
over-block).

### Security — fixed
- **Remote arbitrary file write in `-r` (path traversal).** `_resolve_link`
  returned absolute same-host links *verbatim*, skipping the `links_path_normalize`
  applied to relative ones, and `_save_tree` sanitized the result only by
  stripping **one** leading `/`. A crawled page containing
  `<a href="http://host/../../../../tmp/x">` — or the `//tmp/x` variant, which
  survived one slash-strip as the absolute path `/tmp/x` — made whirl create or
  truncate files anywhere the user could write. **Reproduced against 0.6.5**,
  which wrote `/tmp/whirl_pwned_marker2` outside the crawl directory.
  Confinement now lives at `_save_tree`, the single point that touches the
  filesystem: any `..` segment is refused outright and *all* leading slashes are
  stripped, so the write is always relative to cwd regardless of caller.
- **Request splitting via an attacker-controlled `Location` / `href`.**
  `_dup_location` stops only at CR, `url_parse` copied the path through to NUL
  without validation, and `http_build_request` writes host and path into the
  request line **unescaped** — so a redirect carrying bare LFs spliced
  attacker-chosen headers, or a whole second request, into the request whirl
  then sent to the *redirect target*. Now rejected in `url_parse`: controls,
  space and DEL are refused in both host and path. One choke point covers the
  command line, `Location:` and crawled hrefs alike. High bytes (≥ 128) still
  pass, so UTF-8 / IDN paths are unaffected.
- **Credential replay across origins on redirect.** `-H 'Authorization: …'`
  (and `Cookie`, `Proxy-Authorization`) was re-sent verbatim to whatever host a
  `Location:` named, so any site whirl was given a credential for could harvest
  it by redirecting to a host it controls. Redirects that change scheme, host
  (case-insensitively) or port now drop credential headers. Same-origin hops and
  non-redirect requests keep them — verified both ways.

### Fixed — silent wrong results
- **A truncated transfer no longer reports success.** Both read loops folded
  `n < 0` into the same branch as `n == 0`, so a timeout, RST or full buffer was
  indistinguishable from a clean close: whirl wrote a short file and exited 0.
  The loops now separate the two, and — more importantly — **every** response is
  checked against its `Content-Length`, since a server that sends a short body
  and then closes *cleanly* is the most common truncation of all and no
  error-flag scheme would catch it. `HEAD`, 204 and 304 are correctly exempt.
- **Response cap 256 KB → 1 MiB, and exceeding it is now an error.** This is the
  root cause of the reported `whirl -L https://github.com` → `malformed chunked
  body` (exit 9): github.com's 575 KB chunked body was cut mid-chunk at 256 KB,
  and the dechunker reported the *symptom*. Now returns the full 574,917-byte
  body, exit 0; a body over the new cap fails loudly instead of silently.
- **`-r` wrote raw chunk framing to disk.** The crawl saved `rbuf` verbatim with
  no dechunking, so every chunked resource was mirrored corrupt (`5\r\nHELLO…`)
  — and link extraction then ran over the corrupt bytes. It now decodes first,
  clamps to `Content-Length`, and extracts links from the decoded body.
- **`-r` mirrored error pages as though they were the resource.** A 404 or 500
  body was written under the requested name. Non-2xx is now skipped and reported.
- **A failed `-o` write exited 0.** `output_write`'s error return was discarded
  at every call site in `_emit_body`. Now checked; a write failure exits 9.
- **`-d @missing-file` silently became a bodyless GET** with exit 0, and
  **`-d @file` over the cap was truncated and sent under a `Content-Length` that
  matched the truncated length** — so the server stored a short body and both
  ends reported success. Both are now hard errors (exit 2) with distinct
  messages; the body cap is 1 MiB with one byte of read headroom to tell "full"
  from "too large".
- **`-L` now follows a relative `Location:`.** RFC 9110 permits one and real
  sites send bare `/docs/`; `url_parse` rejects a schemeless URL, so `-L`
  silently stopped following and exited 0 with the redirect stub as the result.
  Relative, root-relative and protocol-relative forms all resolve now — and the
  resolver **keeps the port**, which the existing `_resolve_link` drops.

### Hardening
- **`taar_tcp_send` partial writes.** The return was discarded and never looped,
  though both backends document a short write (`sock_send`#48 on agnos returns
  "bytes sent (≤ len)"). Now a bounded send-all that tolerates a transient `0`
  with a spin cap, matching taar's own `_taar_dns_tcp_send_all`. The TLS path
  was already correct — `tls_write` / `tls_native_write` send-all internally —
  so only its return code is checked, not re-looped.

### CI
- **CI now compiles and selects the AGNOS arm.** There was no `--agnos` step, so
  a hard break inside an agnos-only block landed green: lint, the Linux build,
  the ELF check and `cyrius test` all pass without ever touching it (`cyrius
  test` builds a host binary, so every assertion runs the Linux arm). The step
  builds with the same `CYRIUS_DCE=1` flags as the Linux build and `cmp`s the
  two images — identical output means the `#ifdef` arm was not taken and fails
  the job. Proves compilation and selection only; nothing executes it.
- **CI runs the new behavioral suite** against the built binary, so a regression
  in any of this release's security fixes fails the job rather than shipping.

### Tests
- **New `tests/behavior.py` — an end-to-end behavioral suite, now checked in and
  gated in CI.** `tests/whirl.tcyr` covers pure logic, so none of the defects
  above were reachable from it: they live in the interaction between the CLI,
  the transport and the filesystem, and need a real binary with a real working
  directory and a server that answers adversarially. Every fix in this release
  is asserted there.
  - Run standalone (`python3 tests/behavior.py build/whirl`) it checks the 12
    assertions that must hold for the build to ship — and it has teeth: run
    against the 0.6.5 binary, 7 of the 12 fail and it exits 1.
  - Run with `--baseline <pre-0.6.6 binary>` each security check becomes a
    **paired** test that first reproduces the defect on the old binary (19
    checks). A failed control then means the check has stopped exercising the
    vulnerable path — a silent false pass — rather than a broken build.
  - Python because Cyrius has no test-harness/scripting spinoff yet; it should
    move over when one exists. Nothing in it needs Python specifically.
- **52 → 69 assertions** in `tests/whirl.tcyr`. New groups:
  `url-reject-injection` (CRLF, LF, tab and space refused in host and path;
  ordinary and percent-encoded URLs still accepted, so the check cannot
  over-reject) and `credential-headers` (case-insensitive matching,
  non-credentials not matched, and short/empty header lines that must not
  overrun).
- `tests/whirl.tcyr` now exits via `syscall(SYS_EXIT, …)` rather than a bare
  `syscall(60, …)`, matching the project idiom.

### Known latent (found and confirmed, deliberately not fixed here)
- The crawl has no **scheme** confinement: an `https` crawl follows same-host
  `http://` links over cleartext. Same-host is enforced; same-scheme is not.
- `robots.txt` is fetched from port 80/443 rather than the port being crawled,
  and relative links lose a non-default `:port` — `-r` is effectively unusable
  against a non-default port. `_resolve_link` needs the `_authority` treatment
  this release gave `_abs_location`.
- `_save_tree` follows symlinks and truncates pre-existing files (`O_CREAT|O_TRUNC`).
- `http_build_request` truncates an oversized request silently; no caller can
  detect it. `_http_puts` clamps at `bufmax` and returns as if it wrote.
- `_agnos_ca_hook` allocates 1 MiB per TLS connect and never reclaims it (bump
  allocator), and probes only `/etc/ssl/cert.pem`. It may also now be redundant
  — cyrius v6.2.23 fixed the `set_ca_system` agnos ABI it works around — but
  removing it needs a run on real agnos.
- `alloc()` failure is unchecked at every call site in `src/`.
- `transport_fetch` and `transport_fetch_tls` remain near-duplicates; this
  release had to fix the same read-loop bug in both.

### Not validated here
- **AGNOS runtime.** The new CI step and the local `--agnos` build are
  **compile-only**. Several fixes touch code paths shared with the agnos arm
  (`transport.cyr`'s read loops and send-all, `output.cyr`'s callers); a QEMU
  smoke against a re-staged 0.6.6 rootfs is still owed, and iron on archaemenid
  remains open.
- The behavioral suite runs against local test servers over plain HTTP; the
  fixes are transport-agnostic, but the TLS arm was exercised only by live
  `https://example.com` / `https://github.com` fetches and a fail-closed check
  against a local self-signed server.

## [0.6.5] — 2026-08-26 (toolchain 6.5.35; taar 0.5.0; vendored stdlib re-cut)

Housekeeping cut: toolchain, substrate and vendored stdlib all move to the
family-current versions. **No transport, HTTP or CLI logic changed** — the only
source edit is the default User-Agent string. Both targets build, the suite is
green, and the Linux binary drops ~86%.

### Changed
- **Toolchain pin `6.4.25` → `6.5.35`** — realigns with the family (`yo` and
  `taar` are both on 6.5.35) and clears the `manifest-pin: 6.4.25 (drift —
  wrapper is 6.5.35)` warning the local toolchain has been emitting. Required
  **zero** source changes: `src/` builds untouched on both targets. Note this is
  a deliberate, substantively-motivated bump, not drift-chasing — the 6.2.6 →
  6.4.25 move at 0.6.3 set the same precedent.
- **`[deps.taar]` `0.3.1` → `0.5.0`.** The load-bearing dep edit: `path =
  "../taar"` wins locally, so local builds were already on 0.5.0 while **CI —
  which has no `../taar` sibling — was still resolving 0.3.1**. What the shipped
  artifact gains:
  - **Fail-closed DNS query-ID entropy.** taar 0.3.1's Linux
    `_taar_plat_random_u16` opened `/dev/urandom` and *discarded the read
    result*, so a short or failed read left the query ID as uninitialised stack
    (RFC 5452). 0.5.0 zero-inits, uses `sys_getrandom`, checks the count, and
    fails the resolve rather than querying with a guessable ID. whirl hits this
    on every hostname fetch (`src/transport.cyr` `transport_fetch` /
    `transport_fetch_tls`).
  - RFC 5452 reply acceptance, TC→TCP-53 fallback (from taar 0.4.0), empty-host
    rejection, and an IPv4-literal fast path that skips DNS entirely.
  - Linux socket primitives moved off hardcoded x86_64 syscall numbers onto
    arch-dispatched `sys_*` wrappers (`sys_openat` in place of x86-only
    `open(2)`) — aarch64 correctness for free.
- **Default User-Agent `whirl/0.5.3` → `whirl/0.6.5`** (`src/http.cyr`). It had
  been stale since 0.5.3 and misreported the version on the wire. `-A` /
  `--user-agent` still overrides it; no test asserts the value.
- **Vendored stdlib snapshot re-cut against 6.5.35.** `lib/` was rebuilt from
  scratch (`rm -rf lib && cyrius lib sync && cyrius deps`) rather than overlaid,
  which prunes 37 undeclared modules that had accumulated from the 6.2.x era —
  including `lib/agnosys.cyr`, which exists in no 6.4.x or 6.5.x snapshot at
  all. `cyrius.lock` 98 → 61 entries; the `./lib/ shadows version-pinned …`
  warning (9 stale modules: `sandhi`, `mabda`, `sankoch`, `patra`, `yukti`,
  `vani`, `sakshi`, `ganita`, `niyama`) is gone. `lib/` is gitignored, so only
  the lock appears in the diff.

### Fixed (inherited from the toolchain, no whirl code change)
- **Silent HTTPS body truncation on the `tls_native` backend.** 6.4.25's
  `tls_native_read` returned `TLS_ERR_BUFFER_FULL` — a *negative* — when a
  decrypted record exceeded the caller's remaining buffer. whirl's read loop
  treats any `n <= 0` as clean EOF (`src/transport.cyr`), so a truncated body
  was reported as a **successful** fetch. Reachable as the 256 KB response cap
  fills and the remaining ask drops below one 16 KB record. 6.5.35 adds a ctx
  read-hold (`TLS_CTX_OFF_READ_HOLD*`) and returns a partial read instead.
  Applies wherever `tls_native` is the active backend — the AGNOS path always
  (it calls `tls_native_*` directly since 0.6.3), and the Linux path whenever
  libssl.so.3 is absent and the facade falls back to native.

### Performance
- **Linux binary 13,935,360 → 2,013,744 bytes (−85.6%)**; static data
  12,980,976 → 726,752 (−94.4%). AGNOS binary 2,002,352 bytes. Attributed to
  the **toolchain pin alone**, verified by experiment: holding `lib/` and
  `cyrius.lock` fixed at the 0.6.4 snapshot and changing only the pin reproduces
  2,013,744 bytes exactly. The `lib/` prune is hygiene, not the cause.

### Validated
- `cyrius build` (Linux) and `cyrius build --agnos` both `OK`; the two images
  differ, so the `#ifdef CYRIUS_TARGET_AGNOS` arm is genuinely taken.
- `cyrius test` → **52 passed, 0 failed** (13 groups: url, http framing, links,
  path-normalize).
- Live over the new stack: `http://example.com` and `https://example.com` both
  return `HTTP/1.1 200 OK`, exit 0.
- **TLS still fails closed**: a *reachable* local `openssl s_server` presenting a
  self-signed cert on `127.0.0.1:18443` is rejected (exit 9), while
  `https://example.com` succeeds. (The usual `*.badssl.com` probes are not
  reachable from this network — a valid-cert control against `badssl.com` also
  fails — so they were not used as evidence.)

### Not validated here
- **AGNOS runtime.** Both `--agnos` results above are **compile-only**; the
  `#ifdef CYRIUS_TARGET_AGNOS` arms are not executed. The QEMU smoke needs a
  re-run against a re-staged 0.6.5 `rootfs/bin/whirl`.
- **CI on a fresh checkout.** Every local build resolves taar through
  `path = "../taar"`; only a real CI run exercises the `git`+`tag` path this
  release fixes.
- **taar's TC→TCP-53 fallback on AGNOS** — no executed coverage anywhere; the
  QEMU smoke will not reach it (example.com's A RRset never sets TC).
- **Iron on archaemenid** — still open, unchanged by this cut.

### Known latent (found while verifying; deliberately not fixed here)
- **CI never compiles the AGNOS arm.** `.github/workflows/` has no `--agnos`
  step, so a hard break inside an agnos-only block lands green. `yo` gates this;
  whirl should adopt it in its own commit.
- `transport_fetch`'s `taar_tcp_send(fd, req, reqlen)` discards the return and
  never loops on a partial write. Reachable with a large `-d @file` body; real
  exposure is the AGNOS backend (`sock_send`#48 may accept `< len`). The TLS
  path is unaffected — `tls_write` / `tls_native_write` already send-all.
- `_agnos_ca_hook` (`src/transport.cyr`) may now be redundant: the upstream
  `tls_native_set_ca_system` agnos-ABI defect it works around was fixed at
  cyrius v6.2.23 and that fix is in the vendored snapshot. Needs its own
  investigation on real agnos before removal.
- `-L https://github.com` fails with `whirl: malformed chunked body` (exit 9) on
  both a taar-0.3.1 baseline and this build — pre-existing, unrelated.

## [0.6.4] — 2026-07-08 (validation re-cut — HTTPS confirmed under mirshi)

### Validated
- **HTTPS under mirshi confirmed working** — no whirl code change vs 0.6.3. The transient
  HTTPS-under-mirshi segfault seen during 0.6.3 bring-up was root-caused to a NULL-deref in
  the **stale pre-6.4.25 sigil** snapshot whirl's old vendored `lib/` carried (heap
  crypto-scratch `mmap` returned 0, zeroed unchecked → SIGSEGV `faultaddr=0`). The 6.4.25
  sigil (static crypto banks) already fixes it. Confirmed: whirl HTTPS fetches over **both**
  mirshi (`--root <ca> --net-allow`) and the real agnos kernel. No mirshi patch / cyrius
  issue required.

## [0.6.3] — 2026-07-08 (AGNOS build under cyrius 6.4.x — fdlopen → tls_native; toolchain 6.4.25)

### Changed
- **Toolchain pin `6.2.6` → `6.4.25`** (latest cyrius). Clears the stale-pin drift; the
  build fix below is mandated by 6.4.x's stricter reachable-undef gate — 6.2.6 tolerated
  the unreachable `fdlopen_*` refs, 6.4.x refuses to emit a binary with them.
- **stdlib list gains `dynlib` + `fdlopen`.** cyrius 6.4.x resolves the `tls` facade's
  libssl.so.3-bridge `fdlopen_*` refs from the explicit include list (no longer
  auto-pulled via tls's transitive requires), so the **Linux** build needs them named or
  it fails reachable-undef. On `--agnos` they compile (Linux path is
  `#ifdef CYRIUS_TARGET_LINUX`-gated) and stay unreachable (native TLS path) → DCE'd.

### Fixed — AGNOS build under cyrius 6.4.x (fdlopen reachable-undef)
- **`cyrius build --agnos` no longer fails on `fdlopen_*` reachable-undef.** On the
  6.4.x toolchain the `lib/tls.cyr` facade's `tls_connect*` verbs pull in
  `tls_connect_alloc → _tls_init → fdlopen_init_full` — the libssl.so.3 dynamic-loader
  bridge (fdlopen bootstraps ld.so to `dlopen` glibc). AGNOS binaries are STATIC (no
  ld.so, no fdlopen), so those symbols were both unbuildable (`refusing to emit binary
  with 4 reachable undefined function(s)`) and structurally unusable. The agnos HTTPS
  path now calls the sovereign `tls_native_*` API directly (`_agnos_tls_native_connect`:
  `tls_native_new_client` → CA roots via the agnos-ABI `_agnos_ca_hook` →
  `tls_native_connect`, chain+hostname fail-closed), returning a native-backed shim so
  the shared `tls_read/write/close` still drive it. fdlopen is now unreachable on
  `--agnos` and DCE-eliminated; the Linux path is byte-identical (all changes are
  `#ifdef CYRIUS_TARGET_AGNOS`-guarded). Rounds out the net-tools (yo + dig) in the
  agnos-dev docker image.

### Validated on AGNOS (QEMU + KVM real kernel, virtio-net + SLIRP)
- **HTTP and HTTPS both PASS** with the rebuilt binary — `whirl https://example.com`
  fetched the real Example Domain page (tls_native over taar, cert-verified) over the
  sovereign stack. Also runs under mirshi (`--net-allow`): HTTP over the emulated net
  band PASS. (HTTPS *under mirshi* segfaults inside cyrius `tls_native_connect` — a
  mirshi net-band emulation gap, NOT a whirl issue; the identical binary does HTTPS
  fine on the real kernel.)

## [0.6.2] — 2026-06-23 (AGNOS QEMU validation + HTTPS CA fix + kernel-leased resolver)

### Changed
- **AGNOS DNS resolution prefers the kernel-leased on-subnet resolver** (via **taar
  0.3.1**, dep bumped 0.3.0 → 0.3.1). `taar_resolve_ipv4` now consults the new agnos
  `net_config(3)`#61 syscall (the DHCP option-6 resolver) before the off-subnet
  `8.8.8.8` fallback. The off-subnet fallback needs working gateway routing the kernel
  can't guarantee on real iron — it froze `whirl https://google.com` on archaemenid
  (the binary exec'd and resolved into the void). The leased resolver is on-subnet +
  directly reachable. Linux is unchanged. **Requires agnos ≥ 1.45.16.**

### Validated on AGNOS (QEMU + KVM, virtio-net + SLIRP)
- **whirl runs on agnos end-to-end** — booted a production kernel with the staged
  rootfs (`/bin/whirl`) and fetched **real example.com pages over the sovereign
  stack**: exec-from-disk (1.1 MB binary, ring 3) → taar DNS (`udp_*`#51-54) →
  `sock_connect`#47 → HTTP framing → body. **HTTP and HTTPS both PASS.** Harness:
  `agnos/scripts/whirl-smoke.sh`.

### Fixed — HTTPS on AGNOS (the 0.6.1 path didn't actually work)
- 0.6.1 claimed HTTPS-on-agnos "correct-by-construction"; QEMU testing proved it
  failed: cyrius's `tls_native_set_ca_system` opens the CA bundle with the **Linux**
  `sys_open(path, flags, mode)` ABI, but agnos `sys_open` is `(name, namelen, flags)`
  → `namelen=0` → the trust store never loads → fail-closed handshake. (A verify-none
  handshake completes fine on agnos, isolating the fault to trust-root loading — the
  `set_transport`-over-taar path itself is correct.)
- **`_agnos_ca_hook`** (`src/transport.cyr`, `#ifdef CYRIUS_TARGET_AGNOS`): loads the
  staged `/etc/ssl/cert.pem` with the correct agnos ABI and installs it via
  `tls_native_set_ca_bundle` through `tls_connect_with_ctx_hook` — fail-closed cert +
  hostname verification now passes on agnos. Stopgap until the cyrius fix lands (filed
  `cyrius/docs/development/issues/2026-06-18-tls-native-set-ca-system-agnos-sys-open-abi.md`).
- Requires the CA bundle staged on the agnos-fs — wired into `agnos/scripts/stage-tools.sh`.
- Linux unchanged (the `#ifndef` path still uses plain `tls_connect`; HTTPS regression green).

## [0.6.1] — 2026-06-18 — HTTPS on AGNOS (tls_native transport hook)

Closes the `https://` path on agnos. On Linux, tls_native does raw `sys_read`/
`sys_write` on the real socket fd — but taar's agnos TCP "fd" is a sentinel (the
real conn_id lives in a taar module global), so the default path can't route.

### Added
- **`tls_native_set_transport(&taar_tcp_recv, &taar_tcp_send, 0)`** in
  `transport_fetch_tls`, under `#ifdef CYRIUS_TARGET_AGNOS` — installs taar's TCP
  recv/send as tls_native's transport vtable (the v6.2.4 "Option C" hook). The
  per-conn handle whirl passes to `tls_connect` is forwarded to the leaf helpers,
  but taar's recv/send read the active conn from their own global, so any handle
  works. `now_fn = 0` keeps the agnos default (`_tn_now_unix` → `sys_time_unix`#46)
  for cert-window validation — **fail-closed cert + hostname verification is
  unchanged on agnos**.

### Notes
- Zero new cyrius/kernel surface: `tls_native_set_transport` (cyrius v6.2.4) and
  `sys_time_unix`#46 (v6.2.3) are both ≤ the pinned 6.2.6. Linux is untouched
  (the `#ifdef` is agnos-only; the default raw-fd path still serves Linux).

### Verified
- **Linux**: HTTPS regression unchanged (example.com fetched; `expired.badssl.com`
  fail-closed). 52 unit assertions green.
- **AGNOS**: compiles clean — `tls_native_set_transport` + `&taar_tcp_recv` /
  `&taar_tcp_send` resolve. End-to-end `https://` is correct-by-construction
  (transport vtable + matching read/write signatures + agnos cert clock); iron
  validation on archaemenid is 0.6.2.

## [0.6.0] — 2026-06-18 — HTTP on AGNOS (sovereign backend)

whirl's plain-HTTP path now runs over the **AGNOS kernel's own network stack** —
no POSIX `socket()`, no Linux syscall numbers anywhere in the agnos build. The
transport rides **taar 0.3.0**'s sovereign backend; the rest of whirl's I/O was
made target-agnostic so the whole tool compiles + behaves correctly on agnos.

### Added
- **`[deps.taar]` → 0.3.0** — taar's AGNOS backend (TCP over `sock_connect`#47 /
  `sock_send`#48 / `sock_recv`#49 / `sock_close`#50; DNS over `udp_*`#51-54;
  entropy via `getrandom`#45). `transport_fetch` needed **zero** changes — the
  `taar_tcp_*` / `taar_resolve_ipv4` API is identical across Linux and agnos.
- **AGNOS build target** — `CYRIUS_TARGET_AGNOS=1 cyrius build src/main.cyr`
  emits an agnos ring-3 binary (1.10 MB). The full stack (HTTP framing, links,
  robots, tls) compiles for agnos.

### Changed (portable I/O — correctness on agnos)
- `_puts` / `_eputs` / `_eput_int` now use the **`sys_write`** wrapper (raw
  `syscall(1,…)` is Linux-only; agnos's syscall ABI differs — `1` isn't `write`).
- `_sleep_ms` → chrono **`sleep_ms`** (was raw `nanosleep`#35).
- `-d @file` → portable **`file_read_all`** (io); `-d @-` stdin + `--retry` read
  via the **`sys_read`** wrapper.
- `_mkdir` and `output_file_size` carry a minimal `#ifdef CYRIUS_TARGET_AGNOS`
  branch (the `sys_mkdir` / `sys_stat` signatures differ; agnos size via
  `sys_stat` STAT_SIZE). `-C` append: Linux true `O_APPEND`; agnos read-modify-
  write (no `O_APPEND`/flock in the frozen FS surface; ≤1 MB resume cap there).

### Verified
- **Linux**: build + **52** unit assertions + live regression (HTTP, HTTPS w/
  cert verify, `-C` resume → reassembled, `-d @file`, `--retry`) — no behavior
  change from the portable-I/O refactor.
- **AGNOS**: compiles clean (no undefined-function warnings; `sys_sock_*` /
  `sys_udp_*` / `sys_getrandom` / `sys_stat` / `sys_mkdir` resolve). Iron
  validation on archaemenid (`whirl http://… ` over the sovereign stack) is the
  0.6.x roadmap step.

### Still ahead
- **0.6.1**: HTTPS on agnos — the taar TCP "fd" is a sentinel there, so
  tls_native's default raw-fd read/write won't route; wire
  `tls_native_set_transport(read, write, now)` → `taar_tcp_recv`/`send`.
- Iron burn + curl parity benchmark (latency / RSS / binary size).

## [0.5.3] — 2026-06-18 — polish (curl/wget flag round-out)

### Added
- **`-A UA` / `--user-agent UA`** — override the `User-Agent` (default `whirl/<ver>`). New `http_set_user_agent`.
- **`-i`** — include the response status line + headers in the output (verbatim response).
- **`-I`** — HEAD request (headers only; method override + implies header output).
- **`-f`** — fail on HTTP ≥ 400: suppress the body, report `whirl: HTTP <code>`, exit **22** (curl-compatible).
- **`-d @file` / `-d @-`** — read the request body from a file or stdin (≤ 256 KB). **`--data-binary`** added (same loader, raw body).
- **robots.txt `Allow:` precedence** — `-r` now parses `Allow:` as well as `Disallow:` and applies RFC 9309 longest-match specificity (a tie resolves to Allow). New `_robots_dup`; `_robots_parse`/`_robots_load`/`_robots_blocked` carry a parallel allow/disallow flag array.

### Validated
- Live (postman-echo / example.com): `-A` echoed; `-i` emitted status+headers; `-I` returned headers only; `-f` on a 404 → exit 22, 0 body bytes; `-d @file` and `-d @-` echoed the body. **Allow precedence proven on `en.wikipedia.org`** — `/w/load.php?…` saved (matches the longer `Allow: /w/load.php?`) while `/w/index.php?…` and `/w/rest.php/…` blocked (only `Disallow: /w/`). 52 unit assertions green.

## [0.5.2] — 2026-06-18 — resume (-C)

### Added
- **`-C`** — resume a partial download. When the `-o`/`-O` output file already exists, whirl sends `Range: bytes=<size>-` and:
  - **206 Partial Content** → appends the remainder (`output_append`),
  - **200 OK** (server ignores Range) → overwrites with the full body,
  - **416 Range Not Satisfiable** → reports "already complete".
  Resume applies to the first hop only (a redirect falls back to a full GET). New `output_file_size` (`lseek` SEEK_END) + `_build_range_header`.
- Live-validated: example.com 559 B → truncated to 300 B → `-C` → "resumed at 300 bytes" → reassembled to 559 B (valid tail); `Range: bytes=N-` confirmed sent via postman-echo; 200-overwrite path confirmed.

## [0.5.1] — 2026-06-18 — -r niceties

### Added / Changed
- **Directory-tree mirroring** — `-r` saves each resource to a path tree under cwd (`/docs/g.html` → `docs/g.html`, creating dirs; `/` or `/d/` → `…/index.html`) instead of flat `a_b.html` names.
- **`../` / `.` path normalization** (RFC 3986 §5.2.4) — new `links_path_normalize`; relative + root-relative links are normalized before fetch/dedup (6 unit tests).
- **robots.txt** — `-r` fetches `/robots.txt` and honors `Disallow` for `User-agent: *`; blocked paths are skipped.
- **Protocol-relative links** (`//host/path`) now resolve to scheme + host (→ cross-host, filtered) instead of being mis-saved as a base-host path.
- **52** unit assertions. Live: info.cern.ch saved a nested tree; the Wikipedia crawl honored robots (`/w/…` blocked) and filtered cross-host (`upload.wikimedia.org`).

## [0.5.0] — 2026-06-18 — wget side (-O / --retry / -r)

### Added
- **`-O`** — save the body to a filename derived from the URL path (last segment; `index.html` for `/` or a trailing slash). New `url_filename(path)`.
- **`--retry N`** — retry transient connection failures N times with linear backoff (`200·attempt` ms).
- **`-r` recursive fetch** (`-l N` depth, default 1) — `src/links.cyr` extracts `href`/`src` values; the crawl resolves them (absolute / root-relative / relative), **bounds to the same host**, dedups visited, caps at 64 fetches, and saves each resource to a flat file (`/a/b.html` → `a_b.html`). Cross-host / `#`-fragment / `mailto:` links are skipped.
- **46** unit assertions (links extraction + `url_filename`). Live-validated: `-O https://example.com` → `index.html`; `--retry 2` on a bad host retries then fails; `-r http://info.cern.ch` saved `index.html` + `hypertext_WWW_TheProject.html` (same-host relative link followed, cross-host filtered).

### Still ahead
- `-r` niceties: directory-tree mirroring (vs flat names), `robots.txt`, `../` path normalization.
- resume (`-C`), `--data-binary` / stdin body.
- AGNOS socket backend (taar `#ifdef` + tls_native `set_transport`).

## [0.4.0] — 2026-06-18 — methods + bodies

### Added
- **`-X METHOD`** — arbitrary request method (default GET, or POST when `-d` is given).
- **`-d DATA`** — request body → POST + `Content-Length` + default `Content-Type: application/x-www-form-urlencoded`.
- **`-H 'Header: value'`** — repeatable custom headers; a caller `Content-Type` overrides the default.
- `http.cyr` generalized to `http_build_request(method, host, path, hdrs, nhdrs, body, bodylen, …)`; `http_build_get` is now a thin wrapper. Redirects (`-L`) follow as **GET with the body dropped** (the 301/302/303 norm); custom headers persist across hops.
- **Validated live over HTTPS** (postman-echo): `-d` POST echoed as form data, `-H` header echoed back, `-X DELETE` reached the delete endpoint. **37** unit assertions (6 new for request build + custom headers).

## [0.3.0] — 2026-06-18 — HTTPS + redirect UX

### Added
- **HTTPS** (`src/transport.cyr` `transport_fetch_tls`): TLS session over taar's TCP
  socket via the stdlib `tls_connect`/`tls_read`/`tls_write`/`tls_close`. The
  `tls_native` engine verifies the cert chain + hostname **fail-closed** (CVE-18) —
  `https://expired.badssl.com` is rejected. Sovereign: tls_native's default raw
  read/write on the fd is used; the libssl/`fdlopen` fallback is DCE'd out.
- `main.cyr` routes `https://` (and https redirect targets, with `-L`) to the TLS path.
- **Opt-in deps** (vendored via `cyrius lib sync`, wired into CI): `chrono` / `ct` /
  `keccak` / `random` / `bayan` / `sigil` / `tls_native` / `tls`.
- **Redirect UX**: a bare 3xx without `-L` now prints `whirl: <code> redirect -> <loc>
  (use -L to follow)` to stderr (stdout stays clean) instead of a silent empty body.

### Validated
- `whirl https://example.com` fetches end-to-end (handshake + cert verify + GET);
  `-o FILE` works. Bad-cert host fails closed.

### Still ahead
- POST (`-d`), arbitrary methods (`-X`), custom headers (`-H`).
- AGNOS socket backend (taar's socket is Linux-only; tls_native's `set_transport`
  wires over taar's agnos socket there).

## [0.2.0] — 2026-06-18 — HTTP/1.1 GET MVP (over taar)

whirl fetches real HTTP end-to-end. The transport is sovereign raw-syscall over
the **taar** substrate (no stdlib net): taar's DNS + TCP under whirl's own HTTP
framing — the option chosen for the family's lean per-backend posture.

### Added
- **`src/url.cyr`** — http/https URL parse (scheme / host / port / path; default 80/443; rejects bad scheme / empty host / port > 65535).
- **`src/http.cyr`** — HTTP/1.1 request build + response parse: status code, body offset, case-insensitive header lookup, Content-Length, chunked detect + decode.
- **`src/transport.cyr`** — resolve (`taar_resolve_ipv4`) + TCP connect/send/recv (`taar_tcp_*`) with a recv timeout. Sovereign, no `lib/net.cyr`.
- **`src/cli.cyr`** (`<url>` / `-o FILE` / `-L` / `-h`) + **`src/output.cyr`** (stdout or file via `file_write_all`).
- `main.cyr` wiring with redirect following (`-L`, up to 10 hops).
- **`[deps.taar]`** — whirl is taar's third consumer; pins `taar` **0.2.0** (socket + dns).
- `tests/whirl.tcyr` → **31 assertions** (URL + HTTP framing).

### Validated
- Live: `whirl http://neverssl.com` fetches the page to stdout and via `-o FILE`.

## [0.1.0] — 2026-06-18 — scaffold

### Added
- Repo skeleton mirroring the network-tools family (`yo` / `dig` / `taar`): `cyrius.cyml` (pin 6.2.6), `VERSION`, `LICENSE` (GPL-3.0-only), `README.md`, `CLAUDE.md`, `.gitignore`.
- CI + release workflows using the upstream `install.sh` toolchain pattern from the start (lays out `~/.cyrius/versions/<v>/` — avoids the hand-rolled curl+cp `cyrius deps` pin-check failure).
- `docs/development/roadmap.md` (MVP scope, backlog, v1.0 criteria, and the **AGNOS call surface** — the syscalls/peer functions whirl's agnos backend binds) + `docs/development/state.md`.
- Compilable `src/main.cyr` stub (prints usage; transport WIP) + `src/test.cyr` entry.
