#!/usr/bin/env python3
"""whirl behavioral test suite — end-to-end checks against a real binary.

Complements tests/whirl.tcyr, which covers pure logic (URL parse, HTTP framing,
link extraction). The defects fixed in 0.6.6 all live in the *interaction*
between the CLI, the transport and the filesystem, so none of them are reachable
from a pure-logic suite: they need a real server that answers adversarially, and
a real binary with a real working directory.

Python because Cyrius has no scripting/test-harness spinoff yet. When it does,
this should move over — nothing here needs Python specifically, it just needs a
socket server, a subprocess and a scratch directory.

    usage: python3 tests/behavior.py <whirl-binary> [--baseline <old-binary>]
                                     [--workdir DIR] [--keep]

Without --baseline, every assertion runs against <whirl-binary> alone: these are
the checks that must hold for the build to ship, and they are what CI runs.

With --baseline pointing at an older binary, each fix additionally runs as a
*paired* test: the defect is first reproduced on the old binary, so a check that
has silently stopped exercising the vulnerable path shows up as a failed control
rather than a false pass. That pairing is what makes these fixes trustworthy;
use it when you have an older binary to hand.

Controls are tagged with the release that fixed the defect, and the baseline's
version is read off the `User-Agent` it puts on the wire. A control whose fix
the baseline already contains is SKIPPED, not failed — otherwise every future
release would report phantom failures for every fix older than its baseline.
An unknown baseline version runs every control, which is the safe direction.

Exit status: 0 if every check passed, 1 otherwise.
"""

import argparse
import os
import resource
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

# ---------------------------------------------------------------- infrastructure

_NEXT_PORT = [20100]


def newport():
    """A fresh port per server, so a lingering thread never collides."""
    _NEXT_PORT[0] += 1
    return _NEXT_PORT[0]


def serve(port, handler, n=8):
    """Answer up to `n` connections on `port` with `handler(conn, request_text)`."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    s.listen(16)
    s.settimeout(15)

    def loop():
        for _ in range(n):
            try:
                conn, _addr = s.accept()
            except Exception:
                break
            try:
                handler(conn, conn.recv(8192).decode("latin1"))
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass
        try:
            s.close()
        except Exception:
            pass

    threading.Thread(target=loop, daemon=True).start()


class Runner:
    def __init__(self, workdir):
        self.workdir = workdir

    def __call__(self, binary, args, tag, timeout=25):
        """Run `binary` in a clean subdirectory; return (rc, stdout, stderr, dir)."""
        d = os.path.join(self.workdir, tag)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)
        try:
            p = subprocess.run([binary] + args, cwd=d, capture_output=True, timeout=timeout)
            return (p.returncode,
                    p.stdout.decode("latin1", "replace"),
                    p.stderr.decode("latin1", "replace"),
                    d)
        except subprocess.TimeoutExpired:
            return -99, "", "TIMEOUT", d


class Report:
    def __init__(self, baseline_version=None):
        self.checks = []
        self.skipped = 0
        # (major, minor, patch) of the --baseline binary, or None. A control is
        # only meaningful against a baseline OLDER than the release that fixed
        # the defect: run against a newer one it cannot reproduce, and would
        # report a phantom failure on every future release.
        self.baseline_version = baseline_version

    def check(self, name, ok, detail=""):
        self.checks.append((name, ok))
        print(("  PASS  " if ok else "  FAIL  ") + name + (("   :: " + detail) if detail else ""))

    def control(self, name, ok, fixed_in, detail=""):
        """Assert the baseline binary really did exhibit the defect.

        A failed control does not mean the shipping binary is broken — it means
        the check has stopped exercising the path it was written for, so the
        corresponding PASS proves less than it appears to. That is a silent
        false pass, so it counts as a failure.

        `fixed_in` is the release that closed the defect. Against a baseline at
        or after it the control is skipped rather than failed: the baseline is
        simply already fixed, which is information, not a regression.
        """
        if self.baseline_version is not None and self.baseline_version >= fixed_in:
            self.skipped += 1
            print("  skip  %s   :: baseline %s already has the %s fix"
                  % (name, ver_str(self.baseline_version), ver_str(fixed_in)))
            return
        self.checks.append((name, ok))
        print(("  CTRL  " if ok else "  FAIL  ") + name + (("   :: " + detail) if detail else ""))

    def summary(self):
        passed = sum(1 for _n, ok in self.checks if ok)
        total = len(self.checks)
        extra = ("  (%d control(s) skipped: baseline already fixed)" % self.skipped) if self.skipped else ""
        print("\n==== %d/%d checks passed ====%s" % (passed, total, extra))
        return passed == total


def ver_str(v):
    return ".".join(str(x) for x in v)


def probe_version(run, binary):
    """Learn a binary's version from the User-Agent it puts on the wire.

    Self-describing, and it needs no flag the older binaries do not have: whirl
    has sent `User-Agent: whirl/<version>` by default since 0.6.5. Returns a
    (major, minor, patch) tuple, or None if it could not be determined (in which
    case every control runs, which is the safe direction).
    """
    seen = []
    p = newport()
    serve(p, h_ok(seen))
    run(binary, ["http://127.0.0.1:%d/" % p], "probe")
    for req in seen:
        for line in req.splitlines():
            if line.lower().startswith("user-agent:") and "whirl/" in line:
                raw = line.split("whirl/", 1)[1].strip()
                parts = raw.split(".")
                try:
                    return tuple(int(x) for x in parts[:3])
                except ValueError:
                    return None
    return None


# ---------------------------------------------------------------- shared handlers

def h_ok(seen=None, body=b"hi"):
    def h(conn, req):
        if seen is not None:
            seen.append(req)
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
    return h


def h_redirect_to(port, path="/steal"):
    def h(conn, _req):
        conn.sendall(("HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:%d%s\r\n"
                      "Content-Length: 0\r\n\r\n" % (port, path)).encode())
    return h


def mirror_dir(d, port):
    """Where -r mirrors 127.0.0.1:<port> from cwd `d`: ./127.0.0.1:PORT/ (0.7.2+)."""
    return os.path.join(d, "127.0.0.1:%d" % port)


def mirrored(d, port, name):
    """Bytes of a crawled file: the per-host directory first (0.7.2+), else the
    cwd, where binaries before 0.7.2 wrote it. b"" when neither exists."""
    for f in (os.path.join(mirror_dir(d, port), name), os.path.join(d, name)):
        if os.path.exists(f):
            return open(f, "rb").read()
    return b""


# ---------------------------------------------------------------- the checks

def check_path_traversal(run, rep, new, old, marker, marker2):
    """0.6.6: a crawled page must not be able to write outside the crawl directory."""
    print("\n[1] -r path traversal -> remote arbitrary file write")

    def make(port):
        def h(conn, req):
            if "robots.txt" in req:
                conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
                return
            if "pwned" in req:
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nPWNED")
                return
            # Two escapes: a "../" ladder, and the "//" form that survives a
            # single leading-slash strip as an absolute path.
            body = ('<a href="http://127.0.0.1:%d/../../../..%s">a</a>'
                    '<a href="http://127.0.0.1:%d/%s">b</a>' % (port, marker, port, marker2)).encode()
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
        return h

    def escaped():
        return [f for f in (marker, marker2) if os.path.exists(f)]

    def clean():
        for f in (marker, marker2):
            if os.path.exists(f):
                os.remove(f)

    if old:
        clean()
        p = newport()
        serve(p, make(p))
        run(old, ["-r", "-l", "1", "http://127.0.0.1:%d/" % p], "trav_baseline")
        rep.control("baseline writes outside cwd", bool(escaped()), (0, 6, 6), str(escaped()))

    clean()
    p = newport()
    serve(p, make(p))
    _rc, _o, err, _d = run(new, ["-r", "-l", "1", "http://127.0.0.1:%d/" % p], "trav")
    leaked = escaped()
    clean()
    rep.check("traversal blocked", not leaked,
              err.strip().replace("\n", " | ")[:150] if not leaked else "ESCAPED: %s" % leaked)


def check_crlf_injection(run, rep, new, old):
    """0.6.6: a Location with bare LFs must not splice headers into the next request."""
    print("\n[2] CRLF injection via redirect Location")

    def make(port, seen):
        def h(conn, req):
            if req.startswith("GET /go"):
                conn.sendall(("HTTP/1.1 302 Found\r\n"
                              "Location: http://127.0.0.1:%d/a HTTP/1.1\nHost: x\nX-Injected: yes\n\r\n"
                              "Content-Length: 0\r\n\r\n" % port).encode())
                return
            seen.append(req)
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
        return h

    if old:
        seen = []
        p = newport()
        serve(p, make(p, seen))
        run(old, ["-L", "http://127.0.0.1:%d/go" % p], "crlf_baseline")
        rep.control("baseline injects a header", any("X-Injected" in r for r in seen), (0, 6, 6))

    seen = []
    p = newport()
    serve(p, make(p, seen))
    _rc, _o, err, _d = run(new, ["-L", "http://127.0.0.1:%d/go" % p], "crlf")
    rep.check("injected Location rejected", not any("X-Injected" in r for r in seen),
              err.strip()[:110])


def check_credential_replay(run, rep, new, old):
    """0.6.6: credentials must not follow a redirect to another origin."""
    print("\n[3] Authorization replay on cross-origin redirect")

    if old:
        seen = []
        a, b = newport(), newport()
        serve(a, h_redirect_to(b))
        serve(b, h_ok(seen))
        run(old, ["-L", "-H", "Authorization: Bearer SECRET", "http://127.0.0.1:%d/x" % a],
            "cred_baseline")
        rep.control("baseline leaks the credential", any("SECRET" in r for r in seen), (0, 6, 6))

    seen = []
    a, b = newport(), newport()
    serve(a, h_redirect_to(b))
    serve(b, h_ok(seen))
    run(new, ["-L", "-H", "Authorization: Bearer SECRET", "http://127.0.0.1:%d/x" % a], "cred")
    rep.check("credential dropped cross-origin", not any("SECRET" in r for r in seen))

    # The complement: the fix must not strip credentials it has no reason to.
    seen = []
    a = newport()
    serve(a, h_ok(seen))
    run(new, ["-H", "Authorization: Bearer KEEP", "http://127.0.0.1:%d/x" % a], "cred_same")
    rep.check("credential kept when no redirect", any("KEEP" in r for r in seen))


def check_relative_location(run, rep, new, old):
    """0.6.6: -L must follow a schemeless Location (RFC 9110 permits one)."""
    print("\n[4] relative Location is followed")

    def h(conn, req):
        if req.startswith("GET /docs "):
            conn.sendall(b"HTTP/1.1 301 Moved\r\nLocation: /docs/\r\nContent-Length: 0\r\n\r\n")
            return
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nPAYLOAD-OK")

    if old:
        p = newport()
        serve(p, h)
        _rc, out, _e, _d = run(old, ["-L", "http://127.0.0.1:%d/docs" % p], "rel_baseline")
        rep.control("baseline fails to follow", "PAYLOAD-OK" not in out, (0, 6, 6), repr(out[:40]))

    p = newport()
    serve(p, h)
    rc, out, _e, _d = run(new, ["-L", "http://127.0.0.1:%d/docs" % p], "rel")
    rep.check("relative Location followed", "PAYLOAD-OK" in out, "rc=%d %r" % (rc, out[:40]))


def check_truncation(run, rep, new, old):
    """0.6.6: a body short of its Content-Length must not exit 0."""
    print("\n[5] short body vs Content-Length must not exit 0")

    def h(conn, _req):
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5000\r\n\r\n" + b"A" * 100)
        conn.close()

    if old:
        p = newport()
        serve(p, h)
        rc, _o, _e, _d = run(old, ["http://127.0.0.1:%d/f" % p], "trunc_baseline")
        rep.control("baseline exits 0 on truncation", rc == 0, (0, 6, 6), "rc=%d" % rc)

    p = newport()
    serve(p, h)
    rc, _o, err, _d = run(new, ["http://127.0.0.1:%d/f" % p], "trunc")
    rep.check("truncation reported as failure", rc != 0, "rc=%d %s" % (rc, err.strip()[:100]))


def check_crawl_dechunk(run, rep, new, old):
    """0.6.6: -r must save the decoded body, not the chunk framing."""
    print("\n[6] -r saves the decoded body")

    def h(conn, req):
        if "robots" in req:
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return
        conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
                     b"5\r\nHELLO\r\n5\r\nWORLD\r\n0\r\n\r\n")

    if old:
        p = newport()
        serve(p, h)
        _rc, _o, _e, d = run(old, ["-r", "-l", "0", "http://127.0.0.1:%d/p.html" % p], "chunk_baseline")
        got = mirrored(d, p, "p.html")
        rep.control("baseline writes raw chunk framing", b"5\r\n" in got, (0, 6, 6), repr(got[:28]))

    p = newport()
    serve(p, h)
    _rc, _o, _e, d = run(new, ["-r", "-l", "0", "http://127.0.0.1:%d/p.html" % p], "chunk")
    got = mirrored(d, p, "p.html")
    rep.check("decoded body written", got == b"HELLOWORLD", repr(got[:28]))


def check_body_file(run, rep, new, old):
    """0.6.6: -d @missing must not silently degrade to a bodyless GET."""
    print("\n[7] -d @missing-file must not silently degrade to GET")

    if old:
        seen = []
        p = newport()
        serve(p, h_ok(seen))
        rc, _o, _e, _d = run(old, ["-d", "@/nonexistent/nope", "http://127.0.0.1:%d/x" % p],
                             "body_baseline")
        rep.control("baseline sends a bodyless request", bool(seen) and rc == 0, (0, 6, 6), "rc=%d" % rc)

    seen = []
    p = newport()
    serve(p, h_ok(seen))
    rc, _o, err, _d = run(new, ["-d", "@/nonexistent/nope", "http://127.0.0.1:%d/x" % p], "body")
    rep.check("missing body file is an error", rc == 2 and not seen,
              "rc=%d %s" % (rc, err.strip()[:70]))


def check_regressions(run, rep, new):
    """The fixes above must not break ordinary transfers."""
    print("\n[7b] regressions: ordinary transfers still work")

    p = newport()
    serve(p, h_ok(body=b"hello world"))
    rc, out, _e, _d = run(new, ["http://127.0.0.1:%d/" % p], "reg_plain")
    rep.check("plain 200 fetch", rc == 0 and out == "hello world", "rc=%d %r" % (rc, out[:30]))

    def h_chunked(conn, _req):
        conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
                     b"3\r\nabc\r\n3\r\ndef\r\n0\r\n\r\n")

    p = newport()
    serve(p, h_chunked)
    rc, out, _e, _d = run(new, ["http://127.0.0.1:%d/" % p], "reg_chunked")
    rep.check("chunked fetch to stdout", rc == 0 and out == "abcdef", "rc=%d %r" % (rc, out[:30]))

    # -I sets Content-Length for a body that is legitimately absent: the
    # truncation check must not fire on it.
    p = newport()
    serve(p, h_ok(body=b"hello world"))
    rc, out, _e, _d = run(new, ["-I", "http://127.0.0.1:%d/" % p], "reg_head")
    rep.check("-I not treated as truncated", rc == 0 and "200 OK" in out,
              "rc=%d %r" % (rc, out[:40]))

    # -o must write the body to the named file.
    p = newport()
    serve(p, h_ok(body=b"filebody"))
    rc, _o, _e, d = run(new, ["-o", "out.txt", "http://127.0.0.1:%d/" % p], "reg_outfile")
    f = os.path.join(d, "out.txt")
    got = open(f, "rb").read() if os.path.exists(f) else b""
    rep.check("-o writes the body", rc == 0 and got == b"filebody", repr(got[:30]))


# ---------------------------------------------------------------- 0.7.2 (P(-1) audit)

def read_full_request(conn, first):
    """`first` plus whatever else the request still owes, by its Content-Length."""
    data = first.encode("latin1")
    head, sep, body = data.partition(b"\r\n\r\n")
    want = 0
    for line in head.split(b"\r\n"):
        if line.lower().startswith(b"content-length:"):
            want = int(line.split(b":", 1)[1].strip() or b"0")
    conn.settimeout(5)
    while sep and len(body) < want:
        chunk = conn.recv(65536)
        if not chunk:
            break
        body += chunk
    return head.decode("latin1"), body


def check_mirror_dir(run, rep, new, old):
    """0.7.2 (audit A): -r writes under ./HOST:PORT/, never over the cwd's own
    files, and refuses any path segment that begins with '.'."""
    print("\n[16] -r mirrors into its own directory; hidden paths refused")

    def h(conn, req):
        if "robots.txt" in req:
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return
        if req.startswith("GET / "):
            body = b'<a href="/keep.txt">k</a> <a href="/.hidden/x.txt">h</a>'
        else:
            body = b"SERVED"
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)

    def attempt(binary, tag):
        d = os.path.join(run.workdir, tag)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        with open(os.path.join(d, "keep.txt"), "w") as f:
            f.write("MINE")                      # a file the user already had
        p = newport()
        serve(p, h, n=8)
        subprocess.run([binary, "-r", "-l", "1", "http://127.0.0.1:%d/" % p],
                       cwd=d, capture_output=True, timeout=25)
        cwd_file = open(os.path.join(d, "keep.txt")).read()
        hidden = any(os.path.exists(os.path.join(x, ".hidden"))
                     for x in (d, mirror_dir(d, p)))
        return cwd_file, mirrored(d, p, "keep.txt"), hidden

    if old:
        cwd_file, _m, _h = attempt(old, "mdir_baseline")
        rep.control("baseline overwrites a file in the cwd", cwd_file == "SERVED", (0, 7, 2))
    cwd_file, mirror_file, hidden = attempt(new, "mdir")
    rep.check("the cwd's own file is untouched", cwd_file == "MINE", cwd_file)
    rep.check("the page is mirrored under ./127.0.0.1:PORT/", mirror_file == b"SERVED", repr(mirror_file))
    rep.check("a hidden path segment is not written", not hidden)


def check_crawl_exit_and_dedupe(run, rep, new, old):
    """0.7.2 (audit F, G): -r reports failure in its exit status, and a link
    repeated on a page is fetched once."""
    print("\n[17] -r exit status and duplicate links")

    def h404(conn, req):
        conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")

    if old:
        p = newport()
        serve(p, h404)
        rc, _o, _e, _d = run(old, ["-r", "http://127.0.0.1:%d/" % p], "rexit_baseline")
        rep.control("baseline exits 0 when the start URL fails", rc == 0, (0, 7, 2), "rc=%d" % rc)
    p = newport()
    serve(p, h404)
    rc, _o, _e, _d = run(new, ["-r", "http://127.0.0.1:%d/" % p], "rexit")
    rep.check("start URL 404 -> exit 9", rc == 9, "rc=%d" % rc)

    fetched = []

    def hdup(conn, req):
        fetched.append(req.split("\r\n", 1)[0])
        if "robots.txt" in req:
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return
        if req.startswith("GET / "):
            body = b'<a href="/same.html">x</a>' * 40
        else:
            body = b"ok"
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)

    p = newport()
    serve(p, hdup, n=20)
    rc, _o, err, _d = run(new, ["-r", "-l", "1", "http://127.0.0.1:%d/" % p], "rdedupe")
    n_same = sum(1 for l in fetched if "/same.html" in l)
    rep.check("a repeated link is fetched once", n_same == 1, "fetched %d times" % n_same)
    rep.check("no cap message for one distinct link", "crawl cap" not in err, err.strip()[:80])
    rep.check("a clean crawl exits 0", rc == 0, "rc=%d" % rc)


def check_stdin_body(run, rep, new, old):
    """0.7.2 (audit D): -d @- sends a large stdin body whole, and refuses one
    over the 1 MiB cap, like @file."""
    print("\n[18] -d @- body size")
    got = []

    def h(conn, req):
        head, body = read_full_request(conn, req)
        got.append(len(body))
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")

    def send(binary, data, tag):
        d = os.path.join(run.workdir, tag)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        p = newport()
        serve(p, h)
        r = subprocess.run([binary, "-d", "@-", "http://127.0.0.1:%d/" % p], cwd=d,
                           input=data, capture_output=True, timeout=25)
        return r.returncode

    payload = b"a" * 300000
    if old:
        del got[:]
        send(old, payload, "stdin_baseline")
        rep.control("baseline cuts a 300,000-byte stdin body", bool(got) and got[0] < 300000,
                    (0, 7, 2), str(got))
    del got[:]
    rc = send(new, payload, "stdin")
    rep.check("300,000-byte stdin body arrives whole", rc == 0 and got == [300000], "rc=%d %s" % (rc, got))
    del got[:]
    rc = send(new, b"a" * (1048576 + 1), "stdin_big")
    rep.check("stdin body over 1 MiB refused (exit 2), nothing sent", rc == 2 and got == [],
              "rc=%d %s" % (rc, got))


def check_resume_validation(run, rep, new, old):
    """0.7.2 (audit C): -C appends only a 206 that starts where the file ends,
    decodes a chunked one, and refuses a short one."""
    print("\n[19] -C checks the 206 before appending")

    def make(resp):
        def h(conn, req):
            conn.sendall(resp)
        return h

    def attempt(binary, resp, tag):
        d = os.path.join(run.workdir, tag)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        with open(os.path.join(d, "f"), "wb") as f:
            f.write(b"HELLO")
        p = newport()
        serve(p, make(resp))
        r = subprocess.run([binary, "-C", "-o", "f", "http://127.0.0.1:%d/" % p],
                           cwd=d, capture_output=True, timeout=25)
        return r.returncode, open(os.path.join(d, "f"), "rb").read()

    wrong_start = (b"HTTP/1.1 206 Partial Content\r\nContent-Range: bytes 0-9/10\r\n"
                   b"Content-Length: 10\r\n\r\nHELLOWORLD")
    chunked = (b"HTTP/1.1 206 Partial Content\r\nContent-Range: bytes 5-9/10\r\n"
               b"Transfer-Encoding: chunked\r\n\r\n5\r\nWORLD\r\n0\r\n\r\n")
    short = (b"HTTP/1.1 206 Partial Content\r\nContent-Range: bytes 5-104/105\r\n"
             b"Content-Length: 100\r\n\r\nWOR")
    good = (b"HTTP/1.1 206 Partial Content\r\nContent-Range: bytes 5-9/10\r\n"
            b"Content-Length: 5\r\n\r\nWORLD")
    if old:
        _rc, data = attempt(old, wrong_start, "res_baseline")
        rep.control("baseline appends a range that starts at 0", data == b"HELLOHELLOWORLD", (0, 7, 2))
    rc, data = attempt(new, wrong_start, "res_wrong")
    rep.check("a 206 starting at the wrong byte is refused", rc == 9 and data == b"HELLO", "rc=%d %r" % (rc, data))
    rc, data = attempt(new, chunked, "res_chunked")
    rep.check("a chunked 206 is decoded before appending", rc == 0 and data == b"HELLOWORLD", "rc=%d %r" % (rc, data))
    rc, data = attempt(new, short, "res_short")
    rep.check("a short 206 is refused, file unchanged", rc == 9 and data == b"HELLO", "rc=%d %r" % (rc, data))
    rc, data = attempt(new, good, "res_good")
    rep.check("a correct 206 is appended", rc == 0 and data == b"HELLOWORLD", "rc=%d %r" % (rc, data))


def check_redirect_methods(run, rep, new, old):
    """0.7.2 (audit I, J): 307 keeps the method and body, 303 becomes GET, -I -L
    stays HEAD, and -L that runs out of hops exits 9."""
    print("\n[20] redirect methods and the hop limit")
    seen = []

    def make(final_port, code):
        def h(conn, req):
            conn.sendall(("HTTP/1.1 %d Moved\r\nLocation: http://127.0.0.1:%d/final\r\n"
                          "Content-Length: 0\r\n\r\n" % (code, final_port)).encode())
        return h

    def hfinal(conn, req):
        head, body = read_full_request(conn, req)
        seen.append((head.split(" ", 1)[0], body))
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")

    def via(binary, code, args, tag):
        del seen[:]
        a, b = newport(), newport()
        serve(a, make(b, code))
        serve(b, hfinal)
        rc, out, _e, _d = run(binary, args + ["-L", "http://127.0.0.1:%d/start" % a], tag)
        return rc, out, list(seen)

    if old:
        _rc, _o, s307 = via(old, 307, ["-d", "x=1"], "r307_baseline")
        rep.control("baseline turns a 307 POST into a GET", bool(s307) and s307[0][0] == "GET", (0, 7, 2), str(s307))
    rc, _o, s307 = via(new, 307, ["-d", "x=1"], "r307")
    rep.check("307 keeps POST and its body", s307 == [("POST", b"x=1")], str(s307))
    rc, _o, s303 = via(new, 303, ["-d", "x=1"], "r303")
    rep.check("303 turns POST into a bodyless GET", s303 == [("GET", b"")], str(s303))
    rc, out, shead = via(new, 302, ["-I"], "rhead")
    rep.check("-I -L stays HEAD on the next hop", shead and shead[0][0] == "HEAD", str(shead))

    def hloop(port):
        def h(conn, req):
            conn.sendall(("HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:%d/again\r\n"
                          "Content-Length: 0\r\n\r\n" % port).encode())
        return h

    if old:
        p = newport()
        serve(p, hloop(p), n=16)
        rc, _o, _e, _d = run(old, ["-L", "http://127.0.0.1:%d/" % p], "rloop_baseline")
        rep.control("baseline exits 0 after running out of hops", rc == 0, (0, 7, 2), "rc=%d" % rc)
    p = newport()
    serve(p, hloop(p), n=16)
    rc, _o, err, _d = run(new, ["-L", "http://127.0.0.1:%d/" % p], "rloop")
    rep.check("too many redirects -> exit 9", rc == 9 and "too many redirects" in err,
              "rc=%d %s" % (rc, err.strip()[:60]))


def check_robots_rules(run, rep, new, old):
    """0.7.2 (audit M): RFC 9309 grouping, and a failing robots.txt disallows."""
    print("\n[21] robots.txt groups and failures")
    fetched = []

    def make(robots_resp):
        def h(conn, req):
            line = req.split("\r\n", 1)[0]
            fetched.append(line)
            if "robots.txt" in req:
                conn.sendall(robots_resp)
                return
            if line.startswith("GET / "):
                body = b'<a href="/secret.html">s</a> <a href="/open.html">o</a>'
            else:
                body = b"page"
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
        return h

    grouped = b"User-agent: *\nUser-agent: other\nDisallow: /secret.html\n"
    resp = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(grouped) + grouped

    def crawl(binary, robots_resp, tag):
        del fetched[:]
        p = newport()
        serve(p, make(robots_resp), n=12)
        rc, _o, _e, _d = run(binary, ["-r", "-l", "1", "http://127.0.0.1:%d/" % p], tag)
        return rc, [l for l in fetched if "robots" not in l]

    if old:
        _rc, f = crawl(old, resp, "robots_baseline")
        rep.control("baseline ignores a rule after two User-agent lines",
                    any("secret" in l for l in f), (0, 7, 2), str(f))
    rc, f = crawl(new, resp, "robots_group")
    rep.check("a rule shared by two User-agent lines is honoured",
              not any("secret" in l for l in f) and any("open" in l for l in f), str(f))
    rc, f = crawl(new, b"HTTP/1.1 503 Busy\r\nContent-Length: 0\r\n\r\n", "robots_5xx")
    rep.check("robots.txt 5xx -> nothing crawled, exit 9", rc == 9 and f == [], "rc=%d %s" % (rc, f))


def check_misc_072(run, rep, new, old):
    """0.7.2: POST is not resent by --retry once sent; a 204 without a length
    completes at once; the fragment stays client-side; a stdout write failure
    is an error."""
    print("\n[22] retry of a sent POST, 204, fragment, stdout errors")
    seen = []

    def hclose(conn, req):
        seen.append(req.split("\r\n", 1)[0])
        # consume the request, answer nothing

    if old:
        del seen[:]
        p = newport()
        serve(p, hclose)
        run(old, ["--retry", "2", "-d", "x=1", "http://127.0.0.1:%d/" % p], "post_baseline")
        rep.control("baseline resends a POST the server received", len(seen) > 1, (0, 7, 2), str(len(seen)))
    del seen[:]
    p = newport()
    serve(p, hclose)
    rc, _o, _e, _d = run(new, ["--retry", "2", "-d", "x=1", "http://127.0.0.1:%d/" % p], "post")
    rep.check("a sent POST is not resent", len(seen) == 1 and rc == 9, "sent %d, rc=%d" % (len(seen), rc))

    def h204(conn, req):
        conn.sendall(b"HTTP/1.1 204 No Content\r\n\r\n")
        time.sleep(12)                      # hold the connection open

    p = newport()
    serve(p, h204)
    t0 = time.time()
    rc, _o, _e, _d = run(new, ["http://127.0.0.1:%d/" % p], "r204")
    took = time.time() - t0
    rep.check("a 204 without a length completes without waiting", rc == 0 and took < 5,
              "rc=%d %.1fs" % (rc, took))

    lines = []
    p = newport()
    serve(p, lambda conn, req: (lines.append(req.split("\r\n", 1)[0]),
                                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")))
    run(new, ["http://127.0.0.1:%d/page.html#section" % p], "frag")
    rep.check("the #fragment is not sent", lines == ["GET /page.html HTTP/1.1"], str(lines))

    if os.path.exists("/dev/full"):
        p = newport()
        serve(p, h_ok(body=b"hello"))
        with open("/dev/full", "wb") as full:
            r = subprocess.run([new, "http://127.0.0.1:%d/" % p], stdout=full,
                               capture_output=False, stderr=subprocess.PIPE, timeout=25)
        rep.check("a failed write to stdout -> exit 9", r.returncode == 9, "rc=%d" % r.returncode)


# ---------------------------------------------------------------- 0.8.0

def serve_raw(port, handler, narrow=False):
    """Answer one connection on `port` with `handler(conn)`, which ends it in any
    way it likes. `narrow` takes a small window and small segments, as a far-away
    server would: the client's send then blocks with most of a big body unsent,
    where over loopback the kernel takes the whole body at once."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if narrow:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_MAXSEG, 536)
    s.bind(("127.0.0.1", port))
    s.listen(1)
    s.settimeout(15)

    def once():
        try:
            conn, _addr = s.accept()
            handler(conn)
        except OSError:
            pass
        s.close()

    threading.Thread(target=once, daemon=True).start()


def check_symlinked_directory(run, rep, new, old):
    """0.8.0: -r follows no symlink at a DIRECTORY either: not one below the
    per-host directory, and not the per-host directory itself. O_NOFOLLOW on the
    file alone (check [13]) says nothing about the directories above it."""
    print("\n[23] -r refuses to write through a symlinked directory")

    def h(conn, req):
        if "robots.txt" in req:
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 7\r\n\r\nPAYLOAD")

    def attempt(binary, tag, linked, path, again=False, mode=None):
        """Crawl `path` with `linked` (a path in the mirror, "" for the per-host
        directory, None for none) planted as a link to a directory outside.
        `mode` makes the per-host directory beforehand with those permissions.
        Returns (exit status, files that landed outside, mirrored bytes)."""
        d = os.path.join(run.workdir, tag)
        outside = os.path.join(run.workdir, tag + "-outside")
        for x in (d, outside):
            shutil.rmtree(x, ignore_errors=True)
            os.makedirs(x)
        p = newport()
        root = mirror_dir(d, p)
        if linked is not None:
            link = os.path.join(root, linked).rstrip("/")
            os.makedirs(os.path.dirname(link), exist_ok=True)
            os.symlink(outside, link)
        if mode is not None:
            os.mkdir(root)
            os.chmod(root, mode)
        serve(p, h, n=8)
        for k in range(2 if again else 1):
            page = os.path.join(root, path.lstrip("/"))
            if k == 1 and os.path.isfile(page):     # the second crawl finds a longer, older page
                with open(page, "ab") as f:
                    f.write(b" and an old tail")
            r = subprocess.run([binary, "-r", "-l", "0", "http://127.0.0.1:%d%s" % (p, path)],
                               cwd=d, capture_output=True, timeout=25)
        if mode is not None:
            os.chmod(root, 0o755)
        landed = [f for _root, _dirs, files in os.walk(outside) for f in files]
        return r.returncode, landed, mirrored(d, p, path.lstrip("/"))

    if old:
        _rc, landed, _m = attempt(old, "dirlink_baseline", "docs", "/docs/x.html")
        rep.control("baseline writes through a directory link", landed == ["x.html"], (0, 8, 0), str(landed))
        _rc, landed, _m = attempt(old, "hostlink_baseline", "", "/x.html")
        rep.control("baseline writes through a linked per-host directory", landed == ["x.html"],
                    (0, 8, 0), str(landed))
    rc, landed, _m = attempt(new, "dirlink", "docs", "/docs/x.html")
    rep.check("a linked directory in the mirror is refused, exit 9", rc == 9 and not landed,
              "rc=%d %s" % (rc, landed))
    rc, landed, _m = attempt(new, "dirlink2", "a/b", "/a/b/c/x.html")
    rep.check("a link two levels down is refused, nothing is made behind it",
              rc == 9 and not landed and os.listdir(os.path.join(run.workdir, "dirlink2-outside")) == [],
              "rc=%d %s" % (rc, landed))
    rc, landed, _m = attempt(new, "hostlink", "", "/x.html")
    rep.check("a linked per-host directory is refused, exit 9", rc == 9 and not landed,
              "rc=%d %s" % (rc, landed))

    # The complement: a real tree is still built, and built into a second time.
    rc, _l, m = attempt(new, "realtree", None, "/a//b/c/x.html", again=True)
    rep.check("nested directories are created, and a second crawl replaces the page",
              rc == 0 and m == b"PAYLOAD", "rc=%d %r" % (rc, m))
    # A directory that may be entered and written but not listed holds a file too.
    # Root may do anything to it, so as root this shows nothing.
    rc, _l, m = attempt(new, "wx_only", None, "/x.html", mode=0o300)
    rep.check("a mirror directory without read permission still takes the page",
              rc == 0 and m == b"PAYLOAD", "rc=%d %r" % (rc, m))

    # Every directory opened on the way is closed again: 24 pages three levels down,
    # with 12 descriptors to spend. And the line naming a saved file names all of it.
    d = os.path.join(run.workdir, "fdlimit")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    p = newport()
    index = b"".join(b"<a href='/a/b/c/p%d.html'>x</a>" % i for i in range(24))

    def h_many(conn, req):
        path = req.split(" ", 2)[1]
        if path == "/robots.txt":
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return
        body = index if path == "/" else b"PAYLOAD"
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body))

    serve(p, h_many, n=30)
    r = subprocess.run([new, "-r", "-l", "1", "http://127.0.0.1:%d/" % p], cwd=d, capture_output=True,
                       timeout=60, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (12, 12)))
    saved = [i for i in range(24) if mirrored(d, p, "a/b/c/p%d.html" % i) == b"PAYLOAD"]
    rep.check("24 nested pages saved with 12 descriptors", r.returncode == 0 and len(saved) == 24,
              "rc=%d %d saved" % (r.returncode, len(saved)))
    rep.check("the saved line names the whole path",
              b"saved 127.0.0.1:%d/a/b/c/p23.html" % p in r.stderr, "")


def check_peer_gone(run, rep, new, old):
    """0.8.0 (taar 0.9.0): a server that hangs up during an upload is a failed
    transfer. whirl died of SIGPIPE there, with no message. And a reset is not the
    end of a body: one without a length, cut by a reset, is incomplete."""
    print("\n[24] the server hangs up: during the request, and in the body")

    def h_early(conn):
        conn.recv(1024)
        time.sleep(0.5)                     # let the client fill the window and block
        conn.shutdown(socket.SHUT_WR)       # FIN first ...
        time.sleep(0.2)
        conn.close()                        # ... then RST, because data is unread

    def upload(binary, tag):
        d = os.path.join(run.workdir, tag)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        with open(os.path.join(d, "body"), "wb") as f:
            f.write(b"a" * 1048576)
        p = newport()
        serve_raw(p, h_early, narrow=True)
        r = subprocess.run([binary, "-d", "@body", "http://127.0.0.1:%d/" % p], cwd=d,
                           capture_output=True, timeout=25)
        return r.returncode, r.stderr.decode("latin1").strip()

    if old:
        rc, _err = upload(old, "early_baseline")
        rep.control("baseline is killed by SIGPIPE", rc == -13, (0, 8, 0), "rc=%d" % rc)
    rc, err = upload(new, "early")
    rep.check("an upload the server cuts off -> exit 9 and a message",
              rc == 9 and "while sending" in err, "rc=%d %s" % (rc, err[:60]))

    def h_cut(reset):
        def h(conn):
            conn.recv(8192)
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\npartial")
            time.sleep(0.3)                 # let it be read: a reset discards what is not
            if reset:
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            conn.close()
        return h

    p = newport()
    serve_raw(p, h_cut(True))
    rc, out, err, _d = run(new, ["http://127.0.0.1:%d/" % p], "cut_reset")
    rep.check("a body without a length, cut by a reset -> exit 9, nothing written",
              rc == 9 and out == "" and "incomplete" in err, "rc=%d %r" % (rc, out[:30]))
    p = newport()
    serve_raw(p, h_cut(False))
    rc, out, _e, _d = run(new, ["http://127.0.0.1:%d/" % p], "cut_close")
    rep.check("the same body ended by a close is complete", rc == 0 and out == "partial",
              "rc=%d %r" % (rc, out[:30]))


def proc_state(pid):
    """The state letter of process `pid`: S asleep, T stopped, "" when it is gone."""
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[0]
    except OSError:
        return ""


def wait_until(cond, times=1, timeout=8):
    """Wait until `cond()` holds `times` polls in a row; False after `timeout` seconds."""
    end, held = time.monotonic() + timeout, 0
    while time.monotonic() < end:
        held = held + 1 if cond() else 0
        if held == times:
            return True
        time.sleep(0.04)
    return False


def check_stop_and_continue(run, rep, new, old):
    """0.8.0: a stop and a continue (Ctrl-Z, then fg) do not end the transfer. On
    Linux they interrupt a socket call that has a deadline, and the kernel does not
    restart it. whirl took that for a dead connection at each of its three calls."""
    print("\n[25] a stopped and continued transfer goes on")

    def attempt(binary, tag, args, server, ready=lambda port: True, rounds=1):
        """Run `binary` against the port that `server(resumed)` listens on. Stop and
        continue it `rounds` times, each time once it is asleep and `ready(port)`
        holds, then set the event `resumed`. Returns (exit status, stdout, whether
        every stop found it asleep or gone)."""
        d = os.path.join(run.workdir, tag)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        with open(os.path.join(d, "body"), "wb") as f:
            f.write(b"a" * 1048576)
        resumed = threading.Event()
        port = server(resumed)
        q = subprocess.Popen([binary] + args + ["http://127.0.0.1:%d/" % port], cwd=d,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        made = True
        for _ in range(rounds):
            if not wait_until(lambda: proc_state(q.pid) == "Z"
                              or (proc_state(q.pid) == "S" and ready(port)), times=4):
                made = False
            if proc_state(q.pid) == "Z":        # an earlier stop ended it
                break
            q.send_signal(signal.SIGSTOP)
            wait_until(lambda: proc_state(q.pid) == "T")
            q.send_signal(signal.SIGCONT)
            wait_until(lambda: proc_state(q.pid) != "T")
        resumed.set()
        try:
            out, _err = q.communicate(timeout=25)
        except subprocess.TimeoutExpired:
            q.kill()
            out, _err = q.communicate()
        return q.returncode, out, made

    # Waiting for the rest of the body.
    def body_server(sent):
        def server(resumed):
            def h(conn):
                conn.recv(8192)
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nHELLO")
                sent.set()
                resumed.wait(20)
                conn.sendall(b"WORLD")
                conn.close()
            p = newport()
            serve_raw(p, h)
            return p
        return server

    def in_body(binary, tag):
        sent = threading.Event()
        return attempt(binary, tag, [], body_server(sent), lambda _p: sent.is_set())

    # Blocked in the send of a large body. The first interruption only makes a send
    # that took part of it return early; the later ones find nothing taken.
    def upload_server(got):
        def server(resumed):
            def h(conn):
                resumed.wait(20)
                conn.settimeout(8)
                req = b""
                while req.find(b"\r\n\r\n") < 0 or len(req.split(b"\r\n\r\n", 1)[1]) < 1048576:
                    b = conn.recv(65536)
                    if not b:
                        break
                    req += b
                got.append(req.split(b"\r\n\r\n", 1)[1] == b"a" * 1048576)
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nhi")
                conn.close()
            p = newport()
            serve_raw(p, h, narrow=True)
            return p
        return server

    def in_send(binary, tag):
        got = []
        rc, out, made = attempt(binary, tag, ["-d", "@body"], upload_server(got), rounds=3)
        return rc, out, made, got

    # Waiting for the connection: the listener's queue is full, so the kernel drops
    # whirl's SYN until the connection that fills it is taken.
    def in_connect(binary, tag):
        def server(resumed):
            p = newport()
            s = socket.socket()
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", p))
            s.listen(0)
            s.settimeout(20)
            filler = socket.create_connection(("127.0.0.1", p))

            def h():
                try:
                    resumed.wait(20)
                    s.accept()[0].close()
                    filler.close()
                    conn, _addr = s.accept()
                    conn.recv(8192)
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nhi")
                    conn.close()
                except OSError:
                    pass
                s.close()

            threading.Thread(target=h, daemon=True).start()
            return p

        def connecting(port):
            """Whether a socket of this host waits in SYN_SENT (02) for `port`."""
            with open("/proc/net/tcp") as f:
                rows = [line.split() for line in f.readlines()[1:]]
            return any(r[2] == "0100007F:%04X" % port and r[3] == "02" for r in rows)

        return attempt(binary, tag, [], server, connecting)

    if old:
        rc, _o, made = in_body(old, "stop_body_baseline")
        rep.control("baseline gives up a body when it is stopped", made and rc == 9, (0, 8, 0), "rc=%d" % rc)
        rc, _o, made, _got = in_send(old, "stop_send_baseline")
        rep.control("baseline gives up an upload when it is stopped", made and rc == 9, (0, 8, 0), "rc=%d" % rc)
        rc, _o, made = in_connect(old, "stop_connect_baseline")
        rep.control("baseline gives up a connect when it is stopped", made and rc == 9, (0, 8, 0), "rc=%d" % rc)
    rc, out, made = in_body(new, "stop_body")
    rep.check("stopped in the middle of the body: all of it arrives",
              made and rc == 0 and out == b"HELLOWORLD", "stopped=%d rc=%d %r" % (made, rc, out[:20]))
    rc, out, made, got = in_send(new, "stop_send")
    rep.check("stopped in the middle of an upload: all of it is sent, once",
              made and rc == 0 and out == b"hi" and got == [True], "stopped=%d rc=%d %s" % (made, rc, got))
    rc, out, made = in_connect(new, "stop_connect")
    rep.check("stopped while it connects: it still connects",
              made and rc == 0 and out == b"hi", "stopped=%d rc=%d %r" % (made, rc, out[:20]))


# ---------------------------------------------------------------- entry point

def check_origin_confinement(run, rep, new, old):
    """0.6.7: the crawl is bounded by ORIGIN — scheme, host and port — not host alone."""
    print("\n[8] -r origin confinement (scheme + port)")

    def make(other_port):
        def h(conn, req):
            if "robots.txt" in req:
                conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
                return
            # A same-host link on another port, and one on another scheme.
            body = ('<a href="http://127.0.0.1:%d/reached.html">port</a>'
                    '<a href="https://127.0.0.1/reached2.html">scheme</a>' % other_port).encode()
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
        return h

    reached = []
    base, other = newport(), newport()
    serve(base, make(other))
    serve(other, h_ok(reached, b"REACHED"))
    _rc, _o, err, _d = run(new, ["-r", "-l", "1", "http://127.0.0.1:%d/" % base], "origin")
    rep.check("cross-port link not followed", not reached, "reached=%d" % len(reached))
    rep.check("cross-scheme link reported", "cross-scheme" in err, err.strip()[:90])


def check_crawl_nondefault_port(run, rep, new, old):
    """0.6.7: relative links must keep :port, or -r is useless off :80/:443."""
    print("\n[9] -r works on a non-default port")

    def h(conn, req):
        if "robots.txt" in req:
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return
        if req.startswith("GET /child.html"):
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nCHILD")
            return
        body = b'<a href="/child.html">c</a>'
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)

    if old:
        p = newport()
        serve(p, h, n=12)
        _rc, _o, _e, d = run(old, ["-r", "-l", "1", "http://127.0.0.1:%d/" % p], "port_baseline")
        rep.control("baseline cannot crawl off the default port",
                    mirrored(d, p, "child.html") == b"", (0, 6, 7))

    p = newport()
    serve(p, h, n=12)
    _rc, _o, _e, d = run(new, ["-r", "-l", "1", "http://127.0.0.1:%d/" % p], "port")
    got = mirrored(d, p, "child.html")
    rep.check("relative link fetched on odd port", got == b"CHILD", repr(got[:20]))


def check_host_header_port(run, rep, new, old):
    """0.6.7: RFC 9110 s7.2 — Host carries a non-default port."""
    print("\n[10] Host header carries a non-default port")
    seen = []
    p = newport()
    serve(p, h_ok(seen))
    run(new, ["http://127.0.0.1:%d/x" % p], "hosthdr")
    want = "Host: 127.0.0.1:%d" % p
    if old:
        seen_old = []
        q = newport()
        serve(q, h_ok(seen_old))
        run(old, ["http://127.0.0.1:%d/x" % q], "hosthdr_baseline")
        rep.control("baseline omits the port",
                    not any(("Host: 127.0.0.1:%d" % q) in r for r in seen_old), (0, 6, 7))
    rep.check("Host includes the port", any(want in r for r in seen),
              (seen[0].splitlines()[1] if seen else "no request"))


def check_include_chunked(run, rep, new, old):
    """0.6.7: -i must emit the decoded body, not raw chunk framing."""
    print("\n[11] -i on a chunked response emits a decoded body")

    def h(conn, _req):
        conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
                     b"5\r\nHELLO\r\n5\r\nWORLD\r\n0\r\n\r\n")

    if old:
        p = newport()
        serve(p, h)
        _rc, out, _e, _d = run(old, ["-i", "http://127.0.0.1:%d/" % p], "inc_baseline")
        rep.control("baseline emits raw chunk framing", "5\r\nHELLO" in out, (0, 6, 7), repr(out[-30:]))

    p = newport()
    serve(p, h)
    rc, out, _e, _d = run(new, ["-i", "http://127.0.0.1:%d/" % p], "inc")
    ok = ("HELLOWORLD" in out) and ("5\r\nHELLO" not in out) and ("200 OK" in out)
    rep.check("-i decoded, headers kept", rc == 0 and ok, repr(out[-40:]))

    # -i -o must put BOTH halves in the file (a two-write fix would lose one).
    p = newport()
    serve(p, h)
    rc, _o, _e, d = run(new, ["-i", "-o", "both.txt", "http://127.0.0.1:%d/" % p], "inc_file")
    f = os.path.join(d, "both.txt")
    got = open(f, "rb").read() if os.path.exists(f) else b""
    rep.check("-i -o writes headers AND body",
              b"200 OK" in got and b"HELLOWORLD" in got, repr(got[-40:]))


def check_retry_on_empty(run, rep, new, old):
    """0.6.7: a zero-byte response is a failure, so --retry must fire on it."""
    print("\n[12] --retry fires on a zero-byte response")
    attempts = []

    def h(conn, req):
        attempts.append(req)
        conn.close()          # accept, send nothing, close

    if old:
        p = newport()
        serve(p, h, n=12)
        run(old, ["--retry", "2", "http://127.0.0.1:%d/" % p], "retry_baseline")
        rep.control("baseline does not retry", len(attempts) == 1, (0, 6, 7), "attempts=%d" % len(attempts))

    attempts.clear()
    p = newport()
    serve(p, h, n=12)
    rc, _o, _e, _d = run(new, ["--retry", "2", "http://127.0.0.1:%d/" % p], "retry")
    rep.check("retried and then failed", len(attempts) == 3 and rc != 0,
              "attempts=%d rc=%d" % (len(attempts), rc))


def check_symlink_write(run, rep, new, old):
    """-r must not write THROUGH a symlink planted in the crawl directory.

    0.6.8 did this with an lstat pre-check. 0.6.13 removed that pre-check on
    Linux and made the refusal part of the open itself (O_NOFOLLOW), so this
    check now exercises O_NOFOLLOW directly — if the flag were wrong or dropped,
    nothing else would catch it and this would fail.
    """
    print("\n[13] -r refuses to write through a symlink")

    def h(conn, req):
        if "robots.txt" in req:
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 7\r\n\r\nPAYLOAD")

    def attempt(binary, tag):
        # Pre-plant target.html -> a file outside the crawl directory, the way an
        # attacker with local write access to the download dir would.
        d = os.path.join(run.workdir, tag)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)
        outside = os.path.join(run.workdir, "%s-outside.txt" % tag)
        with open(outside, "w") as f:
            f.write("ORIGINAL")
        p = newport()
        # Planted where every version writes: the cwd (before 0.7.2) and the
        # per-host directory (0.7.2+). Without the second, this check would pass
        # trivially on 0.7.2 and stop exercising O_NOFOLLOW at all.
        os.symlink(outside, os.path.join(d, "target.html"))
        os.makedirs(mirror_dir(d, p), exist_ok=True)
        os.symlink(outside, os.path.join(mirror_dir(d, p), "target.html"))
        serve(p, h, n=8)
        subprocess.run([binary, "-r", "-l", "0", "http://127.0.0.1:%d/target.html" % p],
                       cwd=d, capture_output=True, timeout=25)
        return open(outside).read()

    if old:
        rep.control("baseline writes through the symlink",
                    attempt(old, "sym_baseline") == "PAYLOAD", (0, 6, 8))

    rep.check("symlink target left untouched", attempt(new, "sym") == "ORIGINAL")

    # A DANGLING symlink is the sharper case: the target does not exist, so a
    # plain O_CREAT would CREATE it at the attacker's chosen path rather than
    # merely overwriting something. O_NOFOLLOW refuses on -ELOOP either way.
    def dangling(binary, tag):
        d = os.path.join(run.workdir, tag)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)
        victim = os.path.join(run.workdir, "%s-victim.txt" % tag)
        if os.path.exists(victim):
            os.remove(victim)
        p = newport()
        os.symlink(victim, os.path.join(d, "target.html"))   # points at nothing yet
        os.makedirs(mirror_dir(d, p), exist_ok=True)
        os.symlink(victim, os.path.join(mirror_dir(d, p), "target.html"))
        serve(p, h, n=8)
        subprocess.run([binary, "-r", "-l", "0", "http://127.0.0.1:%d/target.html" % p],
                       cwd=d, capture_output=True, timeout=25)
        return os.path.exists(victim)

    # Tagged 0.6.8, NOT 0.6.13: the dangling case was already covered by the
    # lstat pre-check that landed then. 0.6.13 changes the MECHANISM (the refusal
    # moved inside the open, closing the check-then-write window) without
    # changing this outcome — so this is a regression guard, not evidence for
    # 0.6.13. Mislabelling it 0.6.13 made the control fail against a 0.6.11
    # baseline, which is exactly what that machinery is for.
    if old:
        rep.control("baseline creates the dangling target", dangling(old, "dang_baseline"), (0, 6, 8))
    rep.check("dangling symlink target not created", not dangling(new, "dang"))


def check_crawl_cap_reported(run, rep, new, old):
    """0.6.8: hitting the crawl cap must be reported, not silently truncate the mirror."""
    print("\n[14] crawl cap is reported, not silent")

    def h(conn, req):
        if "robots.txt" in req:
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return
        if req.startswith("GET /p"):
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
            return
        links = "".join('<a href="/p%d.html">x</a>' % i for i in range(200)).encode()
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(links) + links)

    if old:
        p = newport()
        serve(p, h, n=200)
        _rc, _o, err, _d = run(old, ["-r", "-l", "1", "http://127.0.0.1:%d/" % p],
                               "cap_baseline", timeout=90)
        rep.control("baseline drops links silently", "crawl cap" not in err, (0, 6, 8))

    p = newport()
    serve(p, h, n=200)
    _rc, _o, err, _d = run(new, ["-r", "-l", "1", "http://127.0.0.1:%d/" % p], "cap", timeout=90)
    rep.check("crawl cap reported on stderr", "crawl cap reached" in err,
              next((l for l in err.splitlines() if "cap" in l), err.strip()[:80]))


def check_complete_without_close(run, rep, new, old):
    """0.6.9: a complete response must not wait on a peer close it does not need.

    This is the AGNOS failure reproduced on Linux. There, a complete chunked body
    whose peer close was not surfaced burned taar's 10s receive deadline and came
    back as a timeout, which 0.6.6's truncation check reported as an incomplete
    response. Holding the connection open after a complete body reproduces it
    without QEMU: the framing says the response is whole, so whirl must return it.
    """
    print("\n[15] a complete response does not wait for the peer to close")

    def hold(payload):
        def h(conn, _req):
            conn.sendall(payload)
            time.sleep(20)      # never close — force whirl to decide on framing alone
        return h

    chunked = (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
               b"5\r\nHELLO\r\n5\r\nWORLD\r\n0\r\n\r\n")

    if old:
        p = newport()
        serve(p, hold(chunked))
        rc, out, _e, _d = run(old, ["http://127.0.0.1:%d/" % p], "hold_baseline", timeout=20)
        rep.control("baseline stalls then reports a complete body incomplete",
                    rc != 0 and out == "", (0, 6, 9), "rc=%d" % rc)

    p = newport()
    serve(p, hold(chunked))
    rc, out, err, _d = run(new, ["http://127.0.0.1:%d/" % p], "hold_chunked", timeout=15)
    rep.check("chunked body returned without a close", rc == 0 and out == "HELLOWORLD",
              "rc=%d %r %s" % (rc, out[:30], err.strip()[:60]))

    sized = b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello"
    p = newport()
    serve(p, hold(sized))
    rc, out, err, _d = run(new, ["http://127.0.0.1:%d/" % p], "hold_sized", timeout=15)
    rep.check("content-length body returned without a close", rc == 0 and out == "hello",
              "rc=%d %r %s" % (rc, out[:30], err.strip()[:60]))

    p = newport()
    serve(p, hold(b"HTTP/1.1 200 OK\r\nContent-Length: 11\r\n\r\nhello world"))
    rc, out, _e, _d = run(new, ["-I", "http://127.0.0.1:%d/" % p], "hold_head", timeout=15)
    rep.check("-I returns without a close", rc == 0 and "200 OK" in out, "rc=%d" % rc)

    # The truncation check must still fire: an UNTERMINATED chunk stream that
    # then closes is genuinely incomplete and must not be reported as success.
    def cut(conn, _req):
        conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nHELLO\r\n")
        conn.close()
    p = newport()
    serve(p, cut)
    rc, _o, err, _d = run(new, ["http://127.0.0.1:%d/" % p], "cut_chunked", timeout=15)
    rep.check("unterminated chunk stream still fails", rc != 0,
              "rc=%d %s" % (rc, err.strip()[:70]))


def main():
    ap = argparse.ArgumentParser(description="whirl behavioral test suite")
    ap.add_argument("binary", help="the whirl binary under test")
    ap.add_argument("--baseline", help="a pre-0.6.6 binary; enables paired control checks")
    ap.add_argument("--workdir", help="scratch directory (default: a temp dir, removed on exit)")
    ap.add_argument("--keep", action="store_true", help="keep the scratch directory")
    args = ap.parse_args()

    binary = os.path.abspath(args.binary)
    if not os.path.exists(binary):
        print("no such binary: %s" % binary, file=sys.stderr)
        return 2
    baseline = os.path.abspath(args.baseline) if args.baseline else None
    if baseline and not os.path.exists(baseline):
        print("no such baseline binary: %s" % baseline, file=sys.stderr)
        return 2

    workdir = args.workdir or tempfile.mkdtemp(prefix="whirl-behavior-")
    os.makedirs(workdir, exist_ok=True)

    # The traversal check has to prove an escape from the crawl directory, so
    # its markers necessarily live outside the scratch tree. PID-unique so
    # concurrent runs cannot collide, and removed whether or not the check passes.
    marker = "/tmp/whirl-behavior-escape-%d" % os.getpid()
    marker2 = "/tmp/whirl-behavior-escape-%d-b" % os.getpid()

    print("whirl behavioral suite")
    print("  binary:   %s" % binary)
    print("  baseline: %s" % (baseline or "(none — control checks skipped)"))
    print("  workdir:  %s" % workdir)

    run = Runner(workdir)
    baseline_version = probe_version(Runner(workdir), baseline) if baseline else None
    if baseline:
        print("  baseline version: %s" % (ver_str(baseline_version) if baseline_version else "unknown"))
    rep = Report(baseline_version)
    try:
        check_path_traversal(run, rep, binary, baseline, marker, marker2)
        check_crlf_injection(run, rep, binary, baseline)
        check_credential_replay(run, rep, binary, baseline)
        check_relative_location(run, rep, binary, baseline)
        check_truncation(run, rep, binary, baseline)
        check_crawl_dechunk(run, rep, binary, baseline)
        check_body_file(run, rep, binary, baseline)
        check_regressions(run, rep, binary)
        check_origin_confinement(run, rep, binary, baseline)
        check_crawl_nondefault_port(run, rep, binary, baseline)
        check_host_header_port(run, rep, binary, baseline)
        check_include_chunked(run, rep, binary, baseline)
        check_retry_on_empty(run, rep, binary, baseline)
        check_symlink_write(run, rep, binary, baseline)
        check_crawl_cap_reported(run, rep, binary, baseline)
        check_complete_without_close(run, rep, binary, baseline)
        check_mirror_dir(run, rep, binary, baseline)
        check_crawl_exit_and_dedupe(run, rep, binary, baseline)
        check_stdin_body(run, rep, binary, baseline)
        check_resume_validation(run, rep, binary, baseline)
        check_redirect_methods(run, rep, binary, baseline)
        check_robots_rules(run, rep, binary, baseline)
        check_misc_072(run, rep, binary, baseline)
        check_symlinked_directory(run, rep, binary, baseline)
        check_peer_gone(run, rep, binary, baseline)
        check_stop_and_continue(run, rep, binary, baseline)
    finally:
        for f in (marker, marker2):
            if os.path.exists(f):
                os.remove(f)
        if not args.keep and not args.workdir:
            shutil.rmtree(workdir, ignore_errors=True)

    return 0 if rep.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
