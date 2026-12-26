#!/usr/bin/env python3
"""The vault search Anthropic call must not send its x-api-key through a redirect.

vsearch.py imports click, so (like test_vsearch_trust.py) this does not import the whole module; the guard is
self-contained above those imports, so the prefix up to it is exec'd on its own. Usage: python3 plugins/vault/tests/test_vsearch_redirect.py"""
import http.server, importlib.util, os, sys, threading, types, urllib.error, urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
REDIRECT_CODES = (301, 302, 303, 307, 308)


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


def _redirect_pair():
    sink = _server(lambda h: (h.send_response(200), h.end_headers(), h.wfile.write(b"{}")))

    def to_sink(h):
        h.send_response(302)
        h.send_header("Location", sink.url + "/captured")
        h.end_headers()

    return _server(to_sink), sink


def check_opener(opener, header):
    """Any redirect is refused, so no credential reaches the redirect target."""
    bad = []
    red, sink = _redirect_pair()
    try:
        req = urllib.request.Request(red.url + "/api", headers={header: "cred-canary"})
        try:
            opener.open(req, timeout=10)
            bad.append("a redirect was followed instead of refused")
        except urllib.error.HTTPError as e:
            if e.code not in REDIRECT_CODES:
                bad.append(f"a refused redirect gave code {e.code}, want a 3xx")
            if "cred-canary" in str(getattr(e, "reason", "") or ""):
                bad.append("the credential appeared in the error")
        if sink.records:
            bad.append(f"a request reached the redirect target, so the credential could leak: {sink.records}")
    finally:
        red.close()
        sink.close()
    return bad


def report(name, bad):
    print(("FAIL " if bad else "ok   ") + name)
    for b in bad:
        print("     " + b)
    sys.exit(1 if bad else 0)

MODULE = Path(__file__).resolve().parents[1] / "search/vsearch.py"
MARKER = "_OPENER = urllib.request.build_opener(_NoRedirect)"


def main():
    src = MODULE.read_text(encoding="utf-8")
    if MARKER not in src:
        report("vault vsearch redirect guard", ["the no-redirect opener is not defined"])
    ns = {}
    exec(compile(src[: src.index(MARKER) + len(MARKER)], str(MODULE), "exec"), ns)  # stdlib imports plus the guard, before click
    bad = check_opener(ns["_OPENER"], "x-api-key")
    # wire the check to the Anthropic function itself: its body must use the opener and not the default urlopen,
    # so moving the opener onto an Ollama call would not pass
    start = src.index("def _anthropic_chat")
    end = src.index("\ndef ", start + 1)
    body = src[start:end]
    if "_OPENER.open(" not in body:
        bad.append("the Anthropic call does not use the no-redirect opener")
    if "urllib.request.urlopen(" in body:
        bad.append("the Anthropic call still uses the default opener")
    report("vault vsearch redirect guard", bad)


if __name__ == "__main__":
    main()
