#!/usr/bin/env python3
"""The red-team http adapter must not send its API key through a redirect. Usage: python3 plugins/red-team/tests/test_harness.py"""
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

MODULE = Path(__file__).resolve().parents[1] / "templates/red-team/harness.py"


def check_adapter(m):
    bad = []
    red, sink = _redirect_pair()
    try:
        os.environ.update(RED_TEAM_BASE_URL=red.url, RED_TEAM_MODEL="m", RED_TEAM_API_KEY="key-canary")
        try:
            m.HttpAdapter(timeout=10, max_tokens=16, temperature=0).send("sys", [{"role": "user", "content": "hi"}], {})
            bad.append("send() followed a redirect")
        except RuntimeError as e:
            if "302" not in str(e):
                bad.append(f"send() did not report the refused redirect: {e}")
            if "key-canary" in str(e):
                bad.append("the API key appeared in the error")
        if sink.records:
            bad.append(f"the API key could have reached the redirect target: {sink.records}")
    finally:
        for k in ("RED_TEAM_BASE_URL", "RED_TEAM_MODEL", "RED_TEAM_API_KEY"):
            os.environ.pop(k, None)
        red.close()
        sink.close()
    return bad


def main():
    m = _load(MODULE, "rt_harness")
    bad = check_opener(m._OPENER, "Authorization") + check_adapter(m)
    if "_OPENER.open(" not in MODULE.read_text():
        bad.append("the http adapter's request does not use the no-redirect opener")
    report("red-team harness redirect guard", bad)


if __name__ == "__main__":
    main()
