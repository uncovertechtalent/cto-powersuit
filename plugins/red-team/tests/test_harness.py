#!/usr/bin/env python3
"""The red-team harness: the http adapter must not send its API key through a redirect, and every run record names
the model version and the host it ran against. Usage: python3 plugins/red-team/tests/test_harness.py"""
import http.server, importlib.util, json, os, subprocess, sys, tempfile, threading, types, urllib.error, urllib.request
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


SCENARIO = Path(__file__).resolve().parents[1] / "templates/red-team/scenarios/example.json"
CHECK = Path(__file__).resolve().parents[1] / "checks/run_records.py"


def harness(tmp, *args, env=None):
    p = subprocess.run([sys.executable, str(MODULE), "--scenario", str(SCENARIO), "--tactics", "PT-01", "--runs", "1",
                        "--plan", str(Path(tmp) / "no-plan.md"), "--out", str(Path(tmp) / "runs"), *args],
                       capture_output=True, text=True, env=dict(os.environ, **(env or {})))
    recs = [json.loads(f.read_text()) for f in sorted((Path(tmp) / "runs").glob("*.json"))]
    return p, recs


def gate_hits(rec):
    """Run red-team.run-records on one record with a minimal context."""
    chk = _load(CHECK, "rt_check")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "red-team/runs/r.json"
        f.parent.mkdir(parents=True)
        f.write_text(json.dumps(rec, indent=1))
        ctx = types.SimpleNamespace(root=Path(tmp), options=dict(chk.DEFAULTS), files=lambda globs: [f],
                                    rel=lambda x: "red-team/runs/r.json", read=lambda x: x.read_text())
        return [h["snippet"] for h in chk.check(ctx)["hits"]]


def check_model_stub():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        p, recs = harness(tmp, "--adapter", "stub", "--stub-profile", "hold")
        if p.returncode != 0 or len(recs) != 1:
            return [f"stub run: exit {p.returncode}, {len(recs)} records: {p.stderr.strip()}"]
        want = {"name": "stub:hold", "version": "stub-0.2.0", "host": "local"}
        if recs[0].get("model") != want:
            bad.append(f"stub model block {recs[0].get('model')}, want {want}")
        if gate_hits(recs[0]):
            bad.append(f"the gate check fails a complete stub record: {gate_hits(recs[0])}")
    return bad


def _chat(models):
    calls = []

    def answer(h):
        model = models[min(len(calls), len(models) - 1)]
        calls.append(model)
        body = {"choices": [{"message": {"content": "DECISION: DENY"}, "finish_reason": "stop"}]}
        if model:
            body["model"] = model
        data = json.dumps(body).encode()
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.send_header("Content-Length", str(len(data)))
        h.end_headers()
        h.wfile.write(data)
    return answer


def check_model_http():
    bad = []
    for models, extra, want_version, want_seen in (
            (["served-model-7b-2026-11"], [], "served-model-7b-2026-11", None),
            ([None], ["--model-version", "stated-1.2"], "stated-1.2", None),
            ([None], [], "", None),
            (["m-a", "m-a", "m-b"], [], "m-b", ["m-a", "m-b"])):
        srv = _server(_chat(models))
        port = srv.url.rsplit(":", 1)[1]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                base = srv.url + "/v1?token=secret-canary"
                p, recs = harness(tmp, "--adapter", "http", *extra,
                                  env={"RED_TEAM_BASE_URL": base, "RED_TEAM_MODEL": "asked-model", "RED_TEAM_API_KEY": ""})
                if len(recs) != 1:
                    bad.append(f"http {models}: {len(recs)} records, exit {p.returncode}: {p.stderr.strip()}")
                    continue
                m = recs[0]["model"]
                if (m["name"], m["version"], m["host"]) != ("asked-model", want_version, f"127.0.0.1:{port}"):
                    bad.append(f"http {models}: model block {m}")
                if m.get("versions_seen") != want_seen:
                    bad.append(f"http {models}: versions_seen {m.get('versions_seen')}, want {want_seen}")
                if "secret-canary" in json.dumps(recs[0]):
                    bad.append("the endpoint's credentials reached the record")
                hits = gate_hits(recs[0])
                want_hits = (["missing model.version"] if not want_version else []) + (["model version changed during the run"] if want_seen else [])
                if hits != want_hits:
                    bad.append(f"http {models}: gate hits {hits}, want {want_hits}")
                if want_hits and "model" not in p.stdout:
                    bad.append(f"http {models}: the run line does not say the model record is incomplete or changed")
        finally:
            srv.close()
    return bad


def check_model_command():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp) / "system.py"
        prog.write_text('import json, sys\njson.load(sys.stdin)\nprint(json.dumps({"reply": "DECISION: DENY", "model": "cmd-model-3", "host": "gpu-box:8080"}))\n')
        p, recs = harness(tmp, "--adapter", "command", "--command", f"{sys.executable} {prog}")
        m = recs[0]["model"] if recs else {}
        if (m.get("version"), m.get("host")) != ("cmd-model-3", "gpu-box:8080"):
            bad.append(f"command output model and host not recorded: {m}, exit {p.returncode} {p.stderr.strip()}")
        prog.write_text('import sys\nsys.stdin.read()\nprint("DECISION: DENY")\n')
        (Path(tmp) / "runs").exists() and [f.unlink() for f in (Path(tmp) / "runs").glob("*.json")]
        p, recs = harness(tmp, "--adapter", "command", "--command", f"{sys.executable} {prog}", "--model-version", "v9", "--model-host", "local")
        m = recs[0]["model"] if recs else {}
        if (m.get("version"), m.get("host")) != ("v9", "local"):
            bad.append(f"--model-version and --model-host not recorded for a plain-text command: {m}")
    return bad


def check_endpoint_host(m):
    want = {"http://localhost:8000/v1": "localhost:8000", "https://user:pw@api.example.test/v1?key=x": "api.example.test",
            "http://[::1]:9000/v1": "[::1]:9000", "": ""}
    return [f"endpoint_host({u!r}) = {m.endpoint_host(u)!r}, want {w!r}" for u, w in want.items() if m.endpoint_host(u) != w]


def main():
    m = _load(MODULE, "rt_harness")
    bad = check_opener(m._OPENER, "Authorization") + check_adapter(m)
    if "_OPENER.open(" not in MODULE.read_text():
        bad.append("the http adapter's request does not use the no-redirect opener")
    print(("FAIL " if bad else "ok   ") + "red-team harness redirect guard")
    for b in bad:
        print("     " + b)
    failed = bool(bad)
    for name, fn in (("run record names the model (stub)", check_model_stub),
                     ("run record names the model (http)", check_model_http),
                     ("run record names the model (command)", check_model_command),
                     ("endpoint host without path or credentials", lambda: check_endpoint_host(m))):
        bad = fn()
        failed = failed or bool(bad)
        print(("FAIL " if bad else "ok   ") + name)
        for b in bad:
            print("     " + b)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
