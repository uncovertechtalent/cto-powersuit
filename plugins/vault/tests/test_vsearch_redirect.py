#!/usr/bin/env python3
"""The vault search Anthropic call must not send its x-api-key through a cross-origin redirect.

vsearch.py imports click and other third-party modules, so (like test_vsearch_trust.py) this does not import the whole
module. The redirect guard is self-contained and sits above those imports, so the prefix up to it is exec'd on its own,
which runs the real guard source. Usage: python3 plugins/vault/tests/test_vsearch_redirect.py
"""
import http.server, importlib.util, sys, threading, urllib.error, urllib.request
from pathlib import Path

sys.dont_write_bytecode = True


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _server(fn):
    recs = []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _handle(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n:
                self.rfile.read(n)
            recs.append((self.path, self.headers.get("Authorization") or self.headers.get("x-api-key")))
            fn(self)

        do_GET = _handle
        do_POST = _handle

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    s.records = recs
    s.url = f"http://127.0.0.1:{s.server_address[1]}"
    s.close = lambda: (s.shutdown(), s.server_close())
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def check_opener(opener, header):
    """A cross-origin redirect is refused and leaks no credential; a same-origin redirect is followed with it."""
    bad = []
    sink = _server(lambda h: (h.send_response(200), h.end_headers(), h.wfile.write(b"{}")))

    def to_sink(h):
        h.send_response(302)
        h.send_header("Location", sink.url + "/captured")
        h.end_headers()

    red = _server(to_sink)
    try:
        req = urllib.request.Request(red.url + "/api", headers={header: "cred-canary"})
        try:
            opener.open(req, timeout=10)
            bad.append("a cross-origin redirect was followed instead of refused")
        except urllib.error.HTTPError as e:
            if "cross-origin redirect" not in str(e.reason):
                bad.append(f"wrong error on a cross-origin redirect: {e.reason}")
            if "cred-canary" in str(e.reason):
                bad.append("the credential appeared in the error")
        if sink.records:
            bad.append(f"a request reached the other origin, so the credential could leak: {sink.records}")
    finally:
        red.close()
        sink.close()
    seen = {}

    def same(h):
        if h.path == "/api":
            h.send_response(302)
            h.send_header("Location", "/final")
            h.end_headers()
        else:
            seen["cred"] = h.headers.get(header)
            h.send_response(200)
            h.end_headers()
            h.wfile.write(b"{}")

    srv = _server(same)
    try:
        opener.open(urllib.request.Request(srv.url + "/api", headers={header: "same-canary"}), timeout=10)
        if seen.get("cred") != "same-canary":
            bad.append("a same-origin redirect was not followed, or dropped the credential")
    finally:
        srv.close()
    return bad


def report(name, bad):
    print(("FAIL " if bad else "ok   ") + name)
    for b in bad:
        print("     " + b)
    sys.exit(1 if bad else 0)

MODULE = Path(__file__).resolve().parents[1] / "search/vsearch.py"
MARKER = "_CREDENTIALED_OPENER = urllib.request.build_opener(_SameOriginRedirect)"


def main():
    src = MODULE.read_text(encoding="utf-8")
    bad = []
    if MARKER not in src:
        report("vault vsearch redirect guard", ["the credentialed opener is not defined"])
    prefix = src[: src.index(MARKER) + len(MARKER)]  # stdlib imports plus the guard, before click
    ns = {}
    exec(compile(prefix, str(MODULE), "exec"), ns)
    bad += check_opener(ns["_CREDENTIALED_OPENER"], "x-api-key")
    if "_CREDENTIALED_OPENER.open(" not in src:
        bad.append("the Anthropic call does not use the same-origin opener")
    report("vault vsearch redirect guard", bad)


if __name__ == "__main__":
    main()
