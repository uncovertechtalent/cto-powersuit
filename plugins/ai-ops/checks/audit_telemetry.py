"""The managed settings kept in the repository switch on the telemetry that the tool-call audit trail needs."""
import json
import re

ID = "ai-ops.audit-telemetry"
DESCRIPTION = ("When the repository documents an audit trail of agent tool calls, it keeps the managed settings that "
               "switch the telemetry on, and those settings send tool events to an OTLP endpoint. A developer can "
               "switch telemetry off in their shell or user settings; managed settings are the copy they cannot edit.")
DEFAULTS = {
    "managed_settings": "ai-ops/tool-audit/managed-settings.json",
    "audit_page": "docs/agent-tool-calls.md",
    "required": {"CLAUDE_CODE_ENABLE_TELEMETRY": "1"},
    "exporter_keys": ["OTEL_LOGS_EXPORTER"],
    "endpoint_keys": ["OTEL_EXPORTER_OTLP_LOGS_ENDPOINT", "OTEL_EXPORTER_OTLP_ENDPOINT"],
}
PLACEHOLDER = re.compile(r"<[^>]*>")


def check(ctx):
    o = ctx.options
    rel, page = o["managed_settings"], o["audit_page"]
    has_settings, has_page = (ctx.root / rel).is_file(), (ctx.root / page).is_file()
    if not has_settings and not has_page:
        return {"result": "n/a", "detail": f"no audit page ({page}) and no managed settings ({rel})"}
    if not has_settings:
        return {"result": "fail", "detail": f"{page} documents an audit trail; {rel} is missing",
                "hits": [{"file": page, "snippet": "audit trail documented, no managed settings that keep the telemetry on"}]}
    hits = []
    try:
        data = json.loads(ctx.read(ctx.root / rel))
    except ValueError as e:
        return {"result": "fail", "detail": f"{rel} is not valid JSON",
                "hits": [{"file": rel, "snippet": f"not valid JSON: {type(e).__name__}"}]}
    env = data.get("env") if isinstance(data, dict) else None
    if not isinstance(env, dict):
        env = {}
        hits.append({"file": rel, "snippet": "no env block"})
    for key, want in o["required"].items():
        if str(env.get(key, "")).strip() != want:
            hits.append({"file": rel, "snippet": f"env.{key} is not {want}"})
    for key in o["exporter_keys"]:
        values = [v.strip() for v in str(env.get(key, "")).split(",")]
        if "otlp" not in values:
            hits.append({"file": rel, "snippet": f"env.{key} does not name otlp"})
    endpoints = [str(env.get(k, "")).strip() for k in o["endpoint_keys"]]
    if not any(endpoints):
        hits.append({"file": rel, "snippet": "no OTLP endpoint: set " + " or ".join(o["endpoint_keys"])})
    elif any(PLACEHOLDER.search(e) for e in endpoints if e):
        hits.append({"file": rel, "snippet": "the OTLP endpoint still holds a placeholder"})
    return {"result": "fail" if hits else "pass",
            "detail": f"{rel}: {len(hits)} problems with the audit telemetry",
            "hits": hits}
