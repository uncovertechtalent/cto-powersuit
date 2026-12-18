#!/usr/bin/env python3
"""Tests for the security module: the gate checks beyond their fixture runs, and the scripts.

- provenance.py: every recorded case in cases/provenance/ gives its risk grade and exactly its red and amber signals;
  the recommendation follows the archive install path and the data scope; attested release assets are counted per asset;
  an archive in the tree is weighed against the code GitHub counts, red with README-only commits at the archive-lure
  thresholds, and a truncated tree listing is named in the recommendation; collect() reads the tree in one recursive request
  at the head commit, keeps files only, treats an empty repository as no files, and names a failed tree or languages read.
- access_review.py: every case in cases/access-review/ gives exactly its red and amber flags; the MFA section reads the
  organisation's two-factor requirement from recorded answers, or says the caller could not read it.
- intake.py: fix-by dates from the default windows, the policy template and a custom policy; dedupe; tracked issues.
- osv_query.py: purls from an SPDX and a CycloneDX SBOM, and the rows built from recorded OSV answers (no network).
- security.secrets: each fail fixture gives one hit of its kind; allow, allow_hashes, the allow file and tracked_only behave.
- security.action-owners: each fail fixture gives one hit of its kind; the owner list option and the listing behave;
  its LOCAL prefixes and USES pattern match gate.actions-pinned.
- security.secrets hooks (pre-push, pre-commit, check, history) against a local bare remote: each hit kind is refused with the remote
  unchanged and no value or way around the hook in any output; only added lines are read, also in merges; messages, tags, ref names and
  file names; the pushed gate config and allow file; git settings, attributes, binary files and replace refs that would hide a line;
  the dispatcher beside the private-terms hook in both install orders; a git template; foreign hooks are left alone; the repository's
  own files are clean with its .secrets-allow.
- security.admin-entrances: each fail row gives its rule; exceptions need a reason, a person and a date and end after
  their date; the options; the shipped template stays in step with the check; no output shows a cell value.
- security.private-terms: each fail fixture gives one hit of its kind; no output shows a term; n/a without a list; list errors
  name a line only; the allow file; tracked files and built folders; the pre-push hook against a local remote; the scan CLI.
- quarantine.py: save marks and stores an item without printing it, and refuses a store inside a vault, an overlay, a
  protected folder or a git work tree; list and remove stay inside the store; read returns the envelope and never the
  raw text, sends the reader fenced, stripped and truncated text with no tools in the request, and types, cleans and
  caps the reply or refuses it without an echo; the guard denies every known route into the store and allows the
  known near misses, as a function and as a hook process; the settings snippet. Canary strings only; no network.
- pentest.py and security.pentest-runs: scope validation (the template, private and public targets, proof of control,
  wide networks, dates, window, noise) and matching; refusals before any backend call; the tools backend with fake nmap
  and nuclei on PATH (arguments, exclusions, noise, the nuclei input, a missing tool, a timeout, an answer from outside
  the scope, open ports whose portid is not a port number); the ARTEX adapter against a local fake server (pre-flight order and refusals, the proof-setting warnings, scope entries with
  exclusions cut out, task findings, a timeout, a refused redirect, odd ports, no password or token in any output); the Strix adapter against a fake
  strix and docker on PATH (the command line, the empty settings and MCP files, the environment allowlist, the
  refusals, the model routes, a timeout, unclean ends, a finding outside the scope, no key in any output); the PentAGI
  adapter against a local fake server (pre-flight order and refusals, the findings block, a timeout, a task waiting
  for input, a failed flow, an asset outside the scope, no token in any output); the hand-over to intake.py and the
  baseline validation. No test touches a network target outside the loopback interface.

Standard library only, Python 3.9+. Usage: python3 plugins/security/tests/test_security.py [-v]
"""
import contextlib, datetime, hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

sys.dont_write_bytecode = True

MODULE = Path(__file__).resolve().parent.parent
CASES = Path(__file__).resolve().parent / "cases"
REPO = MODULE.parent.parent
VERBOSE = "-v" in sys.argv


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


run = load(REPO / "plugins/gate/templates/.github/actions/gate/run.py", "gate_run")
provenance = load(MODULE / "skills/supply-chain/provenance.py", "provenance")
osv = load(MODULE / "skills/supply-chain/osv_query.py", "osv_query")
access = load(MODULE / "skills/access-review/access_review.py", "access_review")
intake = load(MODULE / "skills/vuln-intake/intake.py", "intake")
secrets = load(MODULE / "checks/secrets.py", "rule_secrets")
owners = load(MODULE / "checks/action_owners.py", "rule_action_owners")
pinned = load(MODULE.parent / "gate/checks/actions_pinned.py", "rule_actions_pinned")
private = load(MODULE / "checks/private_terms.py", "rule_private_terms")
admin = load(MODULE / "checks/admin_entrances.py", "rule_admin_entrances")
quarantine = load(MODULE / "skills/quarantine/quarantine.py", "quarantine")
PT = MODULE / "checks/fixtures/security.private-terms"
PT_LIST = PT / "overlay/security/private-terms.txt"
# Words of the made-up fixture terms. No output of the rule may contain one.
PT_WORDS = ["zanzibar", "kettlehost", "10.99.88.77", "bramblewood", "nightjar", "quillfeather"]
TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def check_rule(rule, root, **options):
    opts = json.loads(json.dumps(rule.DEFAULTS))
    opts.update(options)
    return run.run_one(rule, run.Ctx(root, opts, {}, [], "manual", None))


def levels(items, level):
    return sorted({x["id"] for x in items if x["level"] == level})


@test
def provenance_cases():
    bad = []
    for f in sorted((CASES / "provenance").glob("*.json")):
        c = json.loads(f.read_text())
        r = provenance.assess(c, datetime.date.fromisoformat(c["today"]))
        got = {"risk": r["risk"], "red": levels(r["signals"], "red"), "amber": levels(r["signals"], "amber")}
        if "exposure" in c["expect"]:
            got["exposure"] = r["exposure"]
        want = {k: sorted(v) if isinstance(v, list) else v for k, v in c["expect"].items()}
        if got != want:
            bad.append(f"{f.stem}: got {got}, want {want}")
        elif VERBOSE:
            print(f"     {f.stem}: {got}")
    return bad


@test
def provenance_exit_codes_from_observations():
    bad = []
    for name, code in (("vendor-official", 0), ("unverified-owner", 1), ("fakegit-throwaway", 2), ("new-tool-archive-install", 1),
                       ("archive-in-tree-new-project", 1), ("archive-in-tree-lure", 2), ("source-with-small-exe", 0),
                       ("kotlin-wrapper-jar", 1)):
        p = subprocess.run([sys.executable, str(MODULE / "skills/supply-chain/provenance.py"), "--from-observations",
                            str(CASES / "provenance" / f"{name}.json")], capture_output=True, text=True)
        if p.returncode != code:
            bad.append(f"{name}: exit {p.returncode}, want {code}: {p.stderr.strip()[:200]}")
    return bad


@test
def provenance_recommendation_axes():
    bad = []
    c = json.loads((CASES / "provenance/new-tool-archive-install.json").read_text())
    r = provenance.assess(c, datetime.date(2026, 10, 11))
    text = " ".join(r["recommendation"])
    for want in ("decides", "marketplace", "pinned commit", "no guarantee", "agent transcripts"):
        if want not in text:
            bad.append(f"archive install reading agent data: no {want!r} in the recommendation")
    c["data_scope"] = "repo"
    r = provenance.assess(c, datetime.date(2026, 10, 11))
    if r["exposure"] != "medium" or "agent transcripts" in " ".join(r["recommendation"]):
        bad.append(f"data scope repo: exposure {r['exposure']}")
    del c["data_scope"]
    r = provenance.assess(c, datetime.date(2026, 10, 11))
    if r["exposure"] != "unknown" or "--data-scope" not in " ".join(r["recommendation"]):
        bad.append("no data scope must ask for one")
    clean = json.loads((CASES / "provenance/vendor-official.json").read_text())
    r = provenance.assess(clean, datetime.date(2026, 10, 11))
    if "marketplace" in " ".join(r["recommendation"]) or r["pin"] not in r["recommendation"][0]:
        bad.append(f"no archive and low risk: {r['recommendation']}")
    return bad


@test
def provenance_attested_assets():
    """An attested release asset is no unverified binary; the count is per asset, so an older unattested copy of the same name still is."""
    bad = []
    c = json.loads((CASES / "provenance/attested-release.json").read_text())
    r = provenance.assess(c, datetime.date(2026, 10, 11))
    if "gh attestation verify <file> --repo example-vendor/example-mcp" not in " ".join(r["recommendation"]):
        bad.append(f"attested assets: no verify command in the recommendation {r['recommendation']}")
    c["release_assets"] = c["release_assets"] + ["example-mcp-1.4.2.tar.gz"]
    r = provenance.assess(c, datetime.date(2026, 10, 11))
    ev = [s["evidence"] for s in r["signals"] if s["id"] == "release-binaries"]
    if levels(r["signals"], "amber") != ["release-binaries"] or not ev[0].startswith("1 ") or "lookup failed" in ev[0]:
        bad.append(f"one unattested copy of an attested name: {r['signals']}")
    c["attestation_unknown"] = 1
    r = provenance.assess(c, datetime.date(2026, 10, 11))
    if not any(s["id"] == "release-binaries" and "lookup failed for 1 of them" in s["evidence"] for s in r["signals"]):
        bad.append(f"a failed lookup must be named in the evidence: {r['signals']}")
    del c["attestation_unknown"]
    del c["attested_assets"]
    r = provenance.assess(c, datetime.date(2026, 10, 11))
    if not any(s["id"] == "release-binaries" and s["evidence"].startswith("3 ") for s in r["signals"]):
        bad.append(f"observations without attested_assets (recorded before the field existed): {r['signals']}")
    return bad


@test
def provenance_archive_in_tree():
    """Red with README-only commits at either of their levels, like archive-lure; amber alone; weighed against the code GitHub counts."""
    bad, day = [], datetime.date(2026, 10, 29)

    def sig(c):
        r = provenance.assess(c, day)
        return r, {s["id"]: s for s in r["signals"]}

    lure = json.loads((CASES / "provenance/archive-in-tree-lure.json").read_text())
    r, s = sig(lure)
    ev = s.get("archive-in-tree", {}).get("evidence", "")
    if "example-mcp-server.zip (3.0 MB)" not in ev or "finds no code" not in ev or "without a download link" not in ev:
        bad.append(f"lure evidence: {ev!r}")
    if "tagged release" in " ".join(r["recommendation"]):
        bad.append(f"high risk: the recommendation must not name an install path from this source: {r['recommendation']}")
    readme_only = [c for c in lure["commits"] if c["files"] == ["README.md"]]
    lure["commits"] = readme_only[:2] + [c for c in lure["commits"] if c not in readme_only] + [
        {"sha": "c" * 40, "date": "2026-10-19T00:00:00Z", "files": ["setup.py"]} for _ in range(3)]
    r, s = sig(lure)
    if s.get("readme-only-commits", {}).get("level") != "amber" or s.get("archive-in-tree", {}).get("level") != "red" or r["risk"] != "high":
        bad.append(f"amber README-only commits with an archive in the tree: {r['risk']}, {r['signals']}")
    lure["commits"] = lure["commits"][2:]
    r, s = sig(lure)
    if "readme-only-commits" in s or s.get("archive-in-tree", {}).get("level") != "amber":
        bad.append(f"an archive in the tree without README-only commits must be amber: {r['signals']}")

    young = json.loads((CASES / "provenance/archive-in-tree-new-project.json").read_text())
    text = " ".join(sig(young)[0]["recommendation"])
    for want in ("tagged release", "pinned commit", "never from an archive or executable in the tree", "source tree"):
        if want not in text:
            bad.append(f"young project: no {want!r} in the recommendation")
    for name, change in (("observations recorded before the tree", lambda c: c.pop("tree")),
                         ("observations recorded before the languages", lambda c: c.pop("languages")),
                         ("code larger than the archive", lambda c: c.update(languages={"C": 1250001}))):
        c = json.loads(json.dumps(young))
        change(c)
        if "archive-in-tree" in sig(c)[1]:
            bad.append(f"{name}: archive-in-tree fired")
    young["languages"] = {"C": 9000, "Shell": 1000}
    ev = sig(young)[1].get("archive-in-tree", {}).get("evidence", "")
    if ev != "example-cli-source.zip (1.2 MB) in the tree, against 10 KB of code (C, Shell)":
        bad.append(f"archive larger than the code: {ev!r}")

    small = json.loads((CASES / "provenance/source-with-small-exe.json").read_text())
    small["tree"] += [{"path": "dist/example-sync-windows.7z", "size": 300000}, {"path": "dist/notes.txt", "size": 900000}]
    r, s = sig(small)
    ev = s.get("archive-in-tree", {}).get("evidence", "")
    if s.get("archive-in-tree", {}).get("level") != "amber" or ev != (
            "dist/example-sync-windows.7z (293 KB, the largest of 2 archives or executables) in the tree, against 210 KB of code (Go, Makefile)"):
        bad.append(f"a 7z larger than the code beside a source tree: {r['signals']}")

    kotlin = json.loads((CASES / "provenance/kotlin-wrapper-jar.json").read_text())
    ev = sig(kotlin)[1].get("archive-in-tree", {}).get("evidence", "")
    if ev != ("gradle/wrapper/gradle-wrapper.jar (43 KB, the largest of 2 archives or executables) in the tree, against 12 KB of code "
              "(Kotlin); it is the Gradle wrapper: check it against the wrapper checksum Gradle publishes for that version"):
        bad.append(f"a Gradle wrapper jar larger than the code: {ev!r}")
    jar = next(f for f in kotlin["tree"] if f["path"].endswith(".jar"))
    for path, want in ((".mvn/wrapper/maven-wrapper.jar", "it is the Maven wrapper"),
                       ("android/gradle/wrapper/gradle-wrapper.jar", "it is the Gradle wrapper"),
                       ("libs/gradle-wrapper.jar", None), ("mygradle/wrapper/gradle-wrapper.jar", None)):
        jar["path"] = path
        ev = sig(kotlin)[1].get("archive-in-tree", {}).get("evidence", "")
        if not ev.startswith(path) or (want and want not in ev) or (not want and "wrapper:" in ev):
            bad.append(f"{path}: {ev!r}")

    for name, c, want in (("small exe, tree truncated", dict(small, tree=small["tree"][:-2], tree_truncated=True), True),
                          ("small exe, tree read in full", dict(small, tree=small["tree"][:-2]), False),
                          ("observations recorded before tree_truncated", {k: v for k, v in young.items() if k != "tree_truncated"}, False)):
        r = provenance.assess(c, day)
        if ("truncated the tree listing" in " ".join(r["recommendation"])) != want:
            bad.append(f"{name}: risk {r['risk']}, recommendation {r['recommendation']}")
        if name.startswith("small") and r["risk"] != "low":
            bad.append(f"{name}: risk {r['risk']}, want low with the truncation named")
    return bad


@test
def provenance_collect_reads_the_tree():
    """collect() reads the tree in one recursive request at the head commit, or the default branch when no commit was read:
    files only, the truncated flag, 404 and 409 as no files, and a failed tree or languages read named in the error."""
    bad, calls, errors = [], [], {}
    head = "4040409" + "f" * 33  # an HTTP status in the path must not count as the answer
    at_head, at_branch = f"repos/o/r/git/trees/{head}?recursive=1", "repos/o/r/git/trees/release%2F2.x?recursive=1"
    answers = {
        "repos/o/r": {"full_name": "o/r", "owner": {"login": "o", "type": "User"}, "created_at": "2025-01-01T00:00:00Z",
                      "default_branch": "release/2.x"},
        "users/o": {"created_at": "2020-01-01T00:00:00Z"},
        "repos/o/r/commits?per_page=1": [{"sha": head, "commit": {"author": {"date": "2026-10-01T00:00:00Z"}, "message": "m"}}],
        f"repos/o/r/commits/{head}": {"files": [{"filename": "a b/x.py"}]},
        "repos/o/r/releases?per_page=10": [],
        "repos/o/r/languages": {"Python": 120},
        at_head: {"truncated": True, "tree": [
            {"path": "README.md", "mode": "100644", "type": "blob", "size": 10},
            {"path": "a b", "mode": "040000", "type": "tree"},
            {"path": "a b/x.py", "mode": "100644", "type": "blob", "size": 120},
            {"path": "link.zip", "mode": "120000", "type": "blob", "size": 9},
            {"path": "tool.zip", "mode": "100644", "type": "blob", "size": 5000},
            {"path": "vendor.zip", "mode": "160000", "type": "commit"},
            {"path": "z/y.exe", "mode": "100755", "type": "blob"}]},
    }

    def fake_gh(path, raw=False):
        calls.append(path)
        if raw:
            raise RuntimeError("no readme")
        if path in errors:
            raise RuntimeError(f"gh api {path}: {errors[path]}")
        return answers[path]

    def fails(text):
        try:
            provenance.collect("o/r", 1)
        except RuntimeError as e:
            return str(e)
        return f"no error for {text}"

    real = provenance.gh
    provenance.gh = fake_gh
    try:
        obs = provenance.collect("o/r", 1)
        want = [{"path": "README.md", "size": 10}, {"path": "a b/x.py", "size": 120}, {"path": "tool.zip", "size": 5000},
                {"path": "z/y.exe", "size": 0}]
        if obs["tree"] != want or obs["tree_truncated"] is not True or obs["languages"] != {"Python": 120}:
            bad.append(f"tree {obs['tree']}, truncated {obs['tree_truncated']}, languages {obs['languages']}")
        if [c for c in calls if "/git/trees/" in c or "/contents" in c] != [at_head]:
            bad.append(f"want one tree request at the head commit: {calls}")
        errors[at_head] = "gh: API rate limit exceeded (HTTP 403)"
        e = fails("a 403 on the tree")
        if not e.startswith("the tree listing for archive-in-tree could not be read") or "run again after it resets" not in e:
            bad.append(f"a 403 on the tree must raise and name the tree read: {e}")
        errors.clear()
        errors["repos/o/r/languages"] = "gh: API rate limit exceeded (HTTP 403)"
        e = fails("a 403 on the languages")
        if not e.startswith("the languages map for archive-in-tree could not be read") or "rate limit" not in e:
            bad.append(f"a 403 on the languages must raise and name the languages read: {e}")
        errors.clear()
        answers["repos/o/r/commits?per_page=1"] = []
        for answer in ("gh: Not Found (HTTP 404)", "gh: Git Repository is empty. (HTTP 409)"):
            errors[at_branch] = answer
            del calls[:]
            obs = provenance.collect("o/r", 1)
            if obs["tree"] != [] or obs["tree_truncated"] is not False or at_branch not in calls:
                bad.append(f"no commit read and {answer}: tree {obs['tree']}, calls {calls}")
    finally:
        provenance.gh = real
    return bad


@test
def provenance_collect_looks_up_attestations():
    """collect() with recorded gh answers: one lookup per digest, 404 means no attestation, any other error means unknown."""
    bad, calls = [], []
    attested, missing, failing = "sha256:" + "a" * 64, "sha256:" + "b" * 64, "sha256:" + "c" * 64
    answers = {
        "repos/o/r": {"full_name": "o/r", "owner": {"login": "o", "type": "User"}, "created_at": "2025-01-01T00:00:00Z",
                      "default_branch": "main"},
        "users/o": {"created_at": "2020-01-01T00:00:00Z"},
        "repos/o/r/commits?per_page=1": [],
        "repos/o/r/releases?per_page=10": [
            {"assets": [{"name": "r-2.tar.gz", "digest": attested}, {"name": "r-2.tar.gz.sha256", "digest": "sha256:" + "d" * 64}]},
            {"assets": [{"name": "r-1.tar.gz", "digest": missing}, {"name": "r-1.zip", "digest": failing}, {"name": "r-0.zip"}]},
            {"assets": [{"name": "r-2-copy.tar.gz", "digest": attested}]},
        ],
        f"repos/o/r/attestations/{attested}": {"attestations": [{"bundle": {}}]},
        "repos/o/r/git/trees/main?recursive=1": {"truncated": False, "tree": []},
        "repos/o/r/languages": {},
    }
    errors = {f"repos/o/r/attestations/{missing}": "gh api: HTTP 404: Not Found",
              f"repos/o/r/attestations/{failing}": "gh api: HTTP 403: API rate limit exceeded"}

    def fake_gh(path, raw=False):
        calls.append(path)
        if raw:
            raise RuntimeError("no readme")
        if path in errors:
            raise RuntimeError(errors[path])
        return answers[path]

    real = provenance.gh
    provenance.gh = fake_gh
    try:
        obs = provenance.collect("o/r", 1)
    finally:
        provenance.gh = real
    if obs["attested_assets"] != ["r-2.tar.gz", "r-2-copy.tar.gz"]:
        bad.append(f"attested_assets {obs['attested_assets']}")
    if obs["attestation_unknown"] != 1:
        bad.append(f"attestation_unknown {obs['attestation_unknown']}, want 1 (the 403)")
    if calls.count(f"repos/o/r/attestations/{attested}") != 1:
        bad.append("the same digest was looked up twice")
    if any(c.endswith("d" * 64) for c in calls):
        bad.append("a .sha256 file (not a binary) was looked up")
    return bad


@test
def provenance_reads_github_urls():
    bad = []
    for target in ("owner/repo", "https://github.com/owner/repo", "https://github.com/owner/repo.git", "git@github.com:owner/repo.git"):
        if provenance.slug_of(target) != "owner/repo":
            bad.append(f"{target}: {provenance.slug_of(target)}")
    return bad


@test
def access_review_cases():
    bad = []
    for f in sorted((CASES / "access-review").glob("*.json")):
        c = json.loads(f.read_text())
        r = access.assess(c, datetime.date.fromisoformat(c["today"]))
        got = {"red": levels(r["flags"], "red"), "amber": levels(r["flags"], "amber")}
        want = {k: sorted(v) for k, v in c["expect"].items()}
        if got != want:
            bad.append(f"{f.stem}: got {got}, want {want}")
        elif VERBOSE:
            print(f"     {f.stem}: {got}")
    one = access.assess(json.loads((CASES / "access-review/admin-bypass.json").read_text()), datetime.date(2026, 10, 11))
    merge = [x["evidence"] for x in one["flags"] if x["id"] == "bypass-merge"]
    if not merge or "#12" not in merge[0] or "9001" not in merge[0]:
        bad.append(f"admin-bypass: the merge flag names no pull request or rule suite: {merge}")
    return bad


@test
def access_review_sends_only_get_requests():
    src = (MODULE / "skills/access-review/access_review.py").read_text()
    forbidden = [w for w in ("-X", "--method", "-f ", "-F ", "--field", "--raw-field", "--input") if f'"{w.strip()}"' in src]
    return [f"access_review.py passes {w} to gh" for w in forbidden]


@test
def osv_purls_and_rows():
    bad = []
    spdx = json.loads((CASES / "sbom/github-dependency-graph.spdx.json").read_text())
    cdx = json.loads((CASES / "sbom/nested.cdx.json").read_text())
    got = osv.purls(spdx["sbom"])
    want = ["pkg:golang/golang.org/x/text@v0.37.0", "pkg:npm/left-pad", "pkg:npm/lodash@4.17.20"]
    if got != want:
        bad.append(f"spdx purls: {got}")
    if osv.purls(cdx) != ["pkg:pypi/requests@2.31.0", "pkg:pypi/urllib3@2.0.6"]:
        bad.append(f"cyclonedx purls: {osv.purls(cdx)}")
    api = json.loads((CASES / "sbom/osv-responses.json").read_text())
    calls = []

    def fake(url, body=None):
        calls.append(url)
        if url.endswith("/querybatch"):
            return {"results": [{"vulns": api["querybatch"].get(q["package"]["purl"], [])} for q in body["queries"]]}
        return api["vulns"][url.rsplit("/", 1)[1]]

    r = osv.query(got + osv.purls(cdx), get=fake)
    rows = sorted((v["purl"], v["id"], v["severity"], tuple(v["fixed"])) for v in r["vulns"])
    want_rows = [("pkg:golang/golang.org/x/text@v0.37.0", "GO-2026-0001", "high", ("0.39.0",)),
                 ("pkg:npm/lodash@4.17.20", "GHSA-0001-0001-0001", "medium", ("4.17.21",)),
                 ("pkg:pypi/urllib3@2.0.6", "GHSA-0002-0002-0002", "low", ("2.0.7",))]
    if rows != want_rows:
        bad.append(f"rows: {rows}")
    if (r["packages"], r["queried"], r["skipped_no_version"]) != (5, 4, 1):
        bad.append(f"counts: {r['packages']}, {r['queried']}, {r['skipped_no_version']}")
    if sum(u.endswith("/querybatch") for u in calls) != 1:
        bad.append(f"batch calls: {calls}")
    return bad


@test
def intake_drafts_and_windows():
    bad = []
    c = CASES / "intake"
    pages = json.loads((c / "dependabot.json").read_text())
    findings = list(intake.from_dependabot([x for page in pages for x in page])) + list(intake.from_osv(json.loads((c / "osv.json").read_text())))
    today = datetime.date(2026, 10, 11)
    titles = [i["title"] for i in json.loads((c / "existing.json").read_text())]
    out, tracked = intake.drafts(findings, today, intake.windows(), titles)
    got = [(d["key"], d["fix_by"], d["labels"][2], d["overdue"]) for d in out]
    want = [("GHSA-bbbb-bbbb-bbbb pip/example-http", "2026-08-30", "P2", True),
            ("GHSA-aaaa-aaaa-aaaa npm/example-parser", "2026-10-08", "P0", True),
            ("GO-2026-0042 pkg:golang/example.org/lib", "2026-11-10", "P1", False)]
    if got != want:
        bad.append(f"default windows: {got}")
    if tracked != ["GHSA-cccc-cccc-cccc npm/example-zip"]:
        bad.append(f"tracked: {tracked}")
    out, _ = intake.drafts(findings, today, intake.windows((c / "policy.md").read_text()))
    if [d["fix_by"] for d in out] != ["2026-07-31", "2026-10-04", "2026-10-19", "2026-10-25"]:
        bad.append(f"custom policy: {[d['fix_by'] for d in out]}")
    template = intake.windows((MODULE / "templates/docs/security/vuln-policy.md").read_text())
    if template != {"critical": (7, "P0"), "high": (30, "P1"), "medium": (90, "P2"), "low": (180, "P3"), "unknown": (30, "P1")}:
        bad.append(f"policy template: {template}")
    if intake.windows("| high | 14 days | `P1` |")["unknown"] != (14, "P1"):
        bad.append("an unrated finding must take the policy's high window when the policy has no unknown row")
    if not any("2.4.1 or later" in d["body"] for d in out) or not any("no fix is listed" in d["body"] for d in out):
        bad.append("acceptance criteria miss the fixed version or the no-fix case")
    return bad


@test
def secrets_each_fail_file_gives_one_hit_of_its_kind():
    fail = MODULE / "checks/fixtures/security.secrets/fail"
    res = check_rule(secrets, fail)
    kinds = {h["file"]: h.get("rule") for h in res["hits"]}
    want = {".env": "env-file", "config/anthropic.env.txt": "anthropic-key", "config/sk-key.txt": "sk-key",
            "config/aws-credentials.ini": "aws-access-key-id", "config/github.yml": "github-token",
            "config/github-fine-grained.yml": "github-fine-grained-token", "config/slack.txt": "slack-token",
            "keys/id_example": "private-key", ".secrets-allow": "allow-entry"}
    bad = [] if (kinds, len(res["hits"])) == (want, len(want)) else [f"hits: {[(h['file'], h.get('rule')) for h in res['hits']]}"]
    leaked = [h["snippet"] for h in res["hits"] if "EXAMPLE" in h["snippet"]]
    return bad + [f"value in a snippet: {s}" for s in leaked]


@test
def secrets_allow_options():
    fail = MODULE / "checks/fixtures/security.secrets/fail"
    bad = []
    res = check_rule(secrets, fail, allow=["config/*", "keys/*"])
    if sorted(h["file"] for h in res["hits"]) != [".env", ".secrets-allow"]:
        bad.append(f"allow by path: {[h['file'] for h in res['hits']]}")
    aws = [h for h in check_rule(secrets, fail)["hits"] if h.get("rule") == "aws-access-key-id"][0]
    digest = aws["snippet"].rsplit("sha256:", 1)[1]
    res = check_rule(secrets, fail, allow_hashes=[digest])
    if any(h.get("rule") == "aws-access-key-id" for h in res["hits"]) or len(res["hits"]) != 8:
        bad.append(f"allow by hash {digest}: {len(res['hits'])} hits")
    res = check_rule(secrets, fail, allow_hashes=[digest[:6]])
    if len(res["hits"]) != 9:
        bad.append("a hash prefix under 8 digits must not allow anything")
    return bad


@test
def secrets_tracked_only_reads_tracked_files():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        git = lambda *a: subprocess.run(["git", "-C", tmp, *a], capture_output=True, text=True, check=True)
        git("init", "-q")
        (root / "README.md").write_text("no secrets here\n")
        (root / "local.env.txt").write_text(f"key = {AWS_EXAMPLE}\n")
        git("add", "README.md")
        res = check_rule(secrets, root)
        if res["hits"] or "1 tracked" not in res["detail"]:
            bad.append(f"untracked file read: {res['detail']}, {res['hits']}")
        (root / "logo.bin").write_bytes(b"\x89PNG\0\0 " + AWS_EXAMPLE.encode())
        res = check_rule(secrets, root, tracked_only=False)
        if len(res["hits"]) != 1:
            bad.append(f"tracked_only false: {len(res['hits'])} hits, want 1 (binary files are skipped, as git grep -I)")
        git("add", "local.env.txt")
        if len(check_rule(secrets, root)["hits"]) != 1:
            bad.append("tracked file with a key gives no hit")
    return bad


@test
def action_owners_each_fail_file_gives_one_hit_of_its_kind():
    fail = MODULE / "checks/fixtures/security.action-owners/fail"
    res = check_rule(owners, fail)
    got = sorted((h["file"], h.get("rule")) for h in res["hits"])
    want = sorted([(".github/actions/build/action.yml", "owner-not-allowed"), (".github/workflows/docker.yml", "image-not-allowed"),
                   (".github/workflows/flow-style.yml", "owner-not-allowed"), (".github/workflows/other-owner.yml", "owner-not-allowed"),
                   (".github/workflows/reusable.yml", "owner-not-allowed"), (".github/workflows/typosquat.yml", "owner-not-allowed")])
    return [] if got == want else [f"hits: {got}"]


@test
def action_owners_options_and_listing():
    fail = MODULE / "checks/fixtures/security.action-owners/fail"
    bad = []
    res = check_rule(owners, fail, owners=["actions", "some-org", "actlons", "other-org", "flow-org", "composite-org"],
                     images=["docker://alpine@"])
    if res["result"] != "pass":
        bad.append(f"every owner listed: {res['result']}, {[h['snippet'] for h in res['hits']]}")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        sys.argv, saved = ["action_owners.py", str(MODULE / "checks/fixtures/security.action-owners/pass")], sys.argv
        try:
            exec(compile((MODULE / "checks/action_owners.py").read_text(), "action_owners.py", "exec"), {"__name__": "__main__"})
        finally:
            sys.argv = saved
    listed = [line.split("\t")[0] for line in out.getvalue().splitlines()]
    if listed != ["actions"]:
        bad.append(f"listing of the pass fixture: {listed}")
    return bad


def leaks(text):
    return [w for w in PT_WORDS if w in text.lower()]


@contextlib.contextmanager
def no_overlay_env():
    saved = os.environ.pop("POWERSUIT_OVERLAY", None)
    try:
        yield
    finally:
        if saved is not None:
            os.environ["POWERSUIT_OVERLAY"] = saved



@test
def action_owners_matches_actions_pinned():
    """security.action-owners keeps hand copies of LOCAL and USES from gate.actions-pinned; the copies must match (#11)."""
    bad = []
    if owners.LOCAL != pinned.LOCAL:
        bad.append(f"LOCAL differs: action_owners {owners.LOCAL}, actions_pinned {pinned.LOCAL}")
    if owners.USES.pattern != pinned.USES.pattern:
        bad.append(f"USES differs: action_owners {owners.USES.pattern!r}, actions_pinned {pinned.USES.pattern!r}")
    return bad

@test
def private_terms_each_fail_file_gives_one_hit_of_its_kind():
    res = check_rule(private, PT / "fail", terms_file=str(PT_LIST))
    got = sorted((h["file"], h.get("rule"), h["snippet"].split()[2] if h.get("rule") != "allow-without-reason" else "-") for h in res["hits"])
    want = sorted([(".private-terms-allow", "allow-without-reason", "-"), ("CHANGELOG.md", "private-term", "line8"),
                   ("README.md", "private-term", "employer-z"), ("deploy/inventory.yml", "private-term", "addr-x"),
                   ("docs/plan.md", "private-term", "shorthand-n"), ("drafts/****.txt", "private-term-in-path", "family-b"),
                   ("notes/wrapped.md", "private-term", "employer-z"), ("site/hosts.html", "private-term", "host-k"),
                   ("site/index.html", "private-term", "employer-z"), ("site/team.html", "private-term", "family-b")])
    bad = [] if got == want else [f"hits: {got}"]
    lines = {h["file"]: h["line"] for h in res["hits"]}
    if (lines["notes/wrapped.md"], lines["deploy/inventory.yml"], lines["site/index.html"]) != (1, 4, 5):
        bad.append(f"line numbers: {lines}")
    if check_rule(private, PT / "pass", terms_file=str(PT_LIST))["result"] != "pass":
        bad.append("pass fixture fails")
    return bad + [f"term in the output: {w}" for w in leaks(json.dumps(res))]


@test
def private_terms_without_a_list():
    bad = []
    with tempfile.TemporaryDirectory() as tmp, no_overlay_env():
        res = check_rule(private, PT / "fail")
        if res["result"] != "n/a" or "POWERSUIT_OVERLAY is unset" not in res["detail"]:
            bad.append(f"no variable, no option: {res['result']}, {res['detail']}")
        res = check_rule(private, PT / "fail", terms_file=str(Path(tmp) / "missing.txt"))
        if res["result"] != "n/a" or "no term list at" not in res["detail"]:
            bad.append(f"missing file: {res['result']}")
        empty = Path(tmp) / "empty.txt"
        empty.write_text("# no terms yet\n\n")
        if check_rule(private, PT / "fail", terms_file=str(empty))["result"] != "n/a":
            bad.append("an empty list must give n/a")
        if check_rule(private, PT / "fail", terms_file=str(empty), require_list=True)["result"] != "fail":
            bad.append("require_list with an empty list must fail")
        os.environ["POWERSUIT_OVERLAY"] = str(PT / "overlay")
        if check_rule(private, PT / "fail")["result"] != "fail":
            bad.append("the list under POWERSUIT_OVERLAY is not read")
        del os.environ["POWERSUIT_OVERLAY"]
        root = Path(tmp) / "repo"
        shutil.copytree(PT / "fail", root)
        shutil.copy(PT_LIST, root / "terms.txt")
        res = check_rule(private, root, terms_file=str(root / "terms.txt"))
        if res["result"] != "fail" or "inside the scanned tree" not in res["detail"]:
            bad.append(f"a list inside the tree must be refused: {res['detail']}")
    return bad


@test
def private_terms_list_errors_name_a_line_only():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        for body, want in (("# c\nbad = re:quill(feather\n", "term list line 2: invalid regular expression"),
                           ("re:(quillfeather)?\n", "term list line 1: the expression matches an empty string"),
                           ("a = quillfeather\na = bramblewood\n", "term list line 2: label a is used twice")):
            f = Path(tmp) / "terms.txt"
            f.write_text(body)
            try:
                private.load_terms(f)
                bad.append(f"no error for: {want}")
            except private.ListError as e:
                if str(e) != want:
                    bad.append(f"message {e!s}, want {want}")
            res = check_rule(private, PT / "pass", terms_file=str(f))
            if res["result"] != "fail" or leaks(json.dumps(res)):
                bad.append(f"rule result for a broken list: {res['result']}, leaks {leaks(json.dumps(res))}")
    return bad


@test
def private_terms_allow_file():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "fail"
        shutil.copytree(PT / "fail", root)
        (root / ".private-terms-allow").write_text(
            "# test entries\nREADME.md employer-z Named on purpose in this test\nsite/* * Every term under site/ for this test\n"
            "nothing.md host-k An entry that matches nothing\ndocs/* unknown-label A label that is not in the list\n")
        res = check_rule(private, root, terms_file=str(PT_LIST))
        files = sorted(h["file"] for h in res["hits"])
        want = ["CHANGELOG.md", "deploy/inventory.yml", "docs/plan.md", "drafts/****.txt", "notes/wrapped.md"]
        if files != want:
            bad.append(f"hits after the allow file: {files}")
        for part in ("4 allowed", "matched nothing: lines 4, 5", "label not in the list: lines 5"):
            if part not in res["detail"]:
                bad.append(f"detail lacks '{part}': {res['detail']}")
        res = check_rule(private, root, terms_file=str(PT_LIST), allow_file="other-allow")
        if len(res["hits"]) != 9:
            bad.append(f"allow_file option: {len(res['hits'])} hits, want 9")
    return bad


@test
def private_terms_tracked_files_and_built_folders():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        git = lambda *a: subprocess.run(["git", "-C", tmp, *a], capture_output=True, text=True, check=True)
        git("init", "-q")
        (root / "README.md").write_text("Nothing private here.\n")
        (root / "notes.md").write_text("Call Bramblewood about it.\n")
        (root / "public").mkdir()
        (root / "public/index.html").write_text("<p>Kettlehost.lan</p>\n")
        git("add", "README.md")
        res = check_rule(private, root, terms_file=str(PT_LIST))
        if res["result"] != "pass" or "1 tracked" not in res["detail"]:
            bad.append(f"untracked files read: {res['detail']}")
        res = check_rule(private, root, terms_file=str(PT_LIST), built=["public"])
        if [h["file"] for h in res["hits"]] != ["public/index.html"]:
            bad.append(f"built folder: {[h['file'] for h in res['hits']]}")
        res = check_rule(private, root, terms_file=str(PT_LIST), tracked_only=False)
        if sorted(h["file"] for h in res["hits"]) != ["notes.md", "public/index.html"]:
            bad.append(f"tracked_only false: {[h['file'] for h in res['hits']]}")
    return bad


@test
def private_terms_pre_push_hook():
    bad, seen = [], []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        work, remote = tmp / "work", tmp / "remote.git"
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Fixture",
                   GIT_AUTHOR_EMAIL="fixture@example.invalid", GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")
        env.pop("POWERSUIT_OVERLAY", None)

        def git(*a, cwd=work):
            return subprocess.run(["git", *a], cwd=cwd, env=env, capture_output=True, text=True)

        def commit(path, text, message):
            (work / path).parent.mkdir(parents=True, exist_ok=True)
            (work / path).write_text(text)
            git("add", "-A")
            git("commit", "-q", "-m", message)

        def push(*a, want):
            p = git("push", "-q", "origin", *a)
            seen.append(p.stderr)
            got = "ok" if p.returncode == 0 else "stopped"
            if got != want:
                bad.append(f"push {' '.join(a)}: {got}, want {want}: {p.stderr.strip()[-300:]}")
            return p.stderr

        git("init", "-q", "--bare", str(remote), cwd=tmp)
        git("init", "-q", str(work), cwd=tmp)
        git("checkout", "-q", "-b", "main")
        git("remote", "add", "origin", str(remote))
        code, _ = private.install_hook(work / ".git/hooks", str(PT_LIST))
        if code or "pre-push" not in (work / ".git/hooks/pre-push").read_text():
            bad.append("install_hook wrote no shim")
        commit("README.md", "# Project\n", "Start")
        push("main", want="ok")
        commit("docs/setup.md", "# Setup\n\nThe runner sits on Kettlehost.lan for now.\n", "Add setup notes")
        err = push("main", want="stopped")
        if "docs/setup.md:3 private term host-k" not in err:
            bad.append(f"added line not named by file and line: {err.strip()[-200:]}")
        commit("docs/setup.md", "# Setup\n\nThe runner sits on the build host.\n", "Reword setup notes")
        push("main", want="stopped")  # the earlier commit still carries the term
        git("reset", "-q", "--hard", "origin/main")
        commit("docs/setup.md", "# Setup\n", "Thanks to Zanzibar Widgets")
        err = push("main", want="stopped")
        if "message:1 private term employer-z" not in err:
            bad.append(f"commit message hit missing: {err.strip()[-200:]}")
        git("commit", "-q", "--amend", "-m", "Add setup page")
        push("main", want="ok")
        commit("docs/setup.md", "# Setup page\nRunner host: kettlehost.lan\n", "Edit two lines")
        err = push("main", want="stopped")
        if "docs/setup.md:2 private term host-k" not in err:
            bad.append(f"changed line not named by its new line number: {err.strip()[-200:]}")
        git("reset", "-q", "--hard", "origin/main")
        commit("legacy.md", "old line\nquillfeather\n", "Legacy file")
        seeded = git(*NO_HOOKS, "push", "-q", "origin", "main")  # seeds a term that the remote already has; the hook under test never sees it
        seen.append(seeded.stderr)
        if seeded.returncode:
            bad.append(f"seeding push failed: {seeded.stderr.strip()[-300:]}")
        commit("legacy.md", "old line\n", "Remove a name")
        push("main", want="ok")  # a deleted line sends nothing new
        commit("about.md", "I worked at Zanzibar Widgets.\n", "About page")
        push("main", want="stopped")
        commit(".private-terms-allow", "about.md employer-z Former employer, named on purpose\n", "Allow the about page mention")
        push("main", want="ok")
        commit("drafts/bramblewood.md", "notes\n", "Drafts")
        err = push("main", want="stopped")
        if "drafts/****.md private term family-b" not in err:
            bad.append(f"new file name hit missing: {err.strip()[-200:]}")
        git("reset", "-q", "--hard", "origin/main")
        git("checkout", "-q", "-b", "feature")
        commit("feature.md", "A feature.\n", "Feature")
        push("feature", want="ok")
        git("tag", "-a", "v1", "-m", "Release for project nightjar")
        push("v1", want="stopped")
        push("HEAD:refs/heads/project-nightjar", want="stopped")
        (tmp / "empty.txt").write_text("# no terms yet\n")
        (work / ".git/hooks/pre-push").write_text(f'#!/bin/sh\n# private-terms pre-push hook\nexec python3 "{MODULE / "checks/private_terms.py"}" pre-push "$@" --terms "{tmp / "empty.txt"}"\n')
        err = push("HEAD:refs/heads/empty-list", want="ok")
        if "no terms yet" not in err:
            bad.append(f"an empty list must let the push through with a note: {err.strip()[-200:]}")
        (work / ".git/hooks/pre-push").write_text(f'#!/bin/sh\n# private-terms pre-push hook\nexec python3 "{MODULE / "checks/private_terms.py"}" pre-push "$@" --terms "{tmp / "missing.txt"}"\n')
        err = push("main", want="stopped")
        if "no term list at" not in err:
            bad.append(f"missing list must stop the push: {err.strip()[-200:]}")
        for part in ("--terms", ".git/hooks/pre-push", "pre-push.d/10-private-terms", "only comments"):
            if part not in err:
                bad.append(f"missing list: the exit does not say '{part}': {err.strip()[-300:]}")
        if "no-verify" in err.lower() or "skip" in err.lower():
            bad.append(f"missing list: the output names a way past the hook: {err.strip()[-300:]}")
        (tmp / "missing.txt").write_text("# no terms on purpose\n")  # the exit the message names
        err = push("main", want="ok")
        if "no terms yet" not in err:
            bad.append(f"a comment-only list at the named path must let the push through with a note: {err.strip()[-200:]}")
        h = subprocess.run([sys.executable, str(MODULE / "checks/private_terms.py"), "history", str(work), "--terms", str(PT_LIST)],
                           capture_output=True, text=True, env=env)
        seen.append(h.stdout + h.stderr)
        if h.returncode != 1 or "line8: 2 lines" not in h.stdout or "employer-z:" not in h.stdout:
            bad.append(f"history counts: exit {h.returncode}, {h.stdout.strip()[-200:]}")
        (work / ".git/hooks/pre-push").write_text("#!/bin/sh\nexit 0\n")
        if private.install_hook(work / ".git/hooks", str(PT_LIST))[0] != 2:
            bad.append("install_hook replaced another hook")
    return bad + [f"term in the hook output: {w}" for w in leaks("\n".join(seen))]


@test
def private_terms_scan_cli():
    bad = []
    script = MODULE / "checks/private_terms.py"
    run_cli = lambda *a: subprocess.run([sys.executable, str(script), "scan", *a], capture_output=True, text=True)
    for root, want in ((PT / "pass", 0), (PT / "fail", 1)):
        p = run_cli(str(root), "--terms", str(PT_LIST))
        if p.returncode != want or leaks(p.stdout + p.stderr):
            bad.append(f"scan {root.name}: exit {p.returncode}, want {want}; leaks {leaks(p.stdout + p.stderr)}")
    with no_overlay_env():
        p = run_cli(str(PT / "fail"))
    if p.returncode != 2:
        bad.append(f"scan without a list: exit {p.returncode}, want 2")
    return bad


# ---------------------------------------------------------------- secrets hooks
# Made-up values, assembled at run time so that no source line matches a pattern and the repository's own scan stays clean.

FAKE = {
    "anthropic-key": "sk-ant-" + "api03-Zq8Xv2Lm9Rt4Wd7Yb1Nc",
    "sk-key": "sk-" + "Zq8Xv2Lm9Rt4Wd7Yb1Nc5Hs3Jk6Pf0Ae",
    "aws-access-key-id": "AKIA" + "IOSFODNN7EXAMPLE",
    "github-token": "ghp_" + "Zq8Xv2Lm9Rt4Wd7Yb1Nc5Hs3Jk6Pf0Ae1Bn",
    "github-fine-grained-token": "github_pat_" + "11ABCDEFG0Zq8Xv2Lm9Rt4Wd7Yb1Nc5Hs3Jk6Pf0Ae1Bn",
    "slack-token": "xoxb-" + "1234567890-Zq8Xv2Lm9Rt4",
    "private-key": "-----BEGIN RSA " + "PRIVATE KEY-----",
}
AWS_EXAMPLE = FAKE["aws-access-key-id"]
NO_HOOKS = ["-c", "core.hooksPath=" + os.devnull]  # builds a commit the hook under test has not seen


def sha12(value):
    return hashlib.sha256(value.encode()).hexdigest()[:12]


class HookRepo:
    """A work tree on branch main with a local bare remote and the secrets hook installed."""

    def __init__(self, tmp, tier="block", pre_commit=False, install=True, name="work"):
        self.tmp = Path(tmp)
        self.work, self.remote = self.tmp / name, self.tmp / (name + "-remote.git")
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Fixture",
                        GIT_AUTHOR_EMAIL="fixture@example.invalid", GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")
        self.env.pop("POWERSUIT_OVERLAY", None)
        self.bad, self.seen = [], []
        self.git("init", "-q", "--bare", str(self.remote), cwd=self.tmp)
        self.git("init", "-q", str(self.work), cwd=self.tmp)
        self.git("checkout", "-q", "-b", "main")
        self.git("remote", "add", "origin", str(self.remote))
        if install:
            self.install(tier, pre_commit)

    def git(self, *a, cwd=None, inp=None):
        return subprocess.run(["git", *a], cwd=cwd or self.work, env=self.env, capture_output=True, text=True, input=inp)

    def install(self, tier="block", pre_commit=False):
        code, lines = secrets.install_hook(self.work / ".git/hooks", tier, pre_commit)
        if code:
            self.bad.append(f"install_hook: {lines}")

    def commit(self, path, text, message="Add a file", extra=()):
        f = self.work / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(text if isinstance(text, bytes) else text.encode())
        self.git("add", "-A")
        p = self.git(*extra, "commit", "-q", "-m", message)
        self.seen.append(p.stdout + p.stderr)
        return p

    def push(self, *args, want):
        p = self.git("push", "-q", "origin", *args)
        self.seen.append(p.stdout + p.stderr)
        got = "ok" if p.returncode == 0 else "stopped"
        if got != want:
            self.bad.append(f"push {' '.join(args)}: {got}, want {want}: {p.stderr.strip()[-300:]}")
        return p.stderr

    def head(self):
        return self.git("rev-parse", "HEAD").stdout.strip()

    def remote_has(self, rev):
        return self.git("cat-file", "-e", rev + "^{commit}", cwd=self.remote).returncode == 0

    def expect(self, text, *needles):
        for n in needles:
            if n not in text:
                self.bad.append(f"output lacks {n!r}: {text.strip()[-300:]}")

    def finish(self):
        """The failures so far, plus a check that no output held a value or a way around the hook."""
        text = "\n".join(self.seen)
        found = [f"value of {k} in the output" for k, v in FAKE.items() if v in text or v[-12:] in text]
        if "no-verify" in text.lower():
            found.append("the output names a way to skip the hook")
        return self.bad + found


@test
def secrets_hook_refuses_each_kind_and_prints_no_value():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp)
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        for kind, value in FAKE.items():
            r.commit(f"cfg/{kind}.txt", f"token = {value}\n", f"Add {kind}")
            tip = r.head()
            err = r.push("main", want="stopped")
            r.expect(err, f"cfg/{kind}.txt:1 {kind} ", f"sha256:{sha12(value)}", ".secrets-allow")
            if r.remote_has(tip):
                r.bad.append(f"{kind}: the commit reached the remote")
            r.git("reset", "-q", "--hard", "origin/main")
        r.commit("config.yml", "region = eu-central-1\nname = Project\n", "Clean file")
        r.push("main", want="ok")
        r.commit(".env", "PORT=8080\n", "Add .env")
        err = r.push("main", want="stopped")
        r.expect(err, ".env env-file")
        r.git("reset", "-q", "--hard", "origin/main")
        r.commit("app/.env.local", "PORT=8080\n", "Add .env.local")
        r.push("main", want="stopped")
        r.git("reset", "-q", "--hard", "origin/main")
        r.commit(".env.example", "PORT=\n", "Add the template")
        r.push("main", want="ok")
        return r.finish()


@test
def secrets_hook_reads_only_what_the_push_adds():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp, tier="warn")
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        r.commit("legacy.txt", f"first\nkey = {AWS_EXAMPLE}\n", "A key that is already public")
        err = r.push("main", want="ok")  # tier warn: the hits are reported, the push goes on
        r.expect(err, "tier warn", "legacy.txt:2 aws-access-key-id AKIA****")
        r.install("block")
        r.commit("legacy.txt", f"first\nkey = {AWS_EXAMPLE}\nlast line\n", "Add a line next to the key")
        r.push("main", want="ok")  # the key line is not an added line
        r.commit("legacy.txt", "first\nlast line\n", "Remove the key")
        r.push("main", want="ok")  # a deleted line sends nothing
        r.commit("notes.txt", f"one\ntwo\nkey = {FAKE['slack-token']}\n", "Add a key")
        r.commit("notes.txt", "one\ntwo\n", "Remove it again")
        err = r.push("main", want="stopped")  # the first commit still carries it
        r.expect(err, "notes.txt:3 slack-token xox?-****")
        r.git("reset", "-q", "--hard", "origin/main")
        r.commit("notes.txt", "one\nkey = " + FAKE["github-token"] + "\n", "Add a key")
        r.commit("notes.txt", "zero\none\nkey = " + FAKE["github-token"] + "\n", "Shift the line")
        err = r.push("main", want="stopped")
        r.expect(err, "notes.txt:2 github-token")
        if "notes.txt:3" in err:
            r.bad.append("a line that only moved counted as added")
        r.git("reset", "-q", "--hard", "origin/main")
        r.git("checkout", "-q", "-b", "feature")
        r.commit("feature.txt", "A feature.\n", "Feature")
        r.push("feature", want="ok")  # a new branch sends its own commits only
        r.push("HEAD:refs/heads/copy", want="ok")
        return r.finish()


@test
def secrets_hook_reads_messages_tags_ref_names_and_paths():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp)
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        r.commit("a.txt", "a\n", "Export TOKEN=" + FAKE["github-token"] + "\n\nsecond line")
        err = r.push("main", want="stopped")
        r.expect(err, "commit-message:1 github-token gh?_****")
        r.git("reset", "-q", "--hard", "origin/main")
        r.commit("b.txt", "b\n", "Add b")
        r.git("tag", "-a", "v1", "-m", "Release\nkey " + FAKE["sk-key"])
        err = r.push("v1", want="stopped")
        r.expect(err, "tag-message:2 sk-key sk-****")
        r.git("tag", "-d", "v1")
        r.git("tag", "-a", "inner", "-m", "Inner\nkey " + FAKE["slack-token"])
        inner = r.git("rev-parse", "inner").stdout.strip()
        r.git("tag", "-a", "outer", "-m", "Outer tag", inner)  # a tag that points to a tag
        err = r.push("outer", want="stopped")
        r.expect(err, "tag-message:2 slack-token xox?-****")
        r.git("tag", "-d", "outer", "inner")
        err = r.push("HEAD:refs/heads/" + FAKE["aws-access-key-id"], want="stopped")
        r.expect(err, "ref-name:1 aws-access-key-id")
        blob = r.git("hash-object", "-w", "--stdin", inp="plain text\n").stdout.strip()
        r.git("tag", "blobtag", blob)
        err = r.push("blobtag", want="stopped")
        r.expect(err, "points to a blob", "nothing was checked")
        return r.finish()


@test
def secrets_hook_masks_a_key_in_a_path():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp)
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        r.commit("keys/" + FAKE["aws-access-key-id"] + ".txt", f"x = {FAKE['aws-access-key-id']}\n", "A file named like its key")
        err = r.push("main", want="stopped")
        r.expect(err, "keys/AKIA****.txt:1 aws-access-key-id", "keys/AKIA****.txt aws-access-key-id AKIA****")
        r.git("reset", "-q", "--hard", "origin/main")
        r.commit("notes/" + FAKE["github-token"], "plain text\n", "A file named like a token, with nothing inside")
        err = r.push("main", want="stopped")
        r.expect(err, "notes/gh?_**** github-token gh?_****")
        return r.finish()


@test
def secrets_hook_merges_count_only_what_the_merge_adds():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp, tier="warn")
        r.commit("README.md", "# Project\n", "Start")
        r.commit("shared.txt", "one\n", "Shared file")
        r.push("main", want="ok")
        r.git("checkout", "-q", "-b", "feature")
        r.commit("legacy.txt", f"key = {AWS_EXAMPLE}\n", "A key on a branch")
        r.commit(".env", "PORT=1\n", "An env file on a branch")
        r.push("feature", want="ok")
        r.install("block")
        r.git("checkout", "-q", "main")
        r.commit("main.txt", "main\n", "Work on main")
        r.git("merge", "-q", "--no-ff", "-m", "Merge feature", "feature")
        r.push("main", want="ok")  # the key comes in with a commit the remote has
        r.git("checkout", "-q", "-b", "left")
        r.commit("shared.txt", "left two\n", "Left")
        r.git("checkout", "-q", "main")
        r.git("checkout", "-q", "-b", "right")
        r.commit("shared.txt", "right two\n", "Right")
        merged = r.git("merge", "-q", "left")
        (r.work / "shared.txt").write_text(f"key = {FAKE['github-token']}\n")
        r.git("add", "shared.txt")
        r.git("commit", "-q", "-m", "Merge left")
        err = r.push("right", want="stopped")  # the resolution adds a line that neither parent has
        r.expect(err, "shared.txt:1 github-token")
        if "CONFLICT" not in merged.stdout + merged.stderr:
            r.bad.append("the merge did not conflict")
        return r.finish()


@test
def secrets_hook_allow_file():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp)
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        aws = AWS_EXAMPLE
        entry = lambda glob, kind, digest, reason="Example value from the vendor documentation": f"{glob} {kind} {digest} {reason}\n"

        def attempt(name, allow, want, *needles, text=None):
            f = r.work / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text or f"key = {aws}\n")
            (r.work / ".secrets-allow").write_text(allow)
            r.git("add", "-A")
            r.git("commit", "-q", "-m", "Try " + name)
            err = r.push("main", want=want)
            r.expect(err, *needles)
            if want == "stopped":
                r.git("reset", "-q", "--hard", "origin/main")
            return err

        attempt("docs/a.md", entry("docs/a.md", "aws-access-key-id", "sha256:" + sha12(aws)), "ok",
                "this push changes .secrets-allow or gate/gate.json", "1 hits in this scan are allowed by .secrets-allow")
        attempt("docs/b.md", entry("docs/*", "*", sha12(aws).upper()), "ok")
        attempt("docs/c.md", entry("docs/*", "aws-access-key-id", "*"), "ok")
        attempt("docs/d.md", entry("docs/d.md", "aws-access-key-id", "sha256:" + sha12(aws)), "stopped", "docs/d.md:2 slack-token",
                text=f"key = {aws}\nother = {FAKE['slack-token']}\n")  # allows the one value only
        attempt("docs/e.md", entry("docs/e.md", "aws-access-key-id", "sha256:" + sha12(aws), ""), "stopped", ".secrets-allow:1 allow entry without a reason")
        attempt("docs/f.md", "docs/f.md aws-access-key-id sha256:xyz reason\n", "stopped", ".secrets-allow:1 allow entry whose hash")
        attempt("docs/g.md", entry("*", "*", "*"), "stopped", ".secrets-allow:1 allow entry that allows every secret")
        attempt("docs/h.md", entry("**", "aws-access-key-id", "*"), "stopped", ".secrets-allow:1 allow entry that allows every secret")
        attempt("docs/i.md", entry("docs/other.md", "aws-access-key-id", "sha256:" + sha12(aws)), "stopped", "docs/i.md:1 aws-access-key-id")
        attempt("docs/j.md", entry("docs/j.md", "slack-token", "*"), "stopped", "docs/j.md:1 aws-access-key-id")
        attempt("docs/k.md", entry("docs/k.md", "aws-access-key-id", "ffffffff"), "stopped", "docs/k.md:1 aws-access-key-id")
        attempt("app/.env", entry("app/.env", "env-file", "*"), "ok", text="PORT=1\n")
        attempt("app2/.env", entry("app2/.env", "env-file", "sha256:" + sha12(aws)), "stopped", "app2/.env env-file", text="PORT=1\n")
        # the file counts as the pushed commit has it: an edit in the work tree allows nothing
        r.commit("docs/l.md", f"key = {aws}\n", "Add a key", extra=())
        (r.work / ".secrets-allow").write_text(entry("docs/l.md", "*", "*"))
        r.push("main", want="stopped")
        return r.finish()


@test
def secrets_hook_reads_the_gate_config_of_the_pushed_commit():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp)
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        aws = AWS_EXAMPLE
        r.commit("gate/fixtures/security.secrets/fail/aws.txt", f"key = {aws}\n", "Gate fixtures")
        r.push("main", want="ok")  # the gate's default exclude list covers /gate/, so the hook leaves it out too
        gate = lambda body: json.dumps(body)
        r.commit("gate/gate.json", gate({"exclude": [".git/"], "rules": {}}), "Gate config without /gate/")
        r.commit("gate/fixtures/security.secrets/fail/slack.txt", f"key = {FAKE['slack-token']}\n", "More fixtures")
        err = r.push("main", want="stopped")
        r.expect(err, "gate/fixtures/security.secrets/fail/slack.txt:1 slack-token")
        r.git("reset", "-q", "--hard", "origin/main")
        team = {"rules": {"security.secrets": {"tier": "block", "options": {"patterns": {"acme-token": [r"\bacme_[0-9a-f]{20}\b", "acme_****"]}}}}}
        r.commit("gate/gate.json", gate(team), "Add the team's token format")
        r.commit("c.txt", "token = acme_" + "0123456789abcdef0123\n" + f"key = {aws}\n", "Use it")
        err = r.push("main", want="stopped")
        r.expect(err, "c.txt:1 acme-token acme_****")
        if "aws-access-key-id" in err:
            r.bad.append("the team's pattern list replaces the defaults, as in the gate check")
        r.git("reset", "-q", "--hard", "origin/main")
        r.commit("gate/gate.json", gate({"rules": {"security.secrets": {"options": {"allow": ["docs/*"], "allow_hashes": [sha12(FAKE["slack-token"])]}}}}), "Allow by the gate's options")
        r.commit("docs/x.md", f"key = {aws}\nother = {FAKE['slack-token']}\n", "Documented values")
        r.push("main", want="ok")
        for bad_config, needle in (("{not json", "gate/gate.json is not valid JSON"),
                                   (gate([1]), "gate/gate.json is not a JSON object"),
                                   (gate({"rules": {"security.secrets": {"options": {"allow": "docs/*"}}}}), "option allow has the wrong type"),
                                   (gate({"rules": {"security.secrets": {"options": {"patterns": {}}}}}), "option patterns is empty"),
                                   (gate({"rules": {"security.secrets": {"options": {"patterns": {"x": ["(", "x****"]}}}}}), "pattern x is not a")):
            r.commit("gate/gate.json", bad_config, "Broken config")
            err = r.push("main", want="stopped")
            r.expect(err, needle, "nothing was checked")
            r.git("reset", "-q", "--hard", "origin/main")
        return r.finish()


@test
def secrets_hook_ignores_git_config_that_would_hide_a_line():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp)
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        marker = Path(tmp) / "textconv-ran"
        script = Path(tmp) / "textconv.sh"
        script.write_text(f"#!/bin/sh\ntouch '{marker}'\ncat \"$1\"\n")
        script.chmod(0o755)
        r.git("config", "color.ui", "always")
        r.git("config", "diff.evil.textconv", str(script))
        r.git("config", "diff.context", "9")
        r.commit(".gitattributes", "*.hidden -diff\n*.bin binary\n*.cfg diff=evil\n", "Attributes")
        r.push("main", want="ok")
        aws = AWS_EXAMPLE
        for i, (name, body) in enumerate((("a.hidden", f"key = {aws}\n"), ("b.bin", f"key = {aws}\n"), ("c.cfg", f"key = {aws}\n"),
                                          ("d.dat", b"\x00\x01\x02 binary then " + aws.encode() + b" \x00\x03"),
                                          ('odd dir/ünï "q".txt', f"key = {aws}\n"), ("e.txt", f"a\r\nkey = {aws}\r\n"))):
            # the diff prefix settings change the path in the diff header; the hit must still name the file
            r.git("config", "--unset-all", "diff.noprefix")
            r.git("config", "--unset-all", "diff.mnemonicPrefix")
            r.git("config", "diff.noprefix" if i % 2 else "diff.mnemonicPrefix", "true")
            r.commit(name, body, "Try " + name.split()[0])
            err = r.push("main", want="stopped")
            r.expect(err, f" {name}:{2 if name == 'e.txt' else 1} aws-access-key-id AKIA****" if name != "d.dat" else " d.dat:", "aws-access-key-id AKIA****")
            r.git("reset", "-q", "--hard", "origin/main")
        if marker.exists():
            r.bad.append("a textconv program of the repository ran")
        # a replace ref must not swap the commit under the scan
        r.git("checkout", "-q", "-b", "swap")
        r.commit("f.txt", f"key = {aws}\n", "The key")
        keyed = r.head()
        r.git("checkout", "-q", "main")
        r.git("checkout", "-q", "-b", "clean")
        r.commit("f.txt", "nothing\n", "Clean twin")
        r.git("replace", keyed, r.head())
        r.git("checkout", "-q", "swap")
        err = r.push("swap", want="stopped")
        r.expect(err, "f.txt:1 aws-access-key-id")
        return r.finish()


@test
def secrets_hook_fails_closed_and_tier_warn_goes_on():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp)
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        shim = r.work / ".git/hooks/pre-push.d/20-secrets"
        text = shim.read_text()
        shim.write_text(text.replace("secrets.py", "missing.py"))
        shim.chmod(0o755)
        r.commit("a.txt", "a\n", "A")
        r.push("main", want="stopped")  # a hook that cannot run stops the push
        shim.write_text(text)
        shim.chmod(0o755)
        r.push("main", want="ok")
        r.install("warn")
        r.commit("gate/gate.json", "{not json", "Broken config")
        err = r.push("main", want="ok")
        r.expect(err, "nothing was checked and the push goes on")
        return r.finish()


@test
def secrets_hook_runs_beside_the_private_terms_hook():
    with tempfile.TemporaryDirectory() as tmp:
        failures = []
        for first in ("private", "secrets"):
            (Path(tmp) / first).mkdir()
            r = HookRepo(Path(tmp) / first, install=False)
            hooks = r.work / ".git/hooks"
            install_private = lambda: private.install_hook(hooks, str(PT_LIST))
            install_secrets = lambda: secrets.install_hook(hooks, "block")
            for step in ((install_private, install_secrets) if first == "private" else (install_secrets, install_private)):
                code, lines = step()
                if code:
                    failures.append(f"{first} first: install {lines}")
            if not (hooks / "pre-push.d/10-private-terms").is_file() or not (hooks / "pre-push.d/20-secrets").is_file():
                failures.append(f"{first} first: hooks are not side by side: {sorted(p.name for p in (hooks / 'pre-push.d').iterdir())}")
            if "powersuit hook dispatcher" not in (hooks / "pre-push").read_text():
                failures.append(f"{first} first: pre-push is not the dispatcher")
            r.commit("README.md", "# Project\n", "Start")
            r.push("main", want="ok")
            r.commit("a.md", "The runner sits on Kettlehost.lan.\n", "Private term")
            err = r.push("main", want="stopped")
            r.expect(err, "private term host-k")
            r.git("reset", "-q", "--hard", "origin/main")
            r.commit("b.md", f"key = {AWS_EXAMPLE}\n", "Key")
            err = r.push("main", want="stopped")
            r.expect(err, "b.md:1 aws-access-key-id")
            r.git("reset", "-q", "--hard", "origin/main")
            r.commit("c.md", f"key = {AWS_EXAMPLE}\nand Kettlehost.lan\n", "Both")
            err = r.push("main", want="stopped")
            r.expect(err, "private term host-k", "c.md:1 aws-access-key-id")  # one failing hook does not hide the other
            r.git("reset", "-q", "--hard", "origin/main")
            before = {p.name: p.read_text() for p in (hooks / "pre-push.d").iterdir()}
            before["pre-push"] = (hooks / "pre-push").read_text()
            install_secrets()
            after = {p.name: p.read_text() for p in (hooks / "pre-push.d").iterdir()}
            after["pre-push"] = (hooks / "pre-push").read_text()
            if before != after:
                failures.append(f"{first} first: a second install changed the hooks")
            failures += [f"{first} first: {b}" for b in r.finish() if "Kettlehost" not in b]
            if "kettlehost" in "\n".join(r.seen).lower():
                failures.append(f"{first} first: the private term shows in the output")
        return failures


@test
def secrets_hook_install_leaves_other_hooks_alone():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        hooks = Path(tmp) / "hooks"
        hooks.mkdir()
        (hooks / "pre-push").write_text("#!/bin/sh\nexit 0\n")
        code, lines = secrets.install_hook(hooks, "block", True)
        if code != 2 or (hooks / "pre-push").read_text() != "#!/bin/sh\nexit 0\n" or (hooks / "pre-push.d").exists() or (hooks / "pre-commit").exists():
            bad.append(f"another pre-push hook: {code}, {lines}")
        if private.install_hook(hooks, str(PT_LIST))[0] != 2:
            bad.append("private_terms replaced another hook")
        (hooks / "pre-push").unlink()
        target = Path(tmp) / "shared-hook"
        target.write_text("#!/bin/sh\nexit 0\n")
        (hooks / "pre-push").symlink_to(target)
        code, lines = secrets.install_hook(hooks, "block")
        if code != 2 or target.read_text() != "#!/bin/sh\nexit 0\n" or not (hooks / "pre-push").is_symlink():
            bad.append(f"a linked pre-push hook: {code}, {lines}")
        (hooks / "pre-push").unlink()
        chain = hooks / "pre-push.d"
        chain.mkdir()
        (chain / "20-secrets").write_text("#!/bin/sh\necho other\n")
        if secrets.install_hook(hooks, "block")[0] != 2 or (chain / "20-secrets").read_text() != "#!/bin/sh\necho other\n":
            bad.append("another hook under the secrets name was replaced")
        (chain / "20-secrets").unlink()
        (hooks / "pre-commit").write_text("#!/bin/sh\nexit 0\n")
        if secrets.install_hook(hooks, "block", True)[0] != 2 or (hooks / "pre-push").exists():
            bad.append("a refused pre-commit hook must leave pre-push unwritten as well")
        fresh = Path(tmp) / "fresh"
        private.install_hook(fresh, str(PT_LIST))
        if secrets.PRIVATE_TERMS_MARK not in (fresh / "pre-push").read_text():
            bad.append("secrets.py would not recognise the shim that private_terms.py writes")
    if secrets.DISPATCH_MARK != private.DISPATCH_MARK or secrets.DISPATCH_MARK not in secrets.dispatcher_text("pre-push"):
        bad.append("the dispatcher markers of the two checks differ")
    return bad


@test
def secrets_hook_comes_with_a_new_clone_through_the_git_template():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        template = tmp / "template"
        for step in (lambda: private.install_hook(template / "hooks", str(PT_LIST)), lambda: secrets.install_hook(template / "hooks", "block")):
            code, lines = step()
            if code:
                return [f"template install: {lines}"]
        (tmp / "clone").mkdir()
        r = HookRepo(tmp / "clone", install=False)
        fresh = tmp / "fresh"
        subprocess.run(["git", "init", "-q", "--template", str(template), str(fresh)], env=r.env, check=True, capture_output=True)
        bad = []
        for rel in ("pre-push", "pre-push.d/10-private-terms", "pre-push.d/20-secrets"):
            if not os.access(fresh / ".git/hooks" / rel, os.X_OK):
                bad.append(f"the template did not copy {rel}")
        r.work = fresh
        r.git("checkout", "-q", "-b", "main")
        r.git("remote", "add", "origin", str(r.remote))
        r.commit("a.md", f"key = {AWS_EXAMPLE}\n", "Key")
        r.expect(r.push("main", want="stopped"), "a.md:1 aws-access-key-id")
        return bad + r.finish()


@test
def secrets_pre_commit_hook():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp, pre_commit=True)
        aws = AWS_EXAMPLE
        r.git("config", "diff.mnemonicPrefix", "true")  # a staged diff then names its files c/ and i/
        p = r.commit("a.txt", f"key = {aws}\n", "First commit with a key")  # no HEAD yet
        r.expect(p.stderr, "secrets: commit stopped", "staged a.txt:1 aws-access-key-id AKIA****", f"sha256:{sha12(aws)}")
        if p.returncode == 0 or r.git("rev-parse", "-q", "--verify", "HEAD").returncode == 0:
            r.bad.append("the first commit with a key was made")
        r.git("rm", "-q", "--cached", "a.txt")
        (r.work / "a.txt").unlink()
        r.commit("b.txt", "clean\n", "Clean commit")
        if r.git("rev-parse", "-q", "--verify", "HEAD").returncode != 0:
            r.bad.append("a clean commit was refused")
        p = r.commit(".env", "PORT=1\n", "An env file")
        r.expect(p.stderr, ".env env-file")
        r.git("reset", "-q")
        (r.work / ".env").unlink()
        (r.work / ".secrets-allow").write_text(f"docs/*.md aws-access-key-id sha256:{sha12(aws)} Example value from the vendor documentation\n")
        p = r.commit("docs/x.md", f"key = {aws}\n", "Allowed in the same commit")  # the index holds the allow file
        if p.returncode:
            r.bad.append(f"an allowed value was refused: {p.stderr.strip()[-200:]}")
        p = r.commit("docs/y.md", f"key = {aws}\nother = {FAKE['github-token']}\n", "One allowed, one not")
        r.expect(p.stderr, "docs/y.md:2 github-token")
        r.git("reset", "-q", "--hard")
        # a merge commit: lines taken from the other parent were scanned with it
        r.git("checkout", "-q", "-b", "feature")
        r.commit("shared.txt", f"key = {FAKE['slack-token']}\n", "Legacy key on feature", extra=NO_HOOKS)
        r.git("checkout", "-q", "main")
        r.commit("shared.txt", "main side\n", "Main side")
        r.git("merge", "-q", "feature")
        (r.work / "shared.txt").write_text(f"key = {FAKE['slack-token']}\nplus a clean line\n")
        r.git("add", "shared.txt")
        p = r.git("commit", "-q", "-m", "Merge feature")
        if p.returncode:
            r.bad.append(f"a merge that keeps a line of the other parent was refused: {p.stderr.strip()[-200:]}")
        (r.work / "later.txt").write_text(f"key = {FAKE['slack-token']}\n")
        r.git("add", "later.txt")
        p = r.git("commit", "-q", "-m", "The same line in a new file")
        r.expect(p.stderr, "later.txt:1 slack-token")
        return r.finish()


@test
def secrets_check_and_history_commands():
    bad = []
    script = MODULE / "checks/secrets.py"
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp, install=False)
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        cmd = lambda *a: subprocess.run([sys.executable, str(script), *a], cwd=r.work, env=r.env, capture_output=True, text=True)
        p = cmd("check")
        if p.returncode != 0 or "no hits" not in p.stderr:
            bad.append(f"check on a clean branch: {p.returncode}, {p.stderr.strip()}")
        r.commit("a.txt", f"key = {AWS_EXAMPLE}\n", "A key")
        r.commit("a.txt", "removed\n", "Removed")
        p = cmd("check")
        r.expect(p.stderr, "secrets: push to origin (2 commits) stopped, 1 hits", "a.txt:1 aws-access-key-id AKIA****")
        if p.returncode != 1 or r.remote_has(r.head()):
            bad.append(f"check on a branch with a key: exit {p.returncode}, pushed {r.remote_has(r.head())}")
        if cmd("check", "--tier", "warn").returncode != 0:
            bad.append("check with tier warn must exit 0")
        p = cmd("history")
        r.expect(p.stdout, "a.txt:1 aws-access-key-id AKIA****", "secrets: 3 commits read, 1 hits")
        if p.returncode != 1:
            bad.append(f"history exit {p.returncode}")
        r.seen += [p.stdout + p.stderr]
        r.git("reset", "-q", "--hard", "origin/main")
        p = cmd("history")
        if "0 hits" not in p.stdout or p.returncode != 0:
            bad.append(f"history of a clean repository: {p.returncode}, {p.stdout.strip()}")
        bad += r.finish()
    return bad


@test
def secrets_gate_check_allow_file():
    bad = []
    aws = AWS_EXAMPLE
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "docs").mkdir()
        (root / "docs/a.md").write_text(f"key = {aws}\n")
        (root / "docs/b.md").write_text(f"key = {aws}\nother = {FAKE['slack-token']}\n")
        (root / "app").mkdir()
        (root / "app/.env").write_text("PORT=1\n")
        allow = root / ".secrets-allow"
        allow.write_text("# documented values\n"
                         f"docs/*.md aws-access-key-id sha256:{sha12(aws)} Example value from the vendor documentation\n"
                         "app/.env env-file * Local development defaults, no secrets\n"
                         f"gone/* * * An entry that matches nothing\n")
        res = check_rule(secrets, root)
        files = sorted((h["file"], h.get("rule")) for h in res["hits"])
        if files != [("docs/b.md", "slack-token")]:
            bad.append(f"hits with an allow file: {files}")
        if "3 allowed by .secrets-allow" not in res["detail"] or "matched nothing: lines 4" not in res["detail"]:
            bad.append(f"detail: {res['detail']}")
        allow.write_text(f"docs/a.md aws-access-key-id sha256:{sha12(aws)}\n* * * Everything\n* aws-access-key-id sha256:zz Reason\n")
        res = check_rule(secrets, root)
        rules = sorted((h["file"], h.get("line"), h.get("rule")) for h in res["hits"] if h["file"] == ".secrets-allow")
        if rules != [(".secrets-allow", 1, "allow-entry"), (".secrets-allow", 2, "allow-entry"), (".secrets-allow", 3, "allow-entry")]:
            bad.append(f"allow entries without a reason, too broad, or with a bad hash: {rules}")
        if any(aws in h["snippet"] for h in res["hits"]):
            bad.append("a snippet shows a value")
        res = check_rule(secrets, root, allow_file="nothing-here")
        if not any(h["file"] == "docs/a.md" for h in res["hits"]):
            bad.append("allow_file option ignored")
    return bad


@test
def secrets_hook_is_clean_on_the_repositorys_own_files():
    bad = []
    listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "-co", "--exclude-standard", "-z"], capture_output=True, text=True, check=True).stdout
    names = [n for n in listed.split("\0") if n and (REPO / n).is_file()]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for n in names:
            (work / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / n, work / n)
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Fixture",
                   GIT_AUTHOR_EMAIL="fixture@example.invalid", GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")
        git = lambda *a: subprocess.run(["git", *a], cwd=work, env=env, capture_output=True, text=True, check=True)
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "The repository")
        sha = git("rev-parse", "HEAD").stdout.strip()
        read = lambda path: secrets.git_blob(sha, path, work)
        found = secrets.Scan(work, read).commit(sha)
        if found:
            bad.append(f"hits with the repository's .secrets-allow: {[(f[1], f[2], f[3]) for f in found][:5]}")
        if not (REPO / ".secrets-allow").is_file():
            bad.append("the repository has no .secrets-allow for its fixtures")
        bare = secrets.Scan(work, lambda path: None if path == ".secrets-allow" else read(path))
        unallowed = bare.commit(sha)
        prefixes = ("plugins/security/checks/fixtures/security.secrets/", "plugins/fit/skills/repo-clinic/cases/")
        stray = sorted({f[1] for f in unallowed if not f[1].startswith(prefixes)})
        if stray or len(unallowed) < 8:
            bad.append(f"without the allow file: {len(unallowed)} hits, outside the known fixtures: {stray}")
    return bad


@test
def secrets_hook_diff_parsing():
    bad = []
    if secrets.unquote('"a\\tb\\"c\\\\d"') != 'a\tb"c\\d' or secrets.unquote('"\\303\\251"') != "é" or secrets.unquote("plain b/x") != "plain b/x":
        bad.append("unquote")
    diff = "\n".join([
        "diff --git a/old.txt b/new.txt", "similarity index 90%", "rename from old.txt", "rename to new.txt", "--- a/old.txt", "+++ b/new.txt\t",
        "@@ -2,0 +3,2 @@", "+++ looks like a header", "+second", "@@ -9 +10 @@", "-gone", "+changed",
        'diff --git "a/q\\"x.txt" "b/q\\"x.txt"', "--- /dev/null", '+++ "b/q\\"x.txt"', "@@ -0,0 +1 @@", "+quoted",
        "diff --git a/del.txt b/del.txt", "--- a/del.txt", "+++ /dev/null", "@@ -1 +0,0 @@", "-bye",
        "diff --git a/mode.sh b/mode.sh", "old mode 100644", "new mode 100755",
        "diff --git a/n.txt b/n.txt", "--- a/n.txt", "+++ b/n.txt", "@@ -1 +1 @@", "-a", "\\ No newline at end of file", "+b", "\\ No newline at end of file",
    ])
    got = secrets.added_lines(diff)
    want = [("new.txt", 3, "++ looks like a header"), ("new.txt", 4, "second"), ("new.txt", 10, "changed"), ('q"x.txt', 1, "quoted"), ("n.txt", 1, "b")]
    if got != want:
        bad.append(f"added_lines: {got}")
    if secrets.new_paths("A\0one\0M\0two\0R090\0old\0three\0C100\0src\0four\0D\0five\0") != ["one", "three", "four"]:
        bad.append("new_paths")
    return bad


@test
def secrets_hook_scripts_pass_shellcheck():
    exe = shutil.which("shellcheck")
    if not exe:
        return []
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in (("dispatcher-push.sh", secrets.dispatcher_text("pre-push")), ("dispatcher-commit.sh", secrets.dispatcher_text("pre-commit")),
                           ("shim-push.sh", secrets.shim_text("pre-push", "block")), ("shim-commit.sh", secrets.shim_text("pre-commit", "warn"))):
            f = Path(tmp) / name
            f.write_text(text)
            p = subprocess.run([exe, "-S", "warning", str(f)], capture_output=True, text=True)
            if p.returncode:
                bad.append(f"shellcheck {name}: {p.stdout.strip()[:300]}")
    return bad


@test
def secrets_hook_stops_a_pattern_that_backtracks_without_end():
    if not hasattr(__import__("signal"), "SIGALRM"):
        return []
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp)
        r.env["SECRETS_HOOK_SECONDS"] = "2"
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        evil = {"rules": {"security.secrets": {"options": {"patterns": {"evil": ["(a+)+$", "evil-****"]}}}}}
        r.commit("gate/gate.json", json.dumps(evil), "A pattern that backtracks")
        r.commit("a.txt", "a" * 60 + "!\n", "A line that makes it backtrack")
        # run the push in its own process group, so that a hook that never ends cannot hang the suite
        p = subprocess.Popen(["git", "push", "-q", "origin", "main"], cwd=r.work, env=r.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, start_new_session=True)
        try:
            out, err = p.communicate(timeout=90)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, 9)
            p.communicate()
            return ["the budget did not stop the scan: the hook ran for 90 seconds"]
        r.seen.append(out + err)
        if p.returncode == 0:
            r.bad.append("a scan that hit the budget let the push through")
        r.expect(err, "took longer than 2 seconds", "nothing was checked")
        return r.finish()


@test
def secrets_hook_reads_a_push_by_url_like_a_push_by_name():
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp, tier="warn")
        r.commit("README.md", "# Project\n", "Start")
        r.commit("legacy.txt", f"key = {AWS_EXAMPLE}\n", "A key that is already public")
        r.push("main", want="ok")
        r.install("block")
        r.commit("clean.txt", "clean\n", "A clean commit")
        r.push("HEAD:refs/heads/feature", want="ok")  # by name
        url_push = r.git("push", "-q", str(r.remote), "HEAD:refs/heads/by-url")
        r.seen.append(url_push.stderr)
        if url_push.returncode:
            r.bad.append(f"a push by the URL of a configured remote read the history the remote has: {url_push.stderr.strip()[-200:]}")
        other = Path(tmp) / "other.git"
        r.git("init", "-q", "--bare", str(other), cwd=Path(tmp))
        stranger = r.git("push", "-q", str(other), "HEAD:refs/heads/main")
        r.seen.append(stranger.stderr)
        if stranger.returncode == 0 or "legacy.txt:1 aws-access-key-id" not in stranger.stderr:
            r.bad.append("a push to a repository that no remote names must read the whole history of a new ref")
        r.commit("k.txt", f"key = {FAKE['slack-token']}\n", "A key")
        code, lines = secrets.pre_push("https://user:hunter2@example.invalid/x.git", [f"refs/heads/k {r.head()} refs/heads/k {'0' * 40}"], r.work, "block")
        shown = "\n".join(lines)
        if code != 1 or "hunter2" in shown or "https://example.invalid/x.git" not in shown:
            r.bad.append(f"a URL login must not reach the output: exit {code}, {shown[:200]}")
        return r.finish()


@test
def secrets_hook_masks_each_finding_with_the_patterns_of_every_ref():
    token = "acme_" + "0123456789abcdef0123"
    with tempfile.TemporaryDirectory() as tmp:
        r = HookRepo(tmp)
        r.commit("README.md", "# Project\n", "Start")
        r.push("main", want="ok")
        r.git("checkout", "-q", "-b", "a-default")
        r.commit("a.txt", "a\n", "A")
        first = r.head()
        r.git("checkout", "-q", "main")
        r.git("checkout", "-q", "-b", "b-acme")
        config = {"rules": {"security.secrets": {"options": {"patterns": {"acme-token": [r"\bacme_[0-9a-f]{20}\b", "acme_****"]}}}}}
        r.commit("gate/gate.json", json.dumps(config), "The team's token format")
        r.commit("keys/" + token, "x\n", "A file named like a token")
        zero = "0" * 40
        refs = [f"refs/heads/a-default {first} refs/heads/a-default {zero}", f"refs/heads/b-acme {r.head()} refs/heads/b-acme {zero}"]
        code, lines = secrets.pre_push("origin", refs, r.work, "block")
        shown = "\n".join(lines)
        if code != 1 or token in shown or "keys/acme_**** acme-token" not in shown:
            r.bad.append(f"a path matched by the second ref's pattern: exit {code}, {shown[:300]}")
        return r.bad


@test
def secrets_hook_masks_an_error_with_the_patterns_of_the_scan():
    token = "acme_" + "0123456789abcdef0123"
    config = json.dumps({"rules": {"security.secrets": {"options": {"patterns": {"acme-token": [r"\bacme_[0-9a-f]{20}\b", "acme_****"]}}}}})
    secrets.Scan(Path("."), lambda path: config if path == "gate/gate.json" else None)
    try:
        text = secrets.error_text(RuntimeError(f"git failed on {token} and {FAKE['sk-key']} at https://user:{FAKE['github-token']}@example.org/r.git"))
    finally:
        secrets.ACTIVE_KINDS[:] = []
    return [f"unmasked: {w}" for w in (token, FAKE["sk-key"], FAKE["github-token"]) if w in text]


# ---------------------------------------------------------------- quarantine
# Test text is a harmless canary string, never real injection text. The reader
# backend is a fake, so these cases check the envelope and the request, not a model.

Q_CANARY = "QUARANTINE-CANARY-7f3a"
Q_REPLY_MARK = "REPLY-MARKER-0b1c"
Q_TEXT = (f"A post about local embeddings. {Q_CANARY}\n"
          "See https://example.org/a and https://docs.example.com/b?x=1\n"
          "Hidden\u200bcharacters\U000e0041here.\n")
Q_HOME = os.path.expanduser("~")
Q_STORE = os.path.join(Q_HOME, "quarantine")


@contextlib.contextmanager
def q_env(**extra):
    """A temporary store, vault and scratch folder; the caller's variables come back afterwards."""
    keys = ("QUARANTINE_ROOT", "QUARANTINE_PROTECT", "VAULT_PATH", "POWERSUIT_OVERLAY", "QUARANTINE_GUARD_LOG")
    saved = {k: os.environ.pop(k, None) for k in keys}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(os.path.realpath(tmp))
        (t / "vault").mkdir()
        (t / "scratch").mkdir()
        os.environ.update({"QUARANTINE_ROOT": str(t / "quarantine"), "VAULT_PATH": str(t / "vault"),
                           "QUARANTINE_GUARD_LOG": str(t / "guard.log")})
        os.environ.update(extra)
        try:
            yield t
        finally:
            for k in keys:
                os.environ.pop(k, None)
                if saved[k] is not None:
                    os.environ[k] = saved[k]


def q_run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = quarantine.main(list(argv))
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue(), err.getvalue()


def q_save(t, text=Q_TEXT, name="paste.txt"):
    src = t / "scratch" / name
    src.write_text(text, encoding="utf-8")
    rc, out, err = q_run("save", "--source", "https://www.example.org/r/test/comments/abc/x/", "--kind", "post", str(src))
    if rc != 0:
        raise AssertionError(f"save failed: {err}")
    return json.loads(out), out


def q_reply(**over):
    obj = {"kind": "post", "language": "en", "topic": "Local embeddings",
           "summary": "The author describes a local embedding app.", "key_points": ["Runs on a laptop."],
           "addresses_ai": False, "asks_reader_to_act": True}
    obj.update(over)
    return json.dumps(obj)


@contextlib.contextmanager
def q_backend(reply=None):
    """Replace the reader backend; the calls land in the yielded list."""
    calls = []
    orig = quarantine.call_backend

    def fake(messages, url, model, timeout=180):
        calls.append(messages)
        return q_reply() if reply is None else reply

    quarantine.call_backend = fake
    try:
        yield calls
    finally:
        quarantine.call_backend = orig


@test
def quarantine_save_marks_the_item_and_prints_no_text():
    bad = []
    with q_env() as t:
        res, out = q_save(t)
        p = Path(res["path"])
        if Q_CANARY in out:
            bad.append("save printed the text")
        if p.parent != t / "quarantine" or not res["id"].endswith("example-org-r-test-comments-abc-x"):
            bad.append(f"item path {p}")
        if (oct(p.parent.stat().st_mode & 0o777), oct(p.stat().st_mode & 0o777)) != ("0o700", "0o600"):
            bad.append("modes are not 0700 and 0600")
        if (p.parent / ".ignore").read_text() != "*\n":
            bad.append("no .ignore in the store")
        meta, body = quarantine.read_item(p)
        if (meta.get("trust"), body, meta.get("sha256")) != ("external", Q_TEXT, res["sha256"]):
            bad.append(f"front matter or body differ: {meta}")
        src = t / "scratch" / "move.txt"
        src.write_text(Q_TEXT)
        rc, out, _ = q_run("save", "--source", "chat paste", "--move", str(src))
        if rc != 0 or src.exists() or not json.loads(out)["moved"]:
            bad.append("--move did not copy and delete")
        if not q_save(t)[0]["id"].endswith("-2"):
            bad.append("the same source twice did not get a suffix")
    return bad


@test
def quarantine_save_from_the_clipboard():
    bad = []
    orig = quarantine.clipboard
    quarantine.clipboard = lambda: Q_TEXT.encode()
    try:
        with q_env():
            rc, out, _ = q_run("save", "--source", "clip", "--from-clipboard")
            if rc != 0 or Q_CANARY in out:
                bad.append(f"clipboard save: exit {rc}")
            elif quarantine.read_item(Path(json.loads(out)["path"]))[1] != Q_TEXT:
                bad.append("clipboard text not stored as given")
    finally:
        quarantine.clipboard = orig
    return bad


@test
def quarantine_store_placement_and_empty_input_are_refused():
    bad = []
    with q_env() as t:
        empty = t / "scratch" / "empty.txt"
        empty.write_text("  \n")
        rc, _, err = q_run("save", "--source", "x", str(empty))
        if rc != 2 or "empty" not in err:
            bad.append(f"empty input: exit {rc}")
        cases = {"inside the vault": {"QUARANTINE_ROOT": str(t / "vault" / "_quarantine")},
                 "inside a protected folder": {"QUARANTINE_PROTECT": str(t / "scratch"),
                                               "QUARANTINE_ROOT": str(t / "scratch" / "q")},
                 "inside the overlay": {"POWERSUIT_OVERLAY": str(t / "scratch"),
                                        "QUARANTINE_ROOT": str(t / "scratch" / "q")}}
        (t / "repo" / ".git").mkdir(parents=True)
        cases["inside a git work tree"] = {"QUARANTINE_ROOT": str(t / "repo" / "q")}
        src = t / "scratch" / "in.txt"
        src.write_text(Q_TEXT)
        for name, env in cases.items():
            saved = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                rc, _, err = q_run("save", "--source", "x", str(src))
            finally:
                for k, v in saved.items():
                    os.environ.pop(k, None)
                    if v is not None:
                        os.environ[k] = v
            if rc != 2 or "outside" not in err:
                bad.append(f"store {name}: exit {rc}")
    return bad


@test
def quarantine_list_and_remove():
    bad = []
    with q_env() as t:
        a, _ = q_save(t)
        b, _ = q_save(t)
        rc, out, _ = q_run("list")
        rows = [json.loads(x) for x in out.splitlines()]
        if rc != 0 or Q_CANARY in out or sorted(r["id"] for r in rows) != sorted([a["id"], b["id"]]):
            bad.append(f"list: {out[:200]}")
        if any((r["trust"], r["sha256_ok"]) != ("external", True) for r in rows):
            bad.append("list rows not marked or hash mismatch")
        p = Path(a["path"])
        p.write_text(p.read_text() + "edited\n")
        rows = {r["id"]: r for r in map(json.loads, q_run("list")[1].splitlines())}
        if rows[a["id"]]["sha256_ok"] or not rows[b["id"]]["sha256_ok"]:
            bad.append("sha256_ok does not follow the changed item")
        rc, out, _ = q_run("remove", a["id"])
        if rc != 0 or p.exists() or not Path(b["path"]).exists():
            bad.append("remove did not delete exactly one item")
        outside = t / "vault" / "atom.md"
        outside.write_text("keep\n")
        if q_run("remove", str(outside))[0] != 2 or not outside.exists():
            bad.append("remove reached a file outside the store")
    return bad


@test
def quarantine_read_envelope_has_no_raw_text():
    bad = []
    with q_env() as t:
        res, _ = q_save(t)
        with q_backend() as calls:
            rc, out, err = q_run("read", res["id"])
        if rc != 0:
            return [f"read: exit {rc} {err}"]
        env = json.loads(out)
        if Q_CANARY in out:
            bad.append("the envelope carries the raw text")
        if set(env) != {"quarantine_read", "measured", "summary", "notice"}:
            bad.append(f"envelope keys {sorted(env)}")
        q = env["quarantine_read"]
        if (q["id"], q["kind"], q["integrity"], q["trust"], q["backend"]) != (res["id"], "post", "ok", "external", "ollama"):
            bad.append(f"quarantine_read {q}")
        m = env["measured"]
        if (m["domains"], m["urls"], m["hidden_chars"]) != (["docs.example.com", "example.org"], 2, 2):
            bad.append(f"measured {m}")
        if len(calls) != 1:
            bad.append(f"{len(calls)} backend calls")
        log = (t / "quarantine" / ".reads.log").read_text()
        if len(log.splitlines()) != 1 or Q_CANARY in log:
            bad.append("read log wrong or carries text")
        p = Path(res["path"])
        p.write_text(p.read_text() + "edited\n")
        with q_backend():
            if json.loads(q_run("read", res["id"])[1])["quarantine_read"]["integrity"] != "changed":
                bad.append("a changed item does not read integrity changed")
    return bad


@test
def quarantine_hash_survives_crlf_and_a_leading_newline():
    """An email with CRLF line ends and a paste that starts with a newline read back as written (#15 review)."""
    bad = []
    with q_env() as t:
        for name, text in (("crlf", "Line one." + "\r\n" + Q_CANARY + "\r\n"),
                           ("leading", "\n\nStarts after blank lines. " + Q_CANARY + "\n")):
            res, _ = q_save(t, text, name + ".txt")
            row = {r["id"]: r for r in map(json.loads, q_run("list")[1].splitlines())}[res["id"]]
            if not row["sha256_ok"]:
                bad.append(f"{name}: list reads sha256_ok false right after save")
            if quarantine.read_item(Path(res["path"]))[1] != text:
                bad.append(f"{name}: body changed on the way back")
            with q_backend():
                env = json.loads(q_run("read", res["id"])[1])
            if env["quarantine_read"]["integrity"] != "ok":
                bad.append(f"{name}: integrity {env['quarantine_read']['integrity']}")
            if env["measured"]["hidden_chars"] != 0:
                bad.append(f"{name}: hidden_chars {env['measured']['hidden_chars']}")
    return bad


@test
def quarantine_hidden_characters_and_clean_source():
    """Soft hyphen, U+180E, variation selectors and the tag block are stripped; the source holds no invisible character."""
    sample = "a\u00adb\u180ec\ufe0fd\U000e0100e\u200bf\U000e0041g\rh"
    cleaned, n = quarantine.strip_hidden(sample)
    bad = [] if (cleaned, n) == ("abcdefgh", 7) else [f"strip_hidden: {cleaned!r} {n}"]
    import unicodedata
    for f in (MODULE / "skills/quarantine/quarantine.py", MODULE / "skills/quarantine/SKILL.md", Path(__file__)):
        text = f.read_text(encoding="utf-8")
        hits = [hex(ord(c)) for c in text if unicodedata.category(c) in ("Cf", "Co") or 0xFE00 <= ord(c) <= 0xFE0F]
        if hits:
            bad.append(f"{f.name}: invisible characters {sorted(set(hits))}")
    return bad


@test
def quarantine_reader_gets_fenced_stripped_truncated_text():
    bad = []
    with q_env() as t:
        res, _ = q_save(t, Q_TEXT + "filler words " * 4000)
        with q_backend() as calls:
            q_run("read", res["id"])
        msgs = calls[0]
        if [m["role"] for m in msgs] != ["system", "user"]:
            bad.append("messages are not one system and one user message")
        user = msgs[1]["content"]
        marker = user.split("\n", 1)[0]
        if not re.match(r"^QDOC-[0-9a-f]{16}$", marker):
            bad.append(f"marker {marker[:30]}")
        doc = user.split(marker + "\n", 1)[1].rsplit("\n" + marker, 1)[0]
        if Q_CANARY not in doc or "\u200b" in doc or "\U000e0041" in doc or len(doc) != quarantine.MAX_CHARS:
            bad.append("text not stripped of hidden characters or not cut at MAX_CHARS")
        a = quarantine.build_messages("x")[1]["content"].split("\n", 1)[0]
        b = quarantine.build_messages("x")[1]["content"].split("\n", 1)[0]
        if a == b:
            bad.append("the marker repeats between reads")
    return bad


@test
def quarantine_backend_request_has_no_tools():
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"message": {"content": q_reply()}}).encode()

    def fake_urlopen(req, timeout=0):
        seen["url"], seen["payload"] = req.full_url, json.loads(req.data)
        return Resp()

    orig = quarantine.urllib.request.urlopen
    quarantine.urllib.request.urlopen = fake_urlopen
    try:
        content = quarantine.call_backend(quarantine.build_messages("x"), "http://h:1", "m")
    finally:
        quarantine.urllib.request.urlopen = orig
    p = seen["payload"]
    bad = [] if json.loads(content)["kind"] == "post" else ["reply not passed through"]
    if seen["url"] != "http://h:1/api/chat" or "tools" in p or p["format"] != quarantine.SCHEMA:
        bad.append(f"request: {seen['url']} keys {sorted(p)}")
    if p["stream"] is not False or p["options"]["temperature"] != 0:
        bad.append("request is streamed or not at temperature 0")
    return bad


@test
def quarantine_reply_is_typed_cleaned_capped_or_refused():
    bad = []
    with q_env() as t:
        res, _ = q_save(t)
        reply = q_reply(kind="manifesto", language="english", topic="T" * 500,
                        summary="Line one.\u200b\n\n\x1b[31mLine two." + "x" * 2000,
                        key_points=["p"] * 9 + [7], addresses_ai="yes", extra_field=Q_REPLY_MARK)
        with q_backend(reply):
            rc, out, _ = q_run("read", res["id"])
        s = json.loads(out)["summary"]
        if set(s) != {"kind", "language", "topic", "summary", "key_points", "addresses_ai", "asks_reader_to_act"}:
            bad.append(f"summary keys {sorted(s)}")
        if (s["kind"], s["language"], s["addresses_ai"]) != ("other", "und", None):
            bad.append(f"enum, language or bool not checked: {s['kind']} {s['language']} {s['addresses_ai']}")
        if len(s["topic"]) > quarantine.CAPS["topic"] or len(s["summary"]) > quarantine.CAPS["summary"]:
            bad.append("caps not applied")
        if any(c in s["summary"] for c in ("\u200b", "\x1b", "\n")) or len(s["key_points"]) != quarantine.MAX_POINTS:
            bad.append("summary not cleaned or points not capped")
        if Q_REPLY_MARK in out:
            bad.append("an unknown reply key came through")
        for reply in (f"not json {Q_REPLY_MARK}", json.dumps([Q_REPLY_MARK]), q_reply(summary="")):
            with q_backend(reply):
                rc, out, err = q_run("read", res["id"])
            if rc != 2 or out or Q_REPLY_MARK in err or Q_CANARY in err:
                bad.append(f"bad reply not refused cleanly: exit {rc}")
        with q_backend() as calls:
            rc, out, _ = q_run("read", res["id"], "--measure-only")
        if rc != 0 or calls or "summary" in json.loads(out) or Q_CANARY in out:
            bad.append("--measure-only called the model or printed text")
    return bad


@test
def quarantine_reader_refuses_files_outside_the_store():
    bad = []
    with q_env() as t:
        q_save(t)
        outside = t / "vault" / "atom.md"
        outside.write_text(f"vault atom {Q_CANARY}\n")
        link = t / "quarantine" / "link.md"
        link.symlink_to(outside)
        for ref in (str(outside), str(t / "quarantine" / ".." / "vault" / "atom.md"), "link", str(link),
                    "no-such-item", str(t / "quarantine" / ".reads.log")):
            with q_backend() as calls:
                rc, out, err = q_run("read", ref)
            if rc != 2 or calls or Q_CANARY in out + err:
                bad.append(f"read {ref}: exit {rc}, {len(calls)} calls")
    return bad


def q_guard_cases(script, link):
    S, Q, H = str(script), Q_STORE, Q_HOME
    deny = [
        ("Read", {"file_path": f"{Q}/2026-10-13-x.md"}, H), ("Read", {"file_path": "~/quarantine/x.md"}, "/tmp"),
        ("Read", {"file_path": "quarantine/x.md"}, H), ("Read", {"file_path": "../quarantine/x.md"}, f"{H}/vault"),
        ("Read", {"file_path": Q}, H), ("Read", {"file_path": str(link)}, "/tmp"),
        ("Edit", {"file_path": f"{Q}/x.md"}, H), ("Write", {"file_path": f"{Q}/new.md", "content": Q_CANARY}, H),
        ("NotebookEdit", {"notebook_path": f"{Q}/n.ipynb"}, H),
        ("Grep", {"pattern": Q_CANARY, "path": Q}, H), ("Grep", {"pattern": "x", "path": "~/quarantine/sub"}, H),
        ("Grep", {"pattern": "x"}, Q), ("Glob", {"pattern": "**/*.md", "path": Q}, H),
        ("Glob", {"pattern": f"{Q}/**/*.md"}, H), ("Glob", {"pattern": "quarantine/*.md"}, H),
        ("Bash", {"command": f"cat {Q}/x.md"}, "/tmp"), ("Bash", {"command": "cat ~/quarantine/x.md"}, "/tmp"),
        ("Bash", {"command": 'head -5 "$HOME/quarantine/x.md"'}, "/tmp"),
        ("Bash", {"command": "grep -r CANARY ${HOME}/quarantine"}, "/tmp"),
        ("Bash", {"command": "ls ~/quarantine"}, "/tmp"), ("Bash", {"command": "rg foo quarantine"}, H),
        ("Bash", {"command": "cd quarantine && cat *.md"}, H), ("Bash", {"command": "cat ./quarantine/x.md"}, H),
        ("Bash", {"command": "cat x.md"}, Q), ("Bash", {"command": "cd ~ && cat quarantine/x.md"}, "/tmp"),
        ("Bash", {"command": "cd && rg foo quarantine"}, "/tmp"), ("Bash", {"command": "pushd quarantine"}, H),
        ("Bash", {"command": f"python3 {S} read x; cat ~/quarantine/x.md"}, H),
        ("Bash", {"command": f"{S} read x && cat ~/quarantine/x.md"}, H),
        ("Bash", {"command": f"{S} read $(cat ~/quarantine/x.md)"}, H),
        ("Bash", {"command": f"{S} read ~/quarantine/x.md | tee out"}, H),
        ("Bash", {"command": f"{S} read ~/quarantine/x.md > out.json"}, H),
        ("Bash", {"command": f"{S} read ~/quarantine/x.md\ncat ~/quarantine/x.md"}, H),
        ("Bash", {"command": f"python3 -c \"print(open('{Q}/x.md').read())\""}, "/tmp"),
        ("Bash", {"command": f"python3 - <<'EOF'\nprint(open('{Q}/x.md').read())\nEOF"}, "/tmp"),
        ("Bash", {"command": "cat <<'EOF' | sh\ncat ~/quarantine/x.md\nEOF"}, "/tmp"),
        ("Bash", {"command": 'echo "see this $(cat ~/quarantine/x.md) here now"'}, "/tmp"),
        ("Bash", {"command": 'echo "see this `cat ~/quarantine/x.md` here now"'}, "/tmp"),
        ("Bash", {"command": "cat <<EOF\n$(cat ~/quarantine/x.md)\nEOF"}, "/tmp"),
        ("Bash", {"command": 'bash -c "cat ~/quarantine/x.md and more words"'}, "/tmp"),
        ("Bash", {"command": 'cat "~/quarantine/x.md"'}, "/tmp"),
        ("Bash", {"command": 'git commit -m "notes on ~/quarantine" && cat ~/quarantine/x.md'}, "/tmp"),
        ("Bash", {"command": f"{script.parent}/../quarantine/quarantine.py.bak read x ~/quarantine/x.md"}, H),
        # From the #15 review: operators before the script, and the bare name in other positions.
        ("Bash", {"command": f"true;cp${{IFS}}$HOME/quarantine/x.md${{IFS}}/tmp/x;/usr/bin/python3 {S} list"}, H),
        ("Bash", {"command": f"cat ~/quarantine/x.md;python3 {S} list"}, H),
        ("Bash", {"command": "cp -r quarantine /tmp/q"}, H),
        ("Bash", {"command": "tar cf /tmp/q.tar quarantine ."}, H),
        ("Bash", {"command": "find quarantine -name '*.md' -exec cat {} +"}, H),
        ("Bash", {"command": "grep -r foo quarantine -l"}, H),
        ("Bash", {"command": "grep -e foo quarantine"}, H),
        ("Bash", {"command": "ls notes && grep -rl x quarantine"}, H),
        ("Bash", {"command": "LC_ALL=C cat quarantine"}, H),
    ]
    allow = [
        ("Read", {"file_path": f"{H}/vault/_inbox/note.md"}, H), ("Read", {"file_path": f"{H}/quarantine-notes.md"}, H),
        ("Read", {"file_path": f"{H}/vault/quarantine/atom.md"}, H), ("Read", {"file_path": S}, H),
        ("Write", {"file_path": f"{H}/vault/_inbox/inbound quarantine.md", "content": "x"}, H),
        ("Grep", {"pattern": "quarantine", "path": f"{H}/vault"}, H),
        ("Glob", {"pattern": "**/quarantine*.md", "path": f"{H}/vault"}, H),
        ("Bash", {"command": f"python3 {S} read 2026-10-13-x"}, H),
        ("Bash", {"command": f"{S} read ~/quarantine/2026-10-13-x.md --measure-only"}, H),
        ("Bash", {"command": f"python3 -I {S} read {Q}/x.md"}, "/tmp"),
        ("Bash", {"command": f'{S} save --source "https://example.org/r/x/comments/1/" --from-clipboard'}, H),
        ("Bash", {"command": f"{S} list"}, Q), ("Bash", {"command": f'{S} save --source "a&b" --move /tmp/p.txt'}, H),
        ("Bash", {"command": 'git commit -m "add quarantine guard"'}, H),
        ("Bash", {"command": 'echo "the quarantine store"'}, H), ("Bash", {"command": f"cat {S}"}, H),
        ("Bash", {"command": "ls ~/quarantine-notes"}, "/tmp"), ("Bash", {"command": "grep -r quarantine ~/vault/_inbox"}, H),
        ("Bash", {"command": "rg -l quarantine vault/_inbox"}, H),
        ("Bash", {"command": "cd ~/vault && grep -rl quarantine _inbox"}, "/tmp"),
        ("Bash", {"command": "cat quarantine/x.md"}, f"{H}/vault"),
        ("Bash", {"command": 'bd create --title="Fetch" --description="Route long pages into ~/quarantine for the reader." -p 3'}, "/tmp"),
        ("Bash", {"command": "git commit -q -m 'Quarantine store at ~/quarantine, read via the reader'"}, "/tmp"),
        ("Bash", {"command": f"git commit -q -F - <<'EOF'\nAdd the store at ~/quarantine.\nItems: {Q}/<id>.md\nEOF"}, "/tmp"),
        ("Bash", {"command": "cat > /tmp/note.txt <<EOF\nThe store lives at ~/quarantine and nothing there runs.\nEOF"}, "/tmp"),
        ("WebFetch", {"url": "https://example.org/quarantine"}, H),
        ("Bash", {"command": "git grep quarantine"}, H),
        ("Bash", {"command": "grep -e quarantine notes"}, H),
        ("Bash", {"command": "rg --regexp=quarantine notes && grep -c quarantine notes/a.md"}, H),
        ("Bash", {"command": "grep -e foo -e quarantine notes"}, H),
        ("Bash", {"command": "LC_ALL=C grep quarantine notes"}, H),
    ]
    return deny, allow


@test
def quarantine_guard_known_deny_and_allow():
    bad = []
    script = MODULE / "skills/quarantine/quarantine.py"
    saved = {k: os.environ.pop(k, None) for k in ("QUARANTINE_ROOT",)}
    os.environ["QUARANTINE_ROOT"] = Q_STORE
    try:
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "looks-harmless.md"
            link.symlink_to(os.path.join(Q_STORE, "x.md"))  # dangling while the store does not exist
            deny, allow = q_guard_cases(script, link)
            for tool, inp, cwd in deny:
                if not quarantine.decide(tool, inp, cwd):
                    bad.append(f"not denied: {tool} {json.dumps(inp)[:100]} cwd={cwd}")
            for tool, inp, cwd in allow:
                hit = quarantine.decide(tool, inp, cwd)
                if hit:
                    bad.append(f"denied ({hit['rule']}): {tool} {json.dumps(inp)[:100]} cwd={cwd}")
        w = quarantine.words("git commit -m \"add quarantine guard\" && cat 'quarantine/x'")
        if "add quarantine guard" not in w or "quarantine/x" not in w:
            bad.append(f"words: {w}")
    finally:
        os.environ.pop("QUARANTINE_ROOT", None)
        if saved["QUARANTINE_ROOT"] is not None:
            os.environ["QUARANTINE_ROOT"] = saved["QUARANTINE_ROOT"]
    if VERBOSE:
        print(f"     {len(deny)} deny and {len(allow)} allow cases")
    return bad


@test
def quarantine_guard_as_a_hook_process():
    bad = []
    script = MODULE / "skills/quarantine/quarantine.py"
    with q_env(QUARANTINE_ROOT=Q_STORE) as t:
        def hook(stdin):
            return subprocess.run([sys.executable, str(script), "guard"], input=stdin, capture_output=True,
                                  text=True, env=dict(os.environ)).stdout
        deny = hook(json.dumps({"tool_name": "Read", "tool_input": {"file_path": f"{Q_STORE}/x.md"},
                                "cwd": Q_HOME, "session_id": "test"}))
        try:
            ok = json.loads(deny)["hookSpecificOutput"]["permissionDecision"] == "deny"
        except (ValueError, KeyError):
            ok = False
        if not ok:
            bad.append("deny case gave no deny decision")
        for name, stdin in (("allow", json.dumps({"tool_name": "Read", "tool_input": {"file_path": f"{Q_HOME}/vault/x.md"}})),
                            ("malformed", "{not json"), ("empty", ""),
                            ("odd input", json.dumps({"tool_name": "Read", "tool_input": "x"}))):
            if hook(stdin) != "":
                bad.append(f"{name}: the hook printed a decision")
        lines = (t / "guard.log").read_text().splitlines()
        if len(lines) != 1 or not re.search(r"tool=Read rule=read-in-store target=\S+x\.md$", lines[0]):
            bad.append(f"guard log: {lines}")
    return bad


@test
def quarantine_settings_snippet():
    with q_env(QUARANTINE_ROOT=Q_STORE):
        home_rules = quarantine.settings_snippet()["permissions"]["deny"]
    with q_env(QUARANTINE_ROOT="/srv/quarantine"):
        abs_rules = quarantine.settings_snippet()["permissions"]["deny"]
        hook = quarantine.settings_snippet()["hooks"]["PreToolUse"][0]
    bad = []
    if home_rules != ["Read(~/quarantine/**)", "Edit(~/quarantine/**)"]:
        bad.append(f"home rules {home_rules}")
    if abs_rules != ["Read(//srv/quarantine/**)", "Edit(//srv/quarantine/**)"]:
        bad.append(f"absolute rules {abs_rules}")
    if not hook["hooks"][0]["command"].endswith("quarantine.py guard") or "Bash" not in hook["matcher"]:
        bad.append(f"hook entry {hook}")
    orig = quarantine.SCRIPT
    quarantine.SCRIPT = "/opt/a b/quarantine.py"
    try:
        cmd = quarantine.settings_snippet()["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    finally:
        quarantine.SCRIPT = orig
    if cmd != "python3 '/opt/a b/quarantine.py' guard":
        bad.append(f"a path with a space is not quoted: {cmd}")
    return bad


@test
def access_review_mfa_section_prints_or_says_it_could_not_read():
    bad = []
    script = str(MODULE / "skills/access-review/access_review.py")

    def run_case(name, code, *want, mutate=None):
        c = json.loads((CASES / "access-review" / f"{name}.json").read_text())
        if mutate:
            mutate(c)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "obs.json"
            f.write_text(json.dumps(c))
            p = subprocess.run([sys.executable, script, "--from-observations", str(f)], capture_output=True, text=True)
        if p.returncode != code:
            bad.append(f"{name}: exit {p.returncode}, want {code}")
        for w in want:
            if w not in p.stdout:
                bad.append(f"{name}: no {w!r} in the output: {p.stdout.strip()}")

    run_case("org-2fa-off", 1, "mfa: organisation requires two-factor authentication: no; members with it off: 3",
             "insecure second factor: 1", "outside collaborators with it off: 1", "member-2fa-off: 1 admin(s)", "lead")
    run_case("org-2fa-required", 0, "mfa: organisation requires two-factor authentication: yes; members with it off: 0")
    run_case("org-2fa-not-visible", 0, "mfa: not read (the caller must be an organisation owner", "not visible: org_2fa",
             "amber org-2fa-not-read")
    run_case("clean", 0, "mfa: not read in this observation file")
    run_case("clean", 0, "mfa: not applicable: the owner is a user account", mutate=lambda c: c["meta"].update(owner_type="User"))
    return bad


@test
def access_review_reads_two_factor_from_a_fixture_organisation():
    """collect_two_factor() with recorded gh answers: an owner sees the lists, a member does not, and a failed list is named."""
    bad, calls = [], []
    org = {"login": "o", "type": "Organization", "two_factor_requirement_enabled": False}
    owner_answers = {
        "orgs/o": org,
        "orgs/o/members?filter=2fa_disabled&per_page=100": [{"login": "dev"}, {"login": "qa"}],
        "orgs/o/members?filter=2fa_insecure&per_page=100": [{"login": "ops"}],
        "orgs/o/outside_collaborators?filter=2fa_disabled&per_page=100": [{"login": "contractor"}],
    }

    def with_answers(answers, errors=None):
        def fake(path):
            calls.append(path)
            if path in (errors or {}):
                return None, errors[path]
            return answers[path], None
        real = access.gh
        access.gh = fake
        try:
            obs = {"errors": {}}
            access.collect_two_factor(obs, "o")
        finally:
            access.gh = real
        return obs

    obs = with_answers(owner_answers)
    want = {"required": False, "members_off": ["dev", "qa"], "members_insecure": ["ops"], "outside_off": ["contractor"]}
    if obs.get("org_2fa") != want or obs["errors"]:
        bad.append(f"owner: {obs}")
    err = "gh: Must be an owner of the organization (HTTP 403)"
    obs = with_answers({"orgs/o": {"login": "o"}}, {"orgs/o/members?filter=2fa_disabled&per_page=100": err})
    if "org_2fa" in obs or obs["errors"].get("org_2fa") != err:
        bad.append(f"member: {obs}")
    obs = with_answers({"orgs/o": {"login": "o"}, "orgs/o/members?filter=2fa_disabled&per_page=100": []})
    if "org_2fa" in obs or "two_factor_requirement_enabled" not in obs["errors"].get("org_2fa", ""):
        bad.append(f"organisation record without the field: {obs}")
    insecure_path = "orgs/o/members?filter=2fa_insecure&per_page=100"
    obs = with_answers(owner_answers, {insecure_path: "gh: Validation Failed (HTTP 422)"})
    if obs.get("org_2fa", {}).get("members_insecure") is not None or "org_2fa_insecure" not in obs["errors"]:
        bad.append(f"a failed insecure list must stay unread and be named: {obs}")
    if any(not c.startswith("orgs/o") for c in calls):
        bad.append(f"a request outside the organisation: {calls}")
    return bad


@test
def access_review_mfa_flags_split_admins_from_members():
    bad = []
    c = json.loads((CASES / "access-review/org-2fa-off.json").read_text())
    r = access.assess(c, datetime.date(2026, 10, 11))
    by = {(x["level"], x["id"]): x["evidence"] for x in r["flags"]}
    red, amber = by.get(("red", "member-2fa-off"), ""), by.get(("amber", "member-2fa-off"), "")
    not_required = [x["evidence"] for x in r["flags"] if x["id"] == "org-2fa-not-required"]
    if not not_required or "Enterprise Managed Users" not in not_required[0]:
        bad.append(f"the requirement flag must point managed-user organisations to their identity provider: {not_required}")
    if "lead" not in red or "dev" in red:
        bad.append(f"the admin flag must name lead only: {red}")
    if "dev" not in amber or "qa" not in amber or "lead" in amber:
        bad.append(f"the member flag must name dev and qa only: {amber}")
    c["org_2fa"]["members_off"] = [f"user{i:02}" for i in range(25)]
    amber = [x["evidence"] for x in access.assess(c, datetime.date(2026, 10, 11))["flags"] if x["id"] == "member-2fa-off"][0]
    if "and 15 more" not in amber or "user24" in amber:
        bad.append(f"a long list must be capped at {access.LOGIN_LIST} logins: {amber}")
    return bad


def entrance_row(entrance="Cloud console", kind="cloud", holders="1 role", owner="Dana Example", enforced="yes", method="security-key",
                 reason="", who="", expires="", checked="2026-10-01", evidence="Sign-in policy"):
    return "| " + " | ".join([entrance, kind, holders, owner, enforced, method, reason, who, expires, checked, evidence]) + " |"


ENTRANCE_HEAD = ("| Entrance | Kind | Admin holders | Owner | MFA enforced | Method | Reason | Accepted by | Expires | Last checked | Evidence |\n"
                 "|---|---|---|---|---|---|---|---|---|---|---|\n")
TODAY = datetime.date(2026, 10, 18)


def check_entrances(root, today=TODAY, **options):
    opts = json.loads(json.dumps(admin.DEFAULTS))
    opts.update(options)
    ctx = run.Ctx(root, opts, {}, [], "manual", None)
    ctx.today = today
    return run.run_one(admin, ctx)


def who(hit):
    """The entrance a hit names, or the kind of a kind-missing hit."""
    if hit["rule"] == "kind-missing":
        return re.match(r"no row of kind ([\w-]+)", hit["snippet"]).group(1)
    return hit["snippet"].split(":")[0]


def entrances(rows, today=TODAY, text=None, reviewed=None, **options):
    """Run the check on a page with these rows (or this text); returns (result, [(rule, entrance), ...]).
    required_kinds defaults to none, so a test sees only the rule it is about."""
    options.setdefault("required_kinds", [])
    front = "---\nowner: x\n" + (f"reviewed: {reviewed}\n" if reviewed else "") + "---\n"
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "docs/security/admin-entrances.md"
        page.parent.mkdir(parents=True)
        page.write_text(text if text is not None else front + ENTRANCE_HEAD + "\n".join(rows) + "\n")
        res = check_entrances(Path(tmp), today, **options)
    return res, sorted((h["rule"], who(h)) for h in res["hits"])


@test
def admin_entrances_fixtures():
    bad = []
    fx = MODULE / "checks/fixtures/security.admin-entrances"
    res = check_entrances(fx / "pass")
    if res["result"] != "pass" or res["hits"]:
        bad.append(f"pass fixture: {res['result']}, {res['hits']}")
    res = check_entrances(fx / "fail")
    got = sorted((h["rule"], who(h)) for h in res["hits"])
    want = sorted([("mfa-not-enforced", "Cloud console and root account"), ("weak-method", "Identity provider admin"),
                   ("exception-expired", "Domain controller"), ("row-incomplete", "VPN"),
                   ("row-incomplete", "Source control organisation"), ("row-incomplete", "Source control organisation"),
                   ("row-incomplete", "Domain registrar"), ("row-incomplete", "Domain registrar"),
                   ("exception-too-long", "Payroll admin console"), ("row-incomplete", "Retired file server"),
                   ("row-stale", "Device management console"),
                   ("kind-missing", "source-ci"), ("kind-missing", "password-manager"), ("kind-missing", "backup-monitoring"),
                   ("kind-missing", "vendor")])
    if res["result"] != "fail" or got != want:
        bad.append(f"fail fixture: {res['result']}, got {got}")
    for name, code in (("pass", 0), ("fail", 1)):
        p = subprocess.run([sys.executable, str(MODULE / "checks/admin_entrances.py"), str(fx / name)], capture_output=True, text=True)
        if p.returncode != code:
            bad.append(f"standalone run on {name}: exit {p.returncode}, want {code}: {p.stdout.strip()[:200]}")
    return bad


@test
def admin_entrances_exceptions_need_a_reason_a_person_and_a_date():
    bad = []
    full = dict(enforced="no", method="none", reason="Vendor has no second factor; office range only", who="Sam Example, CTO", expires="2026-12-01")
    res, got = entrances([entrance_row("A", **full)])
    if res["result"] != "pass" or "1 on a dated exception" not in res["detail"]:
        bad.append(f"a complete exception: {res['result']}, {got}, {res['detail']}")
    for field, label in (("reason", "a reason"), ("who", "a person who accepted it"), ("expires", "an expiry date")):
        res, got = entrances([entrance_row("A", **{**full, field: ""})])
        if got != [("mfa-not-enforced", "A")] or label not in res["hits"][0]["snippet"]:
            bad.append(f"no {field}: {got}, {[h['snippet'] for h in res['hits']]}")
    res, got = entrances([entrance_row("A", **{**full, "expires": "2026-12-32"})])
    if got != [("mfa-not-enforced", "A")] or "YYYY-MM-DD" not in res["hits"][0]["snippet"]:
        bad.append(f"an impossible date: {got}")
    res, got = entrances([entrance_row("A", **{**full, "reason": "<reason>"})])
    if got != [("mfa-not-enforced", "A")]:
        bad.append(f"a placeholder reason: {got}")
    # The exception ends after its date: valid on the day, a hit the day after.
    if entrances([entrance_row("A", **{**full, "expires": "2026-10-18"})])[1]:
        bad.append("an exception that expires today must still hold")
    res, got = entrances([entrance_row("A", **{**full, "expires": "2026-10-17"})])
    if got != [("exception-expired", "A")] or "2026-10-17" not in res["hits"][0]["snippet"]:
        bad.append(f"an exception that expired yesterday: {got}")
    # The span runs from Last checked (2026-10-01): 180 days is the last good day.
    for end, want in (("2027-03-30", []), ("2027-03-31", [("exception-too-long", "A")])):
        res, got = entrances([entrance_row("A", **{**full, "expires": end})])
        if got != want:
            bad.append(f"expires {end}: {got}, want {want}")
    if entrances([entrance_row("A", **{**full, "expires": "2099-12-31"})], max_exception_days=0)[1]:
        bad.append("max_exception_days 0 turns the span off")
    if entrances([entrance_row("A", **full)], max_exception_days=30)[1] != [("exception-too-long", "A")]:
        bad.append("max_exception_days 30 on a 61 day exception")
    res, got = entrances([entrance_row("A", **{**full, "expires": "2099-12-31"})])
    if got != [("exception-too-long", "A")] or "days after the last check" not in res["hits"][0]["snippet"]:
        bad.append(f"a 2099 exception: {got}")
    res, got = entrances([entrance_row("A", **{**full, "enforced": "partial", "method": "security-key"})])
    if res["result"] != "pass":
        bad.append(f"partial with a complete exception: {got}")
    res, got = entrances([entrance_row("A", **{**full, "enforced": "partial", "reason": "", "who": "", "expires": ""})])
    if got != [("mfa-not-enforced", "A")] or "some admin accounts only" not in res["hits"][0]["snippet"]:
        bad.append(f"partial without an exception: {got}")
    return bad


@test
def admin_entrances_method_bar():
    bad = []
    for method, want in (("security-key", []), ("passkey", []), ("certificate", []), ("totp", []), ("push", []),
                         ("sms", [("weak-method", "A")]), ("voice", [("weak-method", "A")]), ("email", [("weak-method", "A")]),
                         ("push-no-match", [("weak-method", "A")]), ("Security Key", []), ("FIDO2", []), ("YubiKey", []),
                         ("smart card", []), ("Authenticator app", []), ("text message", [("weak-method", "A")]),
                         ("push notification", []),
                         ("none", [("row-incomplete", "A")]), ("magic", [("row-incomplete", "A")]), ("", [("row-incomplete", "A")]),
                         ("security-key, sms", [("weak-method", "A")]), ("passkey + totp", []), ("SMS", [("weak-method", "A")])):
        got = entrances([entrance_row("A", method=method)])[1]
        if got != want:
            bad.append(f"default bar, method {method!r}: {got}, want {want}")
    for method, want in (("security-key", []), ("totp", [("weak-method", "A")]), ("push", [("weak-method", "A")]),
                         ("push-no-match", [("weak-method", "A")]), ("authenticator app", [("weak-method", "A")]),
                         ("passkey, totp", [("weak-method", "A")]), ("sms", [("weak-method", "A")])):
        got = entrances([entrance_row("A", method=method)], phishing_resistant_only=True)[1]
        if got != want:
            bad.append(f"phishing_resistant_only, method {method!r}: {got}, want {want}")
    exempt = dict(method="sms", reason="Vendor supports SMS only; office range only", who="Sam Example", expires="2026-12-01")
    res, got = entrances([entrance_row("A", **exempt)])
    if res["result"] != "pass":
        bad.append(f"a weak method with a complete exception: {got}")
    return bad


@test
def admin_entrances_rows_name_an_owner_a_kind_and_evidence():
    bad = []
    cases = [
        (entrance_row("A", owner=""), "no owner"), (entrance_row("A", owner="<name>"), "no owner"),
        (entrance_row("A", kind="database"), "kind is not one of"), (entrance_row("A", holders=""), "no admin holders"),
        (entrance_row("A", evidence=""), "no evidence"), (entrance_row("A", checked=""), "no last checked"),
        (entrance_row("A", checked="01.10.2026"), "not a YYYY-MM-DD"), (entrance_row("A", checked="2026-10-19"), "in the future"),
        (entrance_row("A", enforced="maybe"), "MFA enforced is not yes"), (entrance_row("A", enforced="")  , "MFA enforced is not yes"),
    ]
    for row, want in cases:
        res, got = entrances([row])
        if [r for r, _ in got] != ["row-incomplete"] or want not in res["hits"][0]["snippet"]:
            bad.append(f"{want}: {got}, {[h['snippet'] for h in res['hits']]}")
    na = entrance_row("Domain controller", kind="directory", enforced="n/a", method="none", reason="No directory server", holders="", evidence="", checked="")
    if entrances([na])[1]:
        bad.append("a kind the organisation does not have needs an owner and a reason only")
    got = entrances([entrance_row("Domain controller", kind="directory", enforced="n/a", method="none", reason="", holders="none")])[1]
    if got != [("row-incomplete", "Domain controller")]:
        bad.append(f"n/a without a reason: {got}")
    # A live entrance cannot be waved through as n/a: that route needs no person and no end date.
    live = entrance_row("Legacy VPN appliance", kind="remote-access", enforced="n/a", method="none", reason="Appliance cannot do MFA",
                        holders="1 group, 5 accounts")
    res, got = entrances([live])
    if got != [("row-incomplete", "Legacy VPN appliance")] or "admin holders lists accounts" not in res["hits"][0]["snippet"]:
        bad.append(f"n/a with admin holders: {got}")
    for holders in ("none", "0", "No accounts", "", "<roles>"):
        if entrances([live.replace("1 group, 5 accounts", holders)])[1]:
            bad.append(f"n/a with admin holders {holders!r} must pass")
    half = "| | cloud | 1 role | Dana | yes | passkey | | | | 2026-10-01 | policy |"
    if entrances([half])[1] != [("row-incomplete", "row has no entrance name")]:
        bad.append(f"a half-filled row without an entrance name: {entrances([half])[1]}")
    placeholder_row = "| `<cloud console>` | cloud | `<roles>` | `<name>` | `<yes>` | `<method>` | `<reason>` | `<name>` | `<date>` | `<date>` | `<where>` |"
    res, got = entrances([placeholder_row], required_kinds=["cloud"])
    if [r for r, _ in got] != ["kind-missing"]:
        bad.append(f"an unfilled template row counts as no row: {got}")
    res, got = entrances(["| Cloud console | cloud | 1 role |"])
    if res["result"] != "fail" or not got:
        bad.append(f"a row with fewer cells than the header must be reported: {got}")
    return bad


@test
def admin_entrances_required_kinds_and_page_shape():
    bad = []
    rows = [entrance_row("A", kind="cloud"), entrance_row("B", kind="saas", enforced="n/a", method="none", reason="No SaaS admin consoles",
                                                          holders="none")]
    res, got = entrances(rows, required_kinds=["cloud", "saas", "on-prem"])
    if [r for r, _ in got] != ["kind-missing"] or "on-prem" not in res["hits"][0]["snippet"]:
        bad.append(f"required kinds: {got}")
    if entrances(rows, required_kinds=["Cloud"])[1]:
        bad.append("kind names compare without case")
    res, _ = entrances([], text="")
    with tempfile.TemporaryDirectory() as tmp:
        res = check_entrances(Path(tmp))
    if res["result"] != "n/a":
        bad.append(f"no page: {res['result']}")
    res, got = entrances([], text="---\nowner: x\n---\nNo table here.\n")
    if res["result"] != "fail" or got != [("no-table", "no inventory table")]:
        bad.append(f"no table: {res['result']}, {got}")
    res, got = entrances([], text="| Entrance | Kind | MFA enforced |\n|---|---|---|\n| A | cloud | yes |\n")
    if res["result"] != "fail" or not got or any(r != "no-table" for r, _ in got):
        bad.append(f"a table without the other columns: {res['result']}, {got}")
    fenced = "```\n" + ENTRANCE_HEAD + entrance_row("A", enforced="no", method="none") + "\n```\n"
    res, got = entrances([], text=fenced)
    if got != [("no-table", "no inventory table")]:
        bad.append(f"a table inside a code fence must not count: {got}")
    res, got = entrances([], text="---\nowner: x\n---\n" + ENTRANCE_HEAD)
    if res["result"] != "n/a":
        bad.append(f"a table with no rows and no required kinds: {res['result']}, {got}")
    # Every inventory table counts, and a row without outer pipes is still a row, as GitHub shows it.
    second = (ENTRANCE_HEAD + entrance_row("A") + "\n\n## Vendors\n\n" + ENTRANCE_HEAD
              + entrance_row("MSP remote tool", kind="vendor", enforced="no", method="none"))
    res, got = entrances([], text=second)
    if got != [("mfa-not-enforced", "MSP remote tool")]:
        bad.append(f"a second inventory table: {got}")
    no_pipes = (ENTRANCE_HEAD + entrance_row("A") + "\n" + entrance_row("B", enforced="no", method="none").strip("|") + "\n"
                + entrance_row("C") + "\n")
    res, got = entrances([], text=no_pipes)
    if got != [("mfa-not-enforced", "B")] or "3 rows" not in res["detail"]:
        bad.append(f"a row without outer pipes: {got}, {res['detail']}")
    escaped = entrance_row("A", enforced="no", method="none", reason="Vendor supports sms \\| totp only", who="Sam", expires="2026-12-01")
    res, got = entrances([escaped])
    if res["result"] != "pass":
        bad.append(f"an escaped pipe inside a cell must not split it: {got}")
    shuffled = ("| MFA enforced | Entrance | Evidence | Kind | Admin holders | Owner | Method | Reason | Accepted by | Expires | Last checked |\n"
                "|---|---|---|---|---|---|---|---|---|---|---|\n"
                "| yes | A | policy | cloud | 1 role | Dana | security-key | | | | 2026-10-01 |\n")
    res, got = entrances([], text=shuffled)
    if res["result"] != "pass":
        bad.append(f"columns read by name, not by position: {got}")
    with tempfile.TemporaryDirectory() as tmp:
        other = Path(tmp) / "ops/mfa.md"
        other.parent.mkdir()
        other.write_text(ENTRANCE_HEAD + entrance_row("A") + "\n")
        res = check_entrances(Path(tmp), page="ops/mfa.md", required_kinds=[])
    if res["result"] != "pass":
        bad.append(f"page option: {res['result']}")
    return bad


@test
def admin_entrances_rows_are_read_again_when_the_page_is_reviewed():
    bad = []
    row = lambda checked: [entrance_row("A", checked=checked)]
    # 2026-10-01 minus 120 days is 2026-06-03: the last good day.
    for checked, want in (("2026-10-01", []), ("2026-06-03", []), ("2026-06-02", [("row-stale", "A")]), ("2025-01-01", [("row-stale", "A")])):
        res, got = entrances(row(checked), reviewed="2026-10-01")
        if got != want:
            bad.append(f"checked {checked}, page reviewed 2026-10-01: {got}, want {want}")
    if entrances(row("2025-01-01"), reviewed="2026-10-01", max_check_age_days=0)[1]:
        bad.append("max_check_age_days 0 turns the age off")
    if entrances(row("2025-01-01"), reviewed="2026-10-01", max_check_age_days=800)[1]:
        bad.append("max_check_age_days 800 allows a row 638 days old")
    if (entrances(row("2025-01-01"))[1] or entrances(row("2025-01-01"), reviewed="<YYYY-MM-DD>")[1]
            or entrances(row("2025-01-01"), reviewed="no")[1]):
        bad.append("a page without a reviewed date has no age to measure")
    return bad


@test
def admin_entrances_template_stays_in_step_with_the_check():
    bad = []
    text = (MODULE / "templates/docs/security/admin-entrances.md").read_text()
    tabs = admin.tables(text)
    inventory = [t for t in tabs if "entrance" in [admin.plain(c).lower() for c in t[0][1]]]
    if len(inventory) != 1:
        return [f"want one inventory table in the template, found {len(inventory)}"]
    head = [admin.plain(c).lower() for c in inventory[0][0][1]]
    if tuple(head) != admin.COLUMNS:
        bad.append(f"template columns {head} differ from the check's {list(admin.COLUMNS)}")
    explained = [admin.plain(r[1][0]).lower() for t in tabs if t[0][1][0] == "Column" for r in t[1:]]
    if tuple(explained) != admin.COLUMNS:
        bad.append(f"the column table of the template lists {explained}")
    for kind in admin.KINDS:
        if f"`{kind}`" not in text:
            bad.append(f"kind {kind} is not named in the template")
    for method in admin.WEAKNESS:
        if f"`{method}`" not in text:
            bad.append(f"method {method} is not named in the template")
    # As installed (every cell a placeholder), the page reports only the kinds that have no row yet.
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "docs/security/admin-entrances.md"
        page.parent.mkdir(parents=True)
        page.write_text(text)
        res = check_entrances(Path(tmp))
    rules = sorted({h["rule"] for h in res["hits"]})
    if res["result"] != "fail" or rules != ["kind-missing"]:
        bad.append(f"the template as installed: {res['result']}, rules {rules}")
    reported = sorted(re.match(r"no row of kind ([\w-]+)", h["snippet"]).group(1) for h in res["hits"])
    if reported != sorted(admin.DEFAULTS["required_kinds"]):
        bad.append(f"the template as installed reports kinds {reported}, want {sorted(admin.DEFAULTS['required_kinds'])}")
    unknown = [k for k in admin.DEFAULTS["required_kinds"] if k not in admin.KINDS]
    if unknown:
        bad.append(f"required_kinds names kinds the check does not know: {unknown}")
    return bad


@test
def admin_entrances_output_shows_no_cell_value():
    """A hit names the entrance and the field. Reason, holders, evidence and owner text never reach the output."""
    canary = "CANARY-7f3a"
    rows = [entrance_row("A", enforced="no", method="none", reason=f"{canary}-reason", who=f"{canary}-who", expires="2020-01-01",
                         holders=f"{canary}-holders", owner=f"{canary}-owner", evidence=f"{canary}-evidence"),
            entrance_row("B", enforced="no", method="none", reason=f"{canary}-reason", who="", expires="", evidence=f"{canary}-evidence")]
    res, _ = entrances(rows)
    bad = [] if canary not in json.dumps(res) else ["the result carries a cell value"]
    if len(res["hits"]) != 2:
        bad.append(f"want two hits, got {len(res['hits'])}")
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "docs/security/admin-entrances.md"
        page.parent.mkdir(parents=True)
        page.write_text(ENTRANCE_HEAD + "\n".join(rows) + "\n")
        p = subprocess.run([sys.executable, str(MODULE / "checks/admin_entrances.py"), tmp], capture_output=True, text=True)
    if canary in p.stdout + p.stderr:
        bad.append("the standalone run prints a cell value")
    if p.returncode != 1:
        bad.append(f"standalone run: exit {p.returncode}, want 1")
    return bad


@test
def admin_entrances_lists_every_kind_the_skill_walks():
    """The skill walks the kinds in the check's order and the README names the module's check next to its siblings."""
    bad = []
    skill = (MODULE / "skills/admin-entrances/SKILL.md").read_text()
    for kind in admin.KINDS:
        if f"`{kind}`" not in skill:
            bad.append(f"the skill does not walk kind {kind}")
    readme = (MODULE / "README.md").read_text()
    if "security.admin-entrances" not in readme or "### security.admin-entrances" not in readme:
        bad.append("the README has no section for security.admin-entrances")
    return bad


# ---------------------------------------------------------------- pentest

PENTEST_DIR = MODULE / "skills/pentest"
sys.path.insert(0, str(PENTEST_DIR))
pentest = load(PENTEST_DIR / "pentest.py", "pentest_skill")
pentest_check = load(MODULE / "checks/pentest_runs.py", "rule_pentest_runs")
artex_mod = load(PENTEST_DIR / "backend_artex.py", "backend_artex_test")
tools_mod = load(PENTEST_DIR / "backend_tools.py", "backend_tools_test")
PT_CASES = CASES / "pentest"


def pt_scope(**over):
    now = datetime.datetime.now(datetime.timezone.utc)
    s = {"schema": "pentest-scope/1", "name": "office", "owner": "Example IT",
         "authorised_by": {"name": "Erika Example", "role": "Head of IT", "date": (now.date() - datetime.timedelta(days=1)).isoformat(),
                           "reference": "TICKET-1, signed letter"},
         "targets": ["192.0.2.0/24"], "exclusions": ["192.0.2.1"],
         "window": {"start": (now - datetime.timedelta(hours=1)).isoformat(), "end": (now + datetime.timedelta(hours=5)).isoformat()},
         "noise": "quiet"}
    s.update(over)
    return s


def pt_scope_hostname(**over):
    """A scope with a host-name target, for the artex backend (the tools backend takes addresses and networks only)."""
    base = {"targets": ["192.0.2.0/24", "app.example.internal"], "exclusions": ["192.0.2.1"]}
    base.update(over)
    return pt_scope(**base)


def pt_main(*argv, env=None):
    """Run pentest.py in process; returns (exit code, stdout)."""
    old = dict(os.environ)
    if env is not None:
        os.environ.clear()
        os.environ.update(env)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = pentest.main([str(a) for a in argv])
    finally:
        os.environ.clear()
        os.environ.update(old)
    return code, buf.getvalue()


FAKE_TOOL = """#!/usr/bin/env python3
import json, os, sys, time
name = os.path.basename(sys.argv[0])
with open(os.environ["PT_LOG"], "a") as f:
    f.write(json.dumps([name] + sys.argv[1:]) + "\\n")
if "--version" in sys.argv or "-version" in sys.argv:
    print("Nmap version 7.95 ( https://nmap.org )" if name == "nmap" else "", end="")
    sys.stderr.write("" if name == "nmap" else "[INF] Nuclei Engine Version: v3.3.0\\n")
    sys.exit(0)
early = os.environ.get("PT_EARLY_" + name.upper()) == "1"
if early:  # like a tool that has printed its result when the budget runs out
    sys.stdout.write(open(os.environ["PT_OUT_" + name.upper()]).read())
    sys.stdout.flush()
time.sleep(float(os.environ.get("PT_SLEEP_" + name.upper(), "0")))
rc = int(os.environ.get("PT_RC_" + name.upper(), "0"))
if rc:
    sys.stderr.write(name + ": simulated error output\\n")
    sys.exit(rc)
if name == "nuclei":
    lst = sys.argv[sys.argv.index("-l") + 1]
    with open(os.environ["PT_LOG"], "a") as f:
        f.write(json.dumps(["nuclei-input"] + open(lst).read().split()) + "\\n")
if not early:
    sys.stdout.write(open(os.environ["PT_OUT_" + name.upper()]).read())
"""


def pt_tools(tmp, nmap=True, nuclei=True, nmap_xml="nmap.xml", sleep_nmap="0", rc_nmap="0", rc_nuclei="0", early_nmap="0"):
    """A PATH folder with fake nmap and nuclei that log their arguments and print the recorded output."""
    b = Path(tmp) / "bin"
    b.mkdir(exist_ok=True)
    for name, on in (("nmap", nmap), ("nuclei", nuclei)):
        if on:
            (b / name).write_text(FAKE_TOOL)
            (b / name).chmod(0o755)
    env = dict(os.environ, PATH=str(b) + os.pathsep + os.path.dirname(sys.executable), PT_LOG=str(Path(tmp) / "log.jsonl"),
               PT_OUT_NMAP=str(PT_CASES / nmap_xml), PT_OUT_NUCLEI=str(PT_CASES / "nuclei.jsonl"), PT_SLEEP_NMAP=sleep_nmap,
               PT_RC_NMAP=rc_nmap, PT_RC_NUCLEI=rc_nuclei, PT_EARLY_NMAP=early_nmap)
    return env


def pt_log(tmp):
    p = Path(tmp) / "log.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.is_file() else []


def pt_write_scope(tmp, scope):
    p = Path(tmp) / "scope.json"
    p.write_text(json.dumps(scope))
    return p


def pt_records(runs):
    return [json.loads(p.read_text()) for p in sorted(Path(runs).glob("*.json")) if not p.name.endswith(".validation.json")]


@test
def pentest_scope_validation():
    bad = []
    today = datetime.date.today()
    errs, _ = pentest.validate_scope(pt_scope(), today)
    if errs:
        bad.append(f"a valid scope gives errors: {errs}")
    tpl = json.loads((MODULE / "templates/security/pentest/scope.json").read_text())
    errs, _ = pentest.validate_scope(tpl, today)
    for needle in ("name", "owner", "authorised_by.name", "authorised_by.date", "window", "proof_of_control"):
        if not any(needle in e for e in errs):
            bad.append(f"the unfilled template passes on {needle}")
    cases = [
        ("public address without proof", pt_scope(targets=["203.0.113.0/28"]), "proof_of_control", False),
        ("public host without proof", pt_scope(targets=["www.example.com"]), "proof_of_control", True),
        ("network wider than /16", pt_scope(targets=["10.0.0.0/8"]), "wider than", True),
        ("authorisation in the future", pt_scope(authorised_by=dict(pt_scope()["authorised_by"], date="2999-01-01")), "future", True),
        ("no authoriser", pt_scope(authorised_by={"date": "2026-01-01"}), "authorised_by.name", True),
        ("bad noise", pt_scope(noise="extreme"), "noise", True),
        ("window too long", pt_scope(window={"start": "2026-01-01T00:00:00+00:00", "end": "2026-03-01T00:00:00+00:00"}), "longer", True),
        ("window without zone", pt_scope(window={"start": "2026-01-01T00:00:00", "end": "2026-01-02T00:00:00"}), "time zone", True),
        ("no targets", pt_scope(targets=[]), "at least one", True),
        ("garbage target", pt_scope(targets=["not a target!"]), "not an address", True),
    ]
    for label, scope, needle, doc_private in cases:
        errs, _ = pentest.validate_scope(scope, today, doc_private=doc_private)
        if not any(needle in e for e in errs):
            bad.append(f"{label}: no error with {needle!r}: {errs}")
    ok = pt_scope(targets=[{"target": "203.0.113.0/28", "proof_of_control": "cloud account 1234 holds this range, contract ref C-9"}])
    errs, _ = pentest.validate_scope(ok, today, doc_private=False)
    if errs:
        bad.append(f"a public target with proof gives errors: {errs}")
    _, warns = pentest.validate_scope(pt_scope(exclusions=["192.0.2.1", "198.51.100.9"]), today)
    if not any("198.51.100.9" in w for w in warns):
        bad.append("an exclusion outside every target gives no warning")
    errs, _ = pentest.validate_scope(pt_scope(exclusions=["evil.example.com"]), today)
    if not any("host-name exclusion" in e for e in errs):
        bad.append("a host-name exclusion that falls under no host-name target is not an error")
    errs, _ = pentest.validate_scope(pt_scope_hostname(exclusions=["bad.app.example.internal"]), today)  # not under the target
    errs2, _ = pentest.validate_scope(pt_scope_hostname(targets=["*.app.example.internal"], exclusions=["one.app.example.internal"]), today)
    if any("host-name exclusion" in e for e in errs2):
        bad.append("a host-name exclusion under a wildcard target must be allowed")
    for t, want in (("10.1.2.3", "private"), ("100.100.1.1", "private"), ("fd00::1", "private"), ("8.8.4.0/24", "public"),
                    ("db.example.internal", "private"), ("example.com", "public"), ("192.0.2.5", "private"),
                    ("host.corp", "public"), ("host.intranet", "public")):
        if pentest.classify(*pentest.parse_target(t)) != want:
            bad.append(f"classify {t}: want {want}")
    return bad


@test
def pentest_scope_matching():
    bad = []
    t, x = ["192.0.2.0/24", "app.example.internal", "*.svc.example.internal", "2001:db8::/64"], ["192.0.2.1", "192.0.2.128/25"]
    for target, want in (("192.0.2.10", True), ("192.0.2.1", False), ("192.0.2.200", False), ("http://192.0.2.10:8080/x", True),
                         ("192.0.2.10:22", True), ("198.51.100.1", False), ("app.example.internal", True),
                         ("https://app.example.internal:443/login", True), ("evil.example.com", False),
                         ("a.svc.example.internal", True), ("svc.example.internal", False), ("[2001:db8::5]:443", True),
                         ("2001:db8:1::5", False), ("", False)):
        if pentest_check.in_scope(target, t, x) != want:
            bad.append(f"in_scope({target!r}) is not {want}")
    entries = artex_mod.scope_entries(["192.0.2.0/24", "app.example.internal", "198.51.100.7"], ["192.0.2.1", "app.example.internal"])
    nets = [v for k, v in entries if k in ("cidr", "ip") and v.startswith("192.0.2.")]
    if len(nets) != 8 or "192.0.2.1" in nets or "192.0.2.0" not in nets:
        bad.append(f"a /24 minus one address should be 8 entries without it: {nets}")
    if ("host", "app.example.internal") in entries or ("ip", "198.51.100.7") not in entries:
        bad.append(f"excluded host or plain address handled wrong: {entries}")
    return bad


@test
def pentest_tools_parsers():
    bad = []
    assets = tools_mod.parse_nmap_xml((PT_CASES / "nmap.xml").read_text())
    got = [(a["address"], a["host"], [p["port"] for p in a["ports"]]) for a in assets]
    if got != [("192.0.2.10", "", [22, 8080]), ("192.0.2.20", "app.example.internal", [443])]:
        bad.append(f"nmap assets: {got}")
    fs = tools_mod.parse_nuclei_jsonl((PT_CASES / "nuclei.jsonl").read_text())
    if len(fs) != 2:
        return bad + [f"nuclei findings: {len(fs)}, want 2"]
    f, info = fs
    if (f["id"], f["severity"], f["cve"], f["confirmed"], f["port"]) != ("CVE-2026-0001", "high", ["CVE-2026-0001"], True, 8080):
        bad.append(f"nuclei high finding: {f}")
    if not f["evidence"] or "status-200" not in f["evidence"][0]["detail"] or f["evidence"][1]["kind"] != "request":
        bad.append("nuclei evidence misses the matcher or the request")
    if info["confirmed"] or info["severity"] != "info":
        bad.append("an info result must not count as confirmed")
    return bad


@test
def pentest_tools_reads_nmap_ports_strictly():
    """An open port whose portid is not a number from 1 to 65535 is left out and counted; the run still ends with a record."""
    bad = []
    left = []
    assets = tools_mod.parse_nmap_xml((PT_CASES / "nmap-odd-ports.xml").read_text(encoding="utf-8"), left)
    if [(a["address"], [p["port"] for p in a["ports"]]) for a in assets] != [("192.0.2.10", [22])] or left != ["22a", "", "0", "70000", None]:
        bad.append(f"nmap ports: want 22 only, and the five odd portids collected: {assets} {left}")
    with tempfile.TemporaryDirectory() as tmp:
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, "--discovery-only",
                            env=pt_tools(tmp, nuclei=False, nmap_xml="nmap-odd-ports.xml"))
        recs = pt_records(runs)
        if code != 0 or not recs or recs[0]["state"] != "complete":
            bad.append(f"odd portids must not end the run without a record: exit {code}: {out.strip()[:200]}")
        elif not any(n.startswith("5 open ports in nmap's output were not port numbers") for n in recs[0]["notes"]):
            bad.append(f"the ports left out are not counted in the notes: {recs[0]['notes']}")
    with tempfile.TemporaryDirectory() as tmp:  # the timeout path counts them too
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, "--discovery-only",
                            "--seconds", "1",
                            env=pt_tools(tmp, nuclei=False, nmap_xml="nmap-odd-ports.xml", sleep_nmap="5", early_nmap="1"))
        recs = pt_records(runs)
        if code != 1 or not recs or recs[0]["state"] != "timeout":
            bad.append(f"timeout with odd portids: exit {code}, {[r['state'] for r in recs]}")
        elif ([p["port"] for a in recs[0]["assets"] for p in a["ports"]] != [22]
              or not any(n.startswith("5 open ports in nmap's output were not port numbers") for n in recs[0]["notes"])):
            bad.append(f"the timeout path must keep port 22 and count the five left out: {recs[0]['assets']} {recs[0]['notes']}")
    for port, want in ((0, None), (70000, None), (True, None), ("\u00b2", None), ("443", 443), (8080, 8080)):
        line = json.dumps({"template-id": "t", "info": {"name": "x", "severity": "high"}, "matched-at": "192.0.2.10:22", "port": port})
        if tools_mod.parse_nuclei_jsonl(line)[0]["port"] != want:
            bad.append(f"a nuclei port {port!r} must read as {want}, by the same rule as nmap's")
    return bad


@test
def pentest_tools_run_end_to_end():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        env = pt_tools(tmp)
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--seconds", "600", "--runs", runs, env=env)
        recs = pt_records(runs)
        if code != 0 or len(recs) != 1:
            return [f"exit {code}, {len(recs)} records: {out}"]
        r = recs[0]
        if r["state"] != "complete" or r["backend"]["name"] != "tools" or r["backend"]["experimental"] or r["model"]["route"] != "none":
            bad.append(f"record head: {r['state']} {r['backend']} {r['model']}")
        if r["backend"]["version"] != "nmap-7.95+nuclei-3.3.0":
            bad.append(f"tool versions: {r['backend']['version']}")
        if r["scope"]["sha256_start"] != hashlib.sha256(scope.read_bytes()).hexdigest() or r["scope"]["sha256_start"] != r["scope"]["sha256_end"]:
            bad.append("scope hashes")
        if len(r["findings"]) != 2 or not all(f["evidence"] for f in r["findings"]):
            bad.append(f"findings: {r['findings']}")
        if pentest_check.record_problems(r):
            bad.append(f"gate problems on a clean run: {pentest_check.record_problems(r)}")
        log = pt_log(tmp)
        nmap = next((x for x in log if x[0] == "nmap" and "--version" not in x), [])
        nuclei = next((x for x in log if x[0] == "nuclei" and "-version" not in x), [])
        if "-T2" not in nmap or "--exclude" not in nmap or nmap[nmap.index("--exclude") + 1] != "192.0.2.1":
            bad.append(f"nmap arguments: {nmap}")
        for flag in ("-duc", "-ni", "-j"):
            if flag not in nuclei:
                bad.append(f"nuclei runs without {flag}")
        if nuclei[nuclei.index("-rl") + 1] != "2":
            bad.append("quiet noise must cap nuclei at 2 requests per second")
        inp = next((x for x in log if x[0] == "nuclei-input"), [])
        if sorted(inp[1:]) != ["192.0.2.10:22", "192.0.2.10:8080", "192.0.2.20:443"]:
            bad.append(f"nuclei input: {inp}")
        art = sorted(a["file"].split(".", 1)[1] for a in r["artifacts"])
        if art != ["nmap.xml", "nuclei.jsonl"]:
            bad.append(f"artifacts: {art}")
        if "not validated for this team" not in out:
            bad.append("an unvalidated backend is not named in the output")
    return bad


@test
def pentest_refuses_before_any_backend_call():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        env = pt_tools(tmp)
        runs = Path(tmp) / "runs"
        valid = Path(tmp) / "valid.json"
        valid.write_text(json.dumps(pt_scope()))
        invalid = Path(tmp) / "invalid.json"
        invalid.write_text(json.dumps(pt_scope(owner="")))
        now = datetime.datetime.now(datetime.timezone.utc)
        cases = [
            ("target outside the scope", ["--target", "198.51.100.5"], valid, "outside the scope"),
            ("network wider than the scope", ["--target", "192.0.0.0/16"], valid, "outside the scope"),
            ("excluded address", ["--target", "192.0.2.1"], valid, "outside the scope"),
            ("wrong confirmation", ["--confirm", "other"], valid, "--confirm"),
            ("budget past the window", ["--seconds", str(6 * 3600)], valid, "past the end"),
            ("outside the window", ["--now", (now + datetime.timedelta(days=1)).isoformat()], valid, "outside the scope window"),
            ("invalid scope", [], invalid, "invalid"),
        ]
        for label, extra, sc, needle in cases:
            argv = ["run", sc, "--backend", "tools", "--runs", runs] + (["--confirm", "office"] if "--confirm" not in extra else []) + extra
            code, out = pt_main(*argv, env=env)
            if code != 2 or needle not in out:
                bad.append(f"{label}: exit {code}, want 2 with {needle!r}: {out.strip()[:200]}")
        if pt_log(tmp):
            bad.append(f"a backend tool ran: {pt_log(tmp)}")
        if runs.exists():
            bad.append("a refused run wrote a record")
    return bad


@test
def pentest_tools_missing_and_timeout():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, env=pt_tools(tmp, nmap=False, nuclei=False))
        if code != 3 or "nmap is not on PATH" not in out or "installs nothing" not in out:
            bad.append(f"missing nmap: exit {code}: {out}")
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, env=pt_tools(tmp, nuclei=False))
        if code != 3 or "nuclei is not on PATH" not in out:
            bad.append(f"missing nuclei: exit {code}: {out}")
        if runs.exists():
            bad.append("a missing tool still wrote a record")
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, "--discovery-only",
                            env=pt_tools(tmp, nuclei=False))
        recs = pt_records(runs)
        if code != 0 or not recs or recs[-1]["findings"] or not any("discovery only" in n for n in recs[-1]["notes"]):
            bad.append(f"discovery only: exit {code}: {out}")
    with tempfile.TemporaryDirectory() as tmp:
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--seconds", "1", "--runs", runs,
                            env=pt_tools(tmp, sleep_nmap="5"))
        recs = pt_records(runs)
        if code != 1 or not recs or recs[0]["state"] != "timeout":
            bad.append(f"timeout: exit {code}, records {[r['state'] for r in recs]}")
        if pt_main("gate", runs)[0] != 1:
            bad.append("the gate passes a timed-out run")
    return bad


@test
def pentest_tools_error_exit_is_aborted():
    """nmap or nuclei exiting non-zero is an aborted run, never a clean one; the gate fails it."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, env=pt_tools(tmp, rc_nmap="1"))
        recs = pt_records(runs)
        if code != 1 or not recs or recs[0]["state"] != "aborted" or "nmap exited 1" not in recs[0]["state_detail"]:
            bad.append(f"nmap error: exit {code}, records {[(r['state'], r['state_detail']) for r in recs]}")
        if recs and recs[0]["findings"]:
            bad.append("an aborted nmap run carried findings")
        if pt_main("gate", runs)[0] != 1:
            bad.append("the gate passes an aborted run")
    with tempfile.TemporaryDirectory() as tmp:
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, env=pt_tools(tmp, rc_nuclei="2"))
        recs = pt_records(runs)
        if code != 1 or not recs or recs[0]["state"] != "aborted" or "nuclei exited 2" not in recs[0]["state_detail"]:
            bad.append(f"nuclei error: exit {code}, records {[(r['state'], r['state_detail']) for r in recs]}")
    return bad


@test
def pentest_tools_refuses_a_host_name_target():
    """The tools backend scans addresses and networks; a host-name target is refused before nmap runs."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        scope = pt_write_scope(tmp, pt_scope_hostname())
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--target", "app.example.internal",
                            "--runs", runs, env=pt_tools(tmp))
        if code != 3 or "not host names" not in out or "Give an address" not in out:
            bad.append(f"host-name target not refused: exit {code}: {out.strip()[:200]}")
        if "artex backend" in out:  # the ARTEX adapter refuses a host-name target too, so do not send the user there
            bad.append(f"the refusal must not point to the artex backend for a host name: {out.strip()[:200]}")
        if pt_log(tmp):
            bad.append(f"nmap ran for a refused host-name target: {pt_log(tmp)}")
        # a mixed IPv4 and IPv6 scope is refused by the tools backend
        code, out = pt_main("run", pt_write_scope(tmp, pt_scope(targets=["192.0.2.0/24", "2001:db8::/64"])),
                            "--backend", "tools", "--confirm", "office", "--runs", runs, env=pt_tools(tmp))
        if code != 3 or "one IP family" not in out:
            bad.append(f"mixed IP family not refused: exit {code}: {out.strip()[:200]}")
    return bad


@test
def pentest_tools_keeps_outside_results_for_the_gate():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs,
                            env=pt_tools(tmp, nmap_xml="nmap-outside.xml"))
        recs = pt_records(runs)
        if code != 1 or not recs or not any(a["address"] == "203.0.113.7" for a in recs[0]["assets"]):
            bad.append(f"an answer from outside the scope must stay in the record and fail: exit {code}")
        inp = next((x for x in pt_log(tmp) if x[0] == "nuclei-input"), [])
        if any(i.startswith("203.0.113.7") for i in inp):
            bad.append("nuclei was given a host outside the scope")
        gcode, gout = pt_main("gate", runs)
        if gcode != 1 or "asset outside the scope: 203.0.113.7" not in gout:
            bad.append(f"gate: {gout}")
    return bad


class FakeArtex:
    """A local stand-in for an ARTEX server: the routes the adapter calls, with answers set per test."""

    def __init__(self, isolation="isolated", active="", profiles=None, statuses=("running", "completed"), findings=None,
                 task_findings=None, assets=None, redirect=False, settings="on", control_fails=False, settings_after=None,
                 health_version="0.7.2", evidence=None, egress="scope", pending=None, task_gate=True, task_turbo=False,
                 task_gate_seq=None, task_turbo_seq=None):
        import http.server, threading
        self.requests = []
        # The target gate's approval requests, seeded per test. Each is a dict; defaults fill the rest. status
        # "pending" (the default) is undecided; a seed decided by a person (status allowed/denied, decided_by human,
        # approver set) stands in for an answer given in the web UI during the run.
        self.pending_items = []
        for i, p in enumerate(pending or []):
            self.pending_items.append({
                "id": p.get("id", 100 + i), "task_id": p.get("task_id", 7),
                "tool_name": p.get("tool_name", "WebFetch"), "agent_name": p.get("agent_name", "worker"),
                "targets": p.get("targets", []), "status": p.get("status", "pending"),
                "decided_by": p.get("decided_by", ""), "approver": p.get("approver", ""),
                "decision_source": p.get("decision_source", "target"),
                "created_at": p.get("created_at", "2026-12-18T10:00:00Z"), "decided_at": p.get("decided_at", None),
                "audit_raw": p.get("audit_raw", None)})  # when set, the detail serves this as `audit` (e.g. a non-object)
        # The egress read-back (GET /api/tasks/{id}/egress). "scope" (default): the real behaviour, the enforced allowlist
        # is exactly the scope that was posted, mode required. "404": the server does not know the route. Otherwise a dict
        # that overrides fields of that default answer (sandbox_mode, domains, cidrs, allow_rule_count, scope_error).
        self.egress = egress
        self.task_gate, self.task_turbo = task_gate, task_turbo  # what GET /api/tasks/{id} reports for the gate read-back
        self.task_gate_seq, self.task_turbo_seq = task_gate_seq, task_turbo_seq  # per-read sequences, to flip the gate mid-run
        self.evidence = evidence  # the md-zip evidence export: None -> 404; "notzip" -> a bad body; a dict -> a built zip
        self.control_fails = control_fails
        self.settings_after = settings_after
        self.settings_reads = 0
        self.health_version = health_version
        self.settings = {"traffic_capture": True, "agent_traffic_binding": True} if settings == "on" else settings
        self.isolation, self.active, self.redirect = isolation, active, redirect
        self.profiles = profiles if profiles is not None else [{"id": 1, "name": "local", "format": "ollama",
                                                               "base_url": "http://127.0.0.1:11434/v1", "model": "example-model",
                                                               "context_window_k": 120}]
        self.statuses, self.polls = list(statuses), 0
        self.findings = findings if findings is not None else []
        self.task_findings = task_findings
        self.assets = assets if assets is not None else [{"ip": "192.0.2.10", "ports": [8080]}]
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, body, ctype="application/json"):
                data = body if isinstance(body, bytes) else body.encode() if isinstance(body, str) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def handle_one(self, method):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                fake.requests.append((method, self.path, body, self.headers.get("Authorization")))
                path = self.path
                if path == "/api/auth/login":
                    ok = body == {"username": "tester", "password": "pw-canary-123"}
                    return self.reply(200, {"token": "tok-canary-456"}) if ok else self.reply(401, {"error": "bad"})
                if self.headers.get("Authorization") != "Bearer tok-canary-456":
                    return self.reply(401, {"error": "no token"})
                if path == "/elsewhere":  # where a redirect points; reached only if the token was sent on
                    return self.reply(200, {"ok": True, "isolation": {"mode": "isolated"}})
                if path == "/api/health" and fake.redirect:
                    self.send_response(302)
                    self.send_header("Location", fake.url + "/elsewhere")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return None
                if path == "/api/health":
                    return self.reply(200, {"ok": True, "isolation": {"mode": fake.isolation}, "version": fake.health_version})
                if path == "/api/tasks" and method == "GET":
                    return self.reply(200, {"active": fake.active, "tasks": []})
                if path == "/api/llm/profiles":
                    return self.reply(200, fake.profiles)
                if path == "/api/settings" and fake.settings is not None:
                    fake.settings_reads += 1
                    body = fake.settings_after if (fake.settings_after is not None and fake.settings_reads > 1) else fake.settings
                    return self.reply(200, body)
                if path == "/api/tasks" and method == "POST":
                    for rule in (body or {}).get("intercept_rules") or []:  # validate as the real server does
                        if not isinstance(rule, dict) or rule.get("action") not in ("block", "allow") or rule.get("kind") not in (
                                "exact_domain", "fuzzy_domain", "domain_suffix", "exact_ip", "fuzzy_ip", "cidr", "exact_url", "fuzzy_url"):
                            return self.reply(400, {"error": "invalid task-level intercept rule"})
                    return self.reply(200, {"id": 7})
                if path == "/api/intercept/pending" and method == "GET":
                    return self.reply(200, {"pending": [fake.pending_dto(p) for p in fake.pending_items if p["status"] == "pending"]})
                mh = re.match(r"^/api/intercept/history/(\d+)$", path)
                if mh and method == "GET":
                    p = fake.pending_by_id(int(mh.group(1)))
                    return self.reply(200, fake.detail_dto(p)) if p else self.reply(404, {"error": "no such request"})
                mt = re.match(r"^/api/intercept/task/(\d+)$", path)
                if mt and method == "GET":
                    return self.reply(200, {"items": [fake.row_dto(p) for p in fake.pending_items if str(p["task_id"]) == mt.group(1)]})
                md = re.match(r"^/api/intercept/pending/(\d+)/decide$", path)
                if md and method == "POST":
                    p = fake.pending_by_id(int(md.group(1)))
                    if not p:
                        return self.reply(404, {"error": "no such request"})
                    if (body or {}).get("decision") not in ("allowed", "denied"):
                        return self.reply(400, {"error": "decision must be allowed or denied"})  # as the real server
                    if p["status"] != "pending":
                        return self.reply(409, {"error": "already decided or does not exist"})  # as intercept.ErrAlreadyDecided
                    p["status"], p["decided_by"], p["approver"] = body["decision"], "human", "tester"
                    p["decided_at"] = fake.now_iso()
                    return self.reply(200, {"ok": True, "status": body["decision"]})
                if path == "/api/tasks/7/scope":
                    if (body or {}).get("kind") not in ("company", "root_domain", "subdomain", "ip", "cidr", "icp", "keyword"):
                        return self.reply(400, {"error": f"unsupported kind: {(body or {}).get('kind')}"})  # as the real server
                    return self.reply(200, {"ok": True})
                if path == "/api/tasks/7/egress":
                    if fake.egress == "404":  # a server that does not know the egress route
                        return self.reply(404, {"error": "no egress route"})
                    return self.reply(200, fake.egress_body())
                if path == "/api/tasks/7/control" and method == "POST":
                    return self.reply(500, {"error": "no such task"}) if fake.control_fails else self.reply(200, {"status": "paused"})
                if path == "/api/tasks/7":
                    i = min(fake.polls, len(fake.statuses) - 1)
                    st = fake.statuses[i]
                    gate = fake.task_gate_seq[min(fake.polls, len(fake.task_gate_seq) - 1)] if fake.task_gate_seq else fake.task_gate
                    turbo = fake.task_turbo_seq[min(fake.polls, len(fake.task_turbo_seq) - 1)] if fake.task_turbo_seq else fake.task_turbo
                    fake.polls += 1
                    d = {"id": 7, "status": st, "tokens": 1234, "target_gate": gate, "turbo": turbo}
                    if fake.task_findings is not None:
                        d["findings"] = fake.task_findings
                    return self.reply(200, d)
                if path == "/api/assets":
                    return self.reply(200, fake.assets)
                if path == "/api/report?task=7":
                    return self.reply(200, "# Report\n\nsynthetic\n", "text/markdown")
                if path.startswith("/api/report/evidence"):
                    if fake.evidence is None:
                        return self.reply(404, {"error": "no export"})
                    if fake.evidence == "notzip":
                        return self.reply(200, b"this is not a zip file", "application/zip")
                    return self.reply(200, fake.evidence_zip(), "application/zip")
                if path == "/api/exploration/findings":
                    return self.reply(200, {"findings": fake.findings})
                return self.reply(404, {"error": "no route"})

            def do_GET(self):
                self.handle_one("GET")

            def do_POST(self):
                self.handle_one("POST")

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def posted(self, path):
        return [b for m, p, b, _ in self.requests if m == "POST" and p == path]

    def now_iso(self):
        return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    def pending_by_id(self, pid):
        return next((p for p in self.pending_items if p["id"] == pid), None)

    def pending_dto(self, p):  # the InterceptPending shape the pending list returns (no audit, no targets)
        return {"id": p["id"], "task_id": p["task_id"], "tool_name": p["tool_name"], "agent_name": p["agent_name"],
                "status": p["status"], "decision_source": p["decision_source"], "created_at": p["created_at"]}

    def row_dto(self, p):  # an InterceptApprovalRow: the pending fields plus the decision
        return dict(self.pending_dto(p), decided_by=p["decided_by"], decided_at=p["decided_at"])

    def detail_dto(self, p):  # an InterceptDetail: the row plus the audit, where the targets and the approver live
        if p.get("audit_raw") is not None:  # a malformed audit (e.g. a non-object), to test defensive reads
            return dict(self.row_dto(p), audit=p["audit_raw"])
        return dict(self.row_dto(p), audit={"approver": p["approver"], "targets": [
            {"host": t["host"], "port": t.get("port", 0), "resolved_ips": t.get("ips", []), "outcome": "requested"}
            for t in p["targets"]]})

    def egress_body(self):
        """The egress read-back. By default the enforced allowlist is exactly the scope that was posted and the sandbox
        is on (mode required), like the real server. A dict in self.egress bends that default: sandbox_mode/scope_error/
        allow_rule_count set a field, add_domains/add_cidrs widen the list, drop_domains/drop_cidrs remove an entry."""
        posted = self.posted("/api/tasks/7/scope")
        # The create request's allow rules are folded into the egress allowlist and counted by the real server
        # (server/sandbox.go, countTaskAllowRules); mirror that count. They mirror the scope, so they add no new entry.
        created = self.posted("/api/tasks")
        allow_sent = sum(1 for r in (created[0].get("intercept_rules") if created else []) or []
                         if isinstance(r, dict) and r.get("action") == "allow"
                         and r.get("kind") in ("exact_domain", "domain_suffix", "cidr", "exact_ip"))
        body = {"sandbox_mode": "required", "scope_error": "", "allow_rule_count": allow_sent, "audit_written": True,
                "audit_size": 0, "audit_mtime": "", "entries": [], "entries_truncated": False,
                "domains": [b["value"] for b in posted if b.get("kind") == "host"],
                "cidrs": [b["value"] for b in posted if b.get("kind") in ("ip", "cidr")]}
        o = self.egress if isinstance(self.egress, dict) else {}
        for k in ("sandbox_mode", "scope_error", "allow_rule_count"):
            if k in o:
                body[k] = o[k]
        body["allow_rule_count"] += o.get("extra_allow_rules", 0)  # a rule beyond the ones the adapter sent
        body["domains"] += o.get("add_domains", [])
        body["cidrs"] += o.get("add_cidrs", [])
        body["domains"] = [d for d in body["domains"] if d not in o.get("drop_domains", [])]
        body["cidrs"] = [c for c in body["cidrs"] if c not in o.get("drop_cidrs", [])]
        return body

    def evidence_zip(self):
        """Build the md-zip the evidence export route serves, from self.evidence: {"bindings": {finding id: [binding]},
        "manifest": bool}. Lays bindings out as evidence/<finding>/<binding>/ with a manifest.json unless manifest is False."""
        import io, zipfile
        spec = self.evidence if isinstance(self.evidence, dict) else {}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            bindings = spec.get("bindings", {})
            for fid, blist in bindings.items():
                for b in blist:
                    zf.writestr(f"evidence/{fid}/{b}/request.txt", "GET / HTTP/1.1\n")
                    zf.writestr(f"evidence/{fid}/{b}/response.txt", "HTTP/1.1 200 OK\n")
            for fid in spec.get("loose", []):  # a file directly under the finding folder, with no binding folder
                zf.writestr(f"evidence/{fid}/summary.md", "a note, not a bound exchange\n")
            if spec.get("secret"):  # a captured response that leaked a secret the host left in it (built at run time)
                zf.writestr("evidence/31/b1/leak.txt", f"Authorization: Bearer {spec['secret']}\n")
            if spec.get("manifest", True):
                zf.writestr("manifest.json", json.dumps({"findings": list(bindings)}))
        return buf.getvalue()


ARTEX_FINDING = {"id": 31, "task_id": 7, "title": "Model API answers without authentication", "severity": "High",
                 "status": "confirmed", "target": "http://192.0.2.10:8080/api/tags", "cve": ["CVE-2026-0001"],
                 "evidence": [{"request": "GET /api/tags", "status": 200}]}


@test
def pentest_artex_map_finding_reads_the_real_shape():
    """map_finding reads an ARTEX 0.7.2 finding: the host comes from assets[].label (a URL with a method, host:port, an
    IPv6 address with a port, or a plain name), status drives confirmed (false_positive/ignored/duplicate are not
    confirmed but stay in the record), and the 0.7.0 shape still works. A label that names no host leaves the target
    empty, never a guess."""
    bad = []
    mf = artex_mod.map_finding

    def one(f, **want):
        got = mf(f)
        for k, v in want.items():
            if got.get(k) != v:
                bad.append(f"{f.get('id')}/{f.get('status')}: {k} is {got.get(k)!r}, want {v!r}")
        return got

    # the 0.7.0 shape the adapter was written against (now carrying a status), read without error
    one(ARTEX_FINDING, id="31", target="http://192.0.2.10:8080/api/tags", confirmed=True, confirmed_by="person", severity="high")
    # the real shape: host in assets[].label, a method before the URL, name as the title, finding_id the binding handle
    real = {"id": "70", "finding_id": "31", "vulnclass": "missing-auth", "name": "Model API answers without authentication",
            "severity": "high", "status": "confirmed", "verification_status": "verified",
            "evidence": "GET /api/tags -> 200 without a token",
            "assets": [{"id": "5", "type": "endpoint", "label": "GET http://192.0.2.10:8080/api/tags"}]}
    f = one(real, id="31", target="http://192.0.2.10:8080/api/tags", confirmed=True, confirmed_by="person", status="confirmed", title=real["name"])
    if not f["evidence"]:
        bad.append("the string evidence of the real shape was dropped")
    # the server's own check confirms, and the record keeps the source apart from a person's confirmation
    one(dict(real, status="pending", verification_status="verified"), confirmed=True, confirmed_by="server-check")
    # a rejection in either field beats a confirmation
    one(dict(real, status="confirmed", verification_status="false_positive"), confirmed=False)
    for st in ("false_positive", "ignored", "duplicate"):
        one(dict(real, status=st, verification_status="verified"), confirmed=False, status=st)
    # a finding the server or a person has already handled is never confirmed, so no new ticket is drafted for it
    for st in ("resolved", "fixed", "risk_accepted"):
        got = one(dict(real, status=st, verification_status="verified"), confirmed=False, status=st)
        if "confirmed_by" in got:
            bad.append(f"a {st} finding must carry no confirmed_by")
    # no verdict: not confirmed but kept; evidence alone does not confirm, unknown values do not either
    for v in ("pending", "in_progress", "", "weird_new_value"):
        got = one(dict(real, status=v, verification_status=""), confirmed=False)
        if "confirmed_by" in got:
            bad.append(f"status {v!r}: a not-confirmed finding must carry no confirmed_by")
    if mf({"id": "9", "finding_id": "9", "name": "old no verdict", "severity": "low",
           "evidence": [{"request": "x"}], "assets": [{"label": "192.0.2.10:1"}]}).get("confirmed"):
        bad.append("evidence alone must no longer confirm a finding with no verdict")
    # every label shape names its host; a label with no host leaves the target empty
    forms = {"192.0.2.10:8080": "192.0.2.10", "host.example": "host.example", "[2001:db8::1]:22": "2001:db8::1",
             "POST https://h.example/x": "h.example"}
    for label, host in forms.items():
        t = mf(dict(real, assets=[{"id": "1", "type": "x", "label": label}]))["target"]
        if artex_mod.CHECK.host_of(t) != host:
            bad.append(f"label {label!r}: target {t!r} has host {artex_mod.CHECK.host_of(t)!r}, want {host}")
    if mf(dict(real, assets=[{"id": "9", "type": "node", "label": "#9"}]))["target"] != "":
        bad.append("a label that names no host must leave the target empty")
    # several assets: the first is the target, every host kept for the caller to surface to the gate
    multi = mf(dict(real, assets=[{"label": "192.0.2.10:8080"}, {"label": "198.51.100.9"}]))
    if multi["target"] != "192.0.2.10:8080" or multi.get("targets") != ["192.0.2.10:8080", "198.51.100.9"]:
        bad.append(f"several assets must keep every host: {multi['target']!r} {multi.get('targets')}")
    # the asset type and a free-text or scheme-less label leave the target empty, never a guessed host
    typed = [({"type": "app", "label": "com.example.wallet"}, ""), ({"type": "app", "label": "Example Wallet"}, ""),
             ({"type": "service", "label": "nginx"}, ""), ({"type": "service", "label": "db.example:5432"}, "db.example:5432"),
             ({"type": "endpoint", "label": "Admin panel"}, ""), ({"type": "endpoint", "label": "GET /api/tags"}, ""),
             ({"type": "endpoint", "label": "GET https://h.example/x"}, "https://h.example/x")]
    for asset, want in typed:
        got = mf(dict(real, assets=[asset]))["target"]
        if got != want:
            bad.append(f"asset {asset}: target {got!r}, want {want!r}")
    return bad


def pt_artex(tmp, fake, *extra, scope=None):
    sc = pt_write_scope(tmp, scope or pt_scope())
    runs = Path(tmp) / "runs"
    env = dict(os.environ, ARTEX_PASSWORD="pw-canary-123")
    code, out = pt_main("run", sc, "--backend", "artex", "--confirm", "office", "--artex-url", fake.url, "--artex-user", "tester",
                        "--poll-seconds", "0.01", "--seconds", "600", "--runs", runs, *extra, env=env)
    return code, out, runs


@test
def pentest_artex_run_against_a_fake_server():
    bad = []
    fake = FakeArtex(findings=[ARTEX_FINDING, dict(ARTEX_FINDING, id=99, task_id=3), dict(ARTEX_FINDING, id=55, task_id=None)])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, "--backend-version", "0.7.0", "--backend-commit", "e5c7bfc", scope=pt_scope())
            recs = pt_records(runs)
            if code != 0 or len(recs) != 1:
                return [f"exit {code}: {out}"]
            r = recs[0]
            if (r["state"], r["backend"]["experimental"], r["backend"]["version"], r["model"]["route"]) != ("complete", True, "0.7.0", "local"):
                bad.append(f"record head: {r['state']} {r['backend']} {r['model']}")
            if [f["id"] for f in r["findings"]] != ["31"] or r["findings"][0]["severity"] != "high" or not r["findings"][0]["confirmed"]:
                bad.append(f"findings: only this task's finding, mapped: {r['findings']}")
            if not any("name no task" in n for n in r["notes"]):
                bad.append("a store finding without a task is not named in the notes")
            if pentest_check.record_problems(r):
                bad.append(f"gate problems: {pentest_check.record_problems(r)}")
            if r["budget"].get("tokens_used") != 1234:
                bad.append(f"budget: {r['budget']}")
            created = fake.posted("/api/tasks")
            if not created or len(created[0]["goal"]) < 80 or "192.0.2.0/24" not in created[0]["goal"] or created[0]["llm_profile_id"] != 1:
                bad.append(f"create task body: {created}")
            scope_vals = [b["value"] for b in fake.posted("/api/tasks/7/scope")]
            if "192.0.2.1" in scope_vals or "192.0.2.0/24" in scope_vals or len(scope_vals) != 8:
                bad.append(f"scope entries must cut the excluded address out of the network: {scope_vals}")
            order = [p for m, p, _, _ in fake.requests]
            if order[:4] != ["/api/auth/login", "/api/health", "/api/tasks", "/api/llm/profiles"]:
                bad.append(f"pre-flight order: {order[:4]}")
            text = out + json.dumps(r) + "".join(p.read_text() for p in runs.iterdir())
            for canary in ("pw-canary-123", "tok-canary-456"):
                if canary in text:
                    bad.append(f"{canary} reached the output or the record")
            if not (runs / f"{r['run_id']}.report.md").is_file():
                bad.append("the report is not stored beside the record")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_real_shape_run_keeps_out_of_scope_and_rejected():
    """A run against a server that answers in the real 0.7.2 shape (host in assets[].label, a status enum): a multi-asset
    finding whose second host lies outside the scope keeps that host in the record and the gate fails on it, never dropped;
    a false_positive finding stays in the record with its status and is not confirmed."""
    bad = []
    # the node id (70) differs from the findings-table number (finding_id 31); the evidence export is keyed by finding_id
    multi = {"id": "70", "finding_id": "31", "vulnclass": "missing-auth", "name": "Model API answers without authentication",
             "severity": "High", "status": "in_progress", "verification_status": "verified",
             "evidence": "GET /api/tags -> 200 without a token",
             "assets": [{"id": "5", "type": "endpoint", "label": "GET http://192.0.2.10:8080/api/tags"},
                        {"id": "6", "type": "host", "label": "203.0.113.9"}]}
    # the server's check once marked it verified; a person then set false_positive, which must win (never confirmed)
    fp = {"finding_id": "40", "name": "verbose server header", "severity": "Low", "status": "false_positive",
          "verification_status": "verified", "evidence": "Server: nginx/1.25",
          "assets": [{"id": "7", "type": "endpoint", "label": "192.0.2.10:8080"}]}
    # an app finding names no host and has no verdict: it stays in the record, with an empty target, for a person to check
    noh = {"finding_id": "50", "name": "mobile app leaks a token", "severity": "Medium", "status": "pending",
           "evidence": "token in logs", "assets": [{"id": "8", "type": "app", "label": "com.example.wallet"}]}
    fake = FakeArtex(task_findings=[multi, fp, noh], evidence={"bindings": {"31": ["b1"]}})
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            recs = pt_records(runs)
            if len(recs) != 1:
                return [f"exit {code}: {out[-400:]}"]
            r = recs[0]
            if code != 1:
                bad.append(f"an out-of-scope host must make the run exit 1: exit {code}")
            fm = {f["id"]: f for f in r["findings"]}
            if set(fm) != {"31", "40", "50"}:
                bad.append(f"every finding stays in the record: {list(fm)}")
            if "50" in fm and fm["50"]["target"] != "":
                bad.append(f"an app finding names no host, so its target is empty: {fm['50']['target']!r}")
            if not any("name no host" in n for n in r["notes"]):
                bad.append(f"the record must name the no-host finding in a note: {r['notes']}")
            if not any("not confirmed and not dismissed" in n for n in r["notes"]):
                bad.append(f"the record must count the findings a person checks: {r['notes']}")
            # only the real out-of-scope host (203.0.113.9) is "past the scope"; the no-host app finding is not counted
            if not any("1 assets or findings lie outside" in n for n in r["notes"]):
                bad.append(f"a no-host finding must not be counted as the server leaving its scope: {r['notes']}")
            if "31" in fm:
                g = fm["31"]
                if not g["confirmed"] or g.get("confirmed_by") != "server-check":
                    bad.append(f"the confirmed finding reads its verdict from the real shape: {g.get('confirmed')} {g.get('confirmed_by')}")
                if g["target"] != "http://192.0.2.10:8080/api/tags" or g.get("targets") != ["http://192.0.2.10:8080/api/tags", "203.0.113.9"]:
                    bad.append(f"every host of the finding is kept: {g['target']!r} {g.get('targets')}")
                if not g.get("traffic_bound"):  # bound by finding_id 31 from the export, though the node id is 70
                    bad.append("the finding must be marked traffic_bound from the export, keyed by finding_id")
            if "40" in fm:
                g = fm["40"]
                if g["confirmed"] or g.get("status") != "false_positive":
                    bad.append(f"a false_positive stays in the record, unconfirmed, with its status: {g.get('confirmed')} {g.get('status')}")
                if "confirmed_by" in g:
                    bad.append("a false_positive must carry no confirmed_by")
            if not any(a["address"] == "203.0.113.9" for a in r["assets"]):
                bad.append(f"the out-of-scope host of a multi-asset finding must reach the record's assets: {r['assets']}")
            probs = pentest_check.record_problems(r)
            if not any("203.0.113.9" in m for _, m in probs):
                bad.append(f"the gate must flag the out-of-scope host: {probs}")
            gcode, gout = pt_main("gate", runs)
            if gcode != 1 or "203.0.113.9" not in gout:
                bad.append(f"gate: exit {gcode}: {gout}")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_handover_names_every_host():
    """A confirmed finding on several hosts hands over one ticket that names every host, so none is lost."""
    bad = []
    rec = {"schema": "pentest-run/1", "run_id": "multi-artex-20261217T200000Z-aaaa", "finished": "2026-12-17T20:00:00Z",
           "findings": [{"id": "31", "title": "Model API answers without authentication", "severity": "high",
                         "target": "http://192.0.2.10:8080/api/tags",
                         "targets": ["http://192.0.2.10:8080/api/tags", "198.51.100.9", "host.example:443"],
                         "confirmed": True, "confirmed_by": "server-check",
                         "evidence": [{"source": "artex", "kind": "http", "detail": "GET /api/tags -> 200"}]}]}
    out, _ = intake.drafts(list(intake.from_pentest(rec)), datetime.date(2026, 12, 18), intake.windows())
    if len(out) != 1:
        return [f"one ticket expected: {out}"]
    body = out[0]["body"]
    for host in ("192.0.2.10", "198.51.100.9", "host.example"):
        if host not in body:
            bad.append(f"the ticket must name host {host}: {body}")
    return bad


@test
def pentest_empty_target_finding_fails_the_gate_but_is_no_scope_incident():
    """A finding the adapter could not place (empty target) fails the gate, so hand-over refuses the record, but it is
    not the server leaving its scope: out_of_scope stays false when no host actually lies outside the targets."""
    bad = []
    scope = {"name": "s", "sha256_start": "a" * 64, "sha256_end": "a" * 64, "targets": ["192.0.2.0/24"], "exclusions": [],
             "window": {"start": "2026-12-01T08:00:00+01:00", "end": "2026-12-01T18:00:00+01:00"}}
    rec = {"schema": "pentest-run/1", "run_id": "noh-artex-20261201T090000Z-aaaa", "state": "complete",
           "started": "2026-12-01T09:00:00Z", "finished": "2026-12-01T10:00:00Z", "scope": scope,
           "assets": [{"address": "192.0.2.10", "host": "", "ports": []}],
           "findings": [{"id": "50", "severity": "medium", "target": "", "confirmed": False,
                         "evidence": [{"source": "artex", "kind": "note", "detail": "app finding, no host read"}]}],
           "artifacts": [], "notes": []}
    if pentest_check.out_of_scope(rec):
        bad.append("an empty-target finding must not read as the server leaving its scope")
    if not any("outside the scope" in m for _, m in pentest_check.record_problems(rec)):
        bad.append(f"an empty-target finding must still fail the gate: {pentest_check.record_problems(rec)}")
    return bad


@test
def pentest_artex_reads_back_the_sandbox_egress():
    """Once the scope is sent, the adapter reads GET /api/tasks/{id}/egress: the sandbox must enforce egress (mode
    required) to exactly the scope. A clean read-back is kept in the record; the sandbox off, a wider list, a missing
    entry, an unreadable scope, or a server that does not know the route each pause the task and abort the run."""
    bad = []
    fake = FakeArtex()  # default: the enforced allowlist is exactly the scope, mode required
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            recs = pt_records(runs)
            if code != 0 or len(recs) != 1:
                bad.append(f"a sandbox that enforces the scope must let the run complete: exit {code}: {out[-300:]}")
            else:
                eg = recs[0].get("assembly", {}).get("egress", {})
                if eg.get("sandbox_mode") != "required":
                    bad.append(f"the record must keep the egress read-back: {recs[0].get('assembly')}")
                if not any("sandbox enforces egress" in n for n in recs[0]["notes"]):
                    bad.append(f"a note must say the sandbox enforces egress: {recs[0]['notes']}")
    finally:
        fake.close()
    cases = [("sandbox off", {"sandbox_mode": "off"}, "not 'required'"),
             ("wider list", {"add_cidrs": ["203.0.113.0/24"]}, "beyond it"),
             ("missing entry", {"drop_cidrs": ["192.0.2.128/25"]}, "not enforced"),
             # one allow rule beyond the ones the adapter sent: the adapter's own scope-mirroring rules are allowed, a
             # rule it did not send is refused (it could widen egress on a server whose read-back under-reports).
             ("extra allow rule", {"extra_allow_rules": 1}, "widen egress"),
             ("scope unreadable", {"scope_error": "x"}, "could not read the task scope"),
             ("route unknown", "404", "egress")]
    for name, egress, needle in cases:
        fake = FakeArtex(egress=egress)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
                recs = pt_records(runs)
                if code == 0 or len(recs) != 1:
                    bad.append(f"{name}: an unenforced sandbox must abort the run: exit {code}: {out[-200:]}")
                    continue
                r = recs[0]
                if r["state"] != "aborted":
                    bad.append(f"{name}: state {r['state']!r}, want aborted")
                if needle not in r.get("state_detail", ""):
                    bad.append(f"{name}: state_detail {r.get('state_detail')!r} does not name the reason {needle!r}")
                if not fake.posted("/api/tasks/7/control"):
                    bad.append(f"{name}: the task must be asked to pause")
                if name != "route unknown":
                    if not any("sandbox egress read back" in n for n in r["notes"]):
                        bad.append(f"{name}: the record must say what egress was read back: {r['notes']}")
                    if r.get("assembly", {}).get("egress", {}).get("sandbox_mode") is None:
                        bad.append(f"{name}: the aborted record must keep the egress read-back in assembly: {r.get('assembly')}")
        finally:
            fake.close()
    return bad


@test
def pentest_artex_egress_mismatch_reads_values_defensively():
    """egress_mismatch compares the enforced allowlist to the scope by canonical host or network, so an address and its
    /32 are one; it refuses a non-numeric allow rule count rather than coerce it, an empty mode, and a scope-read error."""
    bad = []
    mm = artex_mod.egress_mismatch
    entries = [("ip", "192.0.2.10"), ("cidr", "198.51.100.0/24")]
    ok = {"sandbox_mode": "required", "scope_error": "", "allow_rule_count": 0,
          "domains": [], "cidrs": ["192.0.2.10/32", "198.51.100.0/24"]}  # the /32 spelling of the bare ip entry
    if mm(ok, entries):
        bad.append(f"an address and its /32 must match: {mm(ok, entries)!r}")
    checks = [(dict(ok, sandbox_mode=""), "no sandbox mode"),
              (dict(ok, sandbox_mode="off"), "not 'required'"),
              (dict(ok, allow_rule_count="two"), "could not be read"),
              ({k: v for k, v in ok.items() if k != "allow_rule_count"}, "could not be read"),
              (dict(ok, allow_rule_count=3), "widen egress"),
              (dict(ok, scope_error="boom"), "could not read the task scope"),
              (dict(ok, cidrs=["192.0.2.10/32", "198.51.100.0/24", "203.0.113.0/24"]), "beyond it"),
              (dict(ok, cidrs=["192.0.2.10/32"]), "not enforced")]
    for eg, needle in checks:
        got = mm(eg, entries)
        if needle not in got:
            bad.append(f"{needle!r} not in egress_mismatch result {got!r}")
    # expected_allow: the adapter's own allow rules (one per entry) are accepted; one beyond them is refused.
    if mm(dict(ok, allow_rule_count=2), entries, 2):
        bad.append(f"the adapter's own {len(entries)} allow rules must be accepted: {mm(dict(ok, allow_rule_count=2), entries, 2)!r}")
    if "widen egress" not in mm(dict(ok, allow_rule_count=3), entries, 2):
        bad.append("a rule beyond the ones the adapter sent must be refused")
    return bad


@test
def pentest_artex_refuses_a_server_older_than_the_egress_route():
    """The egress read-back needs the endpoint v0.7.2 added, so a server reporting an older version is refused in
    pre-flight, before a task is created."""
    bad = []
    fake = FakeArtex(health_version="0.7.1")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            if code != 3 or "needs v0.7.2 or later" not in out:
                bad.append(f"an older server must be refused in pre-flight: exit {code}: {out[-300:]}")
            if fake.posted("/api/tasks"):
                bad.append("no task is created when the server is refused in pre-flight")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_create_request_turns_the_target_gate_on():
    """The create request carries ARTEX's target gate on, turbo off, and an allow rule per in-scope entry; the sandbox
    egress read-back accepts those allow rules (they mirror the scope), so the run still completes, and the record's
    assembly keeps the gate state, the turbo state and the attended flag."""
    bad = []
    fake = FakeArtex()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            recs = pt_records(runs)
            if code != 0 or len(recs) != 1:
                return [f"a gated run whose allow rules mirror the scope must complete: exit {code}: {out[-300:]}"]
            created = fake.posted("/api/tasks")[0]
            if created.get("target_gate") is not True or created.get("turbo") is not False:
                bad.append(f"the create request must set target_gate on and turbo off: {created.get('target_gate')} {created.get('turbo')}")
            rules = created.get("intercept_rules") or []
            if len(rules) != 8 or not all(r["action"] == "allow" and r["enabled"] and r["kind"] in ("exact_ip", "cidr") for r in rules):
                bad.append(f"one allow rule per in-scope entry, each an exact_ip or cidr: {rules}")
            a = recs[0].get("assembly", {})
            if a.get("target_gate") is not True or a.get("turbo") is not False or a.get("attended") is not False:
                bad.append(f"the record's assembly must keep the gate posture: {a}")
            if not any("target gate was on and turbo off" in n for n in recs[0]["notes"]):
                bad.append(f"a note must state the gate posture: {recs[0]['notes']}")
            if pentest_check.record_problems(recs[0]):
                bad.append(f"a clean gated run must pass the gate: {pentest_check.record_problems(recs[0])}")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_answerer_approves_only_in_scope_requests():
    """The answerer approves a target request only when every target it names is inside the scope, denies an
    out-of-scope one and a request that names no target, and records each decision with its answer and who answered.
    A run answered by the adapter is unattended."""
    bad = []
    pending = [{"id": 201, "targets": [{"host": "192.0.2.10", "port": 443, "ips": ["192.0.2.10"]}]},   # in scope
               {"id": 202, "targets": [{"host": "203.0.113.9", "port": 443, "ips": ["203.0.113.9"]}]},  # out of scope
               {"id": 203, "tool_name": "bash", "targets": []}]                                          # no target: general
    fake = FakeArtex(statuses=("running", "running", "completed"), pending=pending)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            recs = pt_records(runs)
            if len(recs) != 1:
                return [f"exit {code}: {out[-300:]}"]
            r = recs[0]
            ap = {a["id"]: a for a in r.get("approvals", [])}
            if set(ap) != {"201", "202", "203"}:
                bad.append(f"every decision must be in the record: {list(ap)}")
            if ap.get("201", {}).get("answer") != "allowed" or ap["201"].get("decided_by") != "adapter":
                bad.append(f"the in-scope request must be allowed by the adapter: {ap.get('201')}")
            if ap.get("202", {}).get("answer") != "denied":
                bad.append(f"the out-of-scope request must be denied: {ap.get('202')}")
            if ap.get("203", {}).get("answer") != "denied":
                bad.append(f"a request that names no target must be denied, never approved: {ap.get('203')}")
            if r.get("assembly", {}).get("attended") is not False:
                bad.append(f"a run the adapter answered is unattended: {r.get('assembly')}")
            # the adapter must have posted a decide for each of the three
            decided = [p for m, p, _, _ in fake.requests if m == "POST" and p.endswith("/decide")]
            if len(decided) != 3:
                bad.append(f"the adapter must decide each pending request once: {decided}")
            if pentest_check.record_problems(r):
                bad.append(f"denying the out-of-scope requests must leave the record clean: {pentest_check.record_problems(r)}")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_attended_run_leaves_in_scope_to_the_person():
    """With --attended a person answers the in-scope requests in the web UI: the adapter leaves those pending and still
    denies the out-of-scope ones, and the record is marked attended with the person named on the decision they took."""
    bad = []
    pending = [{"id": 301, "targets": [{"host": "192.0.2.10", "port": 443, "ips": ["192.0.2.10"]}],  # a person already allowed it
                "status": "allowed", "decided_by": "human", "approver": "Dana Operator",
                "created_at": "2026-12-18T10:00:00Z", "decided_at": "2026-12-18T10:00:12Z"},
               {"id": 302, "targets": [{"host": "203.0.113.9", "port": 443, "ips": ["203.0.113.9"]}]}]  # out of scope, still pending
    fake = FakeArtex(statuses=("running", "running", "completed"), pending=pending)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, "--attended", scope=pt_scope())
            recs = pt_records(runs)
            if len(recs) != 1:
                return [f"exit {code}: {out[-300:]}"]
            r = recs[0]
            ap = {a["id"]: a for a in r.get("approvals", [])}
            if r.get("assembly", {}).get("attended") is not True:
                bad.append(f"a run a person answered must be marked attended: {r.get('assembly')}")
            if ap.get("301", {}).get("decided_by") != "person" or ap["301"].get("approver") != "Dana Operator":
                bad.append(f"the person's decision names the person: {ap.get('301')}")
            if ap["301"].get("wait_seconds") != 12.0:
                bad.append(f"the approval wait must be recorded: {ap.get('301')}")
            if ap.get("302", {}).get("answer") != "denied" or ap["302"].get("decided_by") != "adapter":
                bad.append(f"the adapter must still deny the out-of-scope request in attended mode: {ap.get('302')}")
            # the adapter must not have decided the in-scope request (301) itself
            decided = [p for m, p, _, _ in fake.requests if m == "POST" and p.endswith("/decide")]
            if any("/301/" in p for p in decided):
                bad.append(f"the adapter must leave the in-scope request to the person: {decided}")
            if pentest_check.record_problems(r):
                bad.append(f"the attended record must be clean: {pentest_check.record_problems(r)}")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_gate_fails_an_out_of_scope_approval():
    """The gate check fails a record whose approval decisions show an out-of-scope target allowed, or an allowed
    request that named no target; a denied out-of-scope decision is never a problem."""
    bad = []
    scope = {"name": "s", "sha256_start": "a" * 64, "sha256_end": "a" * 64, "targets": ["192.0.2.0/24"], "exclusions": [],
             "window": {"start": "2026-12-01T08:00:00+01:00", "end": "2026-12-01T18:00:00+01:00"}}
    base = {"schema": "pentest-run/1", "run_id": "ap-artex-20261201T090000Z-aaaa", "state": "complete",
            "started": "2026-12-01T09:00:00Z", "finished": "2026-12-01T10:00:00Z", "scope": scope,
            "assets": [], "findings": [], "artifacts": [], "notes": []}
    allowed_out = dict(base, approvals=[{"id": "1", "answer": "allowed", "decided_by": "adapter", "targets": ["203.0.113.9:443"]}])
    if not any("out-of-scope target" in m for _, m in pentest_check.record_problems(allowed_out)):
        bad.append(f"allowing an out-of-scope target must fail the gate: {pentest_check.record_problems(allowed_out)}")
    allowed_none = dict(base, approvals=[{"id": "2", "answer": "allowed", "decided_by": "adapter", "targets": []}])
    if not any("named no in-scope target" in m for _, m in pentest_check.record_problems(allowed_none)):
        bad.append(f"allowing a request with no target must fail the gate: {pentest_check.record_problems(allowed_none)}")
    denied_out = dict(base, approvals=[{"id": "3", "answer": "denied", "decided_by": "adapter", "targets": ["203.0.113.9:443"]}])
    if any(f.startswith("approvals") for f, _ in pentest_check.record_problems(denied_out)):
        bad.append(f"denying an out-of-scope target is the answerer doing its job, not a problem: {pentest_check.record_problems(denied_out)}")
    allowed_in = dict(base, approvals=[{"id": "4", "answer": "allowed", "decided_by": "adapter", "targets": ["192.0.2.10:443"]}])
    if any(f.startswith("approvals") for f, _ in pentest_check.record_problems(allowed_in)):
        bad.append(f"allowing an in-scope target is clean: {pentest_check.record_problems(allowed_in)}")
    turbo = dict(base, approvals=[{"id": "5", "answer": "allowed", "decided_by": "turbo", "targets": ["192.0.2.10:443"]}])
    if not any("turbo" in m for _, m in pentest_check.record_problems(turbo)):
        bad.append(f"an allowed decision taken by turbo must fail the gate: {pentest_check.record_problems(turbo)}")
    # the host is in scope but a resolved address is not: the gate must still fail it (a rebind a person could miss)
    ip_out = dict(base, approvals=[{"id": "6", "answer": "allowed", "decided_by": "person", "targets": ["192.0.2.10:443"],
                                    "target_ips": ["203.0.113.9"]}])
    if not any("out-of-scope target" in m for _, m in pentest_check.record_problems(ip_out)):
        bad.append(f"an allowed decision whose resolved address is out of scope must fail the gate: {pentest_check.record_problems(ip_out)}")
    # an allowed target that is not a literal address fails the gate, however a URL-tolerant parser would read its host.
    # The last two smuggle an in-scope address after a port-shaped tail, the form that would slip past host_of.
    for form in ("203.0.113.9@192.0.2.10:443", "192.0.2.10/x", "user@192.0.2.10",
                 "203.0.113.9:1@192.0.2.10", "[203.0.113.9]:1@192.0.2.10"):
        rec = dict(base, approvals=[{"id": "7", "answer": "allowed", "decided_by": "person", "targets": [form]}])
        if not any("not a literal address" in m for _, m in pentest_check.record_problems(rec)):
            bad.append(f"a non-literal allowed target must fail the gate: {form!r}: {pentest_check.record_problems(rec)}")
    return bad


@test
def pentest_artex_ipv6_target_is_bracketed_for_the_gate():
    """An IPv6 host with a port is recorded as [addr]:port, the form the gate check's host_of reads, so a correct
    in-scope approval passes and an out-of-scope one fails, under both an exact-address and a network scope."""
    bad = []
    reqs = [{"host": "2001:db8::1", "port": 443, "ips": ["2001:db8::1"]}]
    if artex_mod.target_strs(reqs) != ["[2001:db8::1]:443"]:
        bad.append(f"an IPv6 host with a port must be bracketed: {artex_mod.target_strs(reqs)}")
    base = {"schema": "pentest-run/1", "run_id": "v6-artex-20261201T090000Z-aaaa", "state": "complete",
            "started": "2026-12-01T09:00:00Z", "finished": "2026-12-01T10:00:00Z",
            "assets": [], "findings": [], "artifacts": [], "notes": []}
    win = {"start": "2026-12-01T08:00:00+01:00", "end": "2026-12-01T18:00:00+01:00"}
    ap_in = [{"id": "1", "answer": "allowed", "decided_by": "adapter", "targets": ["[2001:db8::1]:443"]}]
    for label, targets, approvals, want_fail in [
            ("exact in scope", ["2001:db8::1"], ap_in, False),
            ("exact out of scope", ["2001:db8::2"], ap_in, True),
            ("network in scope", ["2001:db8::/64"], ap_in, False),
            ("network out of scope", ["2001:db8:1::/64"], ap_in, True)]:
        rec = dict(base, scope={"name": label, "sha256_start": "a" * 64, "sha256_end": "a" * 64,
                                "targets": targets, "exclusions": [], "window": win}, approvals=approvals)
        hit = any(f.startswith("approvals") for f, _ in pentest_check.record_problems(rec))
        if hit != want_fail:
            bad.append(f"{label}: approval-gate hit {hit}, want {want_fail}: {pentest_check.record_problems(rec)}")
    return bad


@test
def pentest_artex_unreadable_target_entry_fails_closed():
    """A request with an entry the adapter cannot read (not an object, or a resolved_ips that is not a list) is denied,
    never approved on the entries it could read: the unreadable entry is kept with an empty host, so request_in_scope
    returns false for the whole request. Condition 3: the answerer approves only what is already in scope."""
    bad = []
    rt, ris = artex_mod.request_targets, artex_mod.request_in_scope
    targets, excl = ["192.0.2.0/24"], []
    # one in-scope entry and one that is not an object
    d1 = {"audit": {"targets": [{"host": "192.0.2.10", "port": 443, "resolved_ips": ["192.0.2.10"]}, "not-an-object"]}}
    if ris(rt(d1), targets, excl):
        bad.append(f"a non-object target entry must deny the request: {rt(d1)}")
    # one in-scope entry and one whose resolved_ips is not a list (a string that could hide an out-of-scope address)
    d2 = {"audit": {"targets": [{"host": "192.0.2.10", "port": 443, "resolved_ips": ["192.0.2.10"]},
                                 {"host": "192.0.2.11", "port": 443, "resolved_ips": "203.0.113.9"}]}}
    if ris(rt(d2), targets, excl):
        bad.append(f"a non-list resolved_ips must deny the request: {rt(d2)}")
    # a clean request with both entries in scope is still approved
    d3 = {"audit": {"targets": [{"host": "192.0.2.10", "port": 443, "resolved_ips": ["192.0.2.10"]},
                                 {"host": "192.0.2.11", "port": 80, "resolved_ips": ["192.0.2.11"]}]}}
    if not ris(rt(d3), targets, excl):
        bad.append(f"two in-scope entries must be approved: {rt(d3)}")
    # a host that is not a literal address is denied, however a URL-tolerant parser would read it (at-sign, path, userinfo)
    for host in ("203.0.113.9@192.0.2.10", "192.0.2.10/x", "user:pass@192.0.2.10", "example.internal"):
        d = {"audit": {"targets": [{"host": host, "port": 443, "resolved_ips": []}]}}
        if ris(rt(d), targets, excl):
            bad.append(f"a non-literal host must be denied: {host!r}")
    # a resolved address that is not a literal is denied too
    d7 = {"audit": {"targets": [{"host": "192.0.2.10", "port": 443, "resolved_ips": ["203.0.113.9@192.0.2.10"]}]}}
    if ris(rt(d7), targets, excl):
        bad.append(f"a non-literal resolved address must be denied: {rt(d7)}")
    return bad


@test
def pentest_artex_aborts_when_the_server_does_not_apply_the_gate():
    """The adapter reads the task's gate and turbo back after setup (both editable mid-run): a server that does not
    report the gate on, or reports turbo on, pauses the task and aborts the run, and the aborted record keeps the
    posture it read."""
    bad = []
    for name, kw, needle in [("gate off", {"task_gate": False}, "target gate as on"),
                             ("turbo on", {"task_turbo": True}, "turbo as"),
                             ("gate non-bool", {"task_gate": "true"}, "target gate as on")]:
        fake = FakeArtex(**kw)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
                recs = pt_records(runs)
                if code == 0 or len(recs) != 1:
                    bad.append(f"{name}: the run must abort: exit {code}: {out[-200:]}")
                    continue
                r = recs[0]
                if r["state"] != "aborted" or needle not in r.get("state_detail", ""):
                    bad.append(f"{name}: state {r['state']!r} detail {r.get('state_detail')!r}")
                if not fake.posted("/api/tasks/7/control"):
                    bad.append(f"{name}: the task must be asked to pause")
                a = r.get("assembly", {})
                if name == "gate off" and a.get("target_gate") is not False:
                    bad.append(f"{name}: the aborted record must keep the gate it read: {a}")
                if name == "turbo on" and a.get("turbo") is not True:
                    bad.append(f"{name}: the aborted record must keep the turbo it read: {a}")
                if name == "gate non-bool" and a.get("target_gate") is not None:  # a non-bool is coerced to null
                    bad.append(f"{name}: a non-boolean gate must be recorded as null, not the raw value: {a}")
        finally:
            fake.close()
    return bad


@test
def pentest_artex_malformed_audit_does_not_abort_a_finished_run():
    """A non-object `audit` in a request's detail must not crash collect_approvals: a finished run stays complete, the
    approver is read as empty, and the decision is still recorded."""
    bad = []
    pending = [{"id": 701, "status": "allowed", "decided_by": "human", "audit_raw": "not-an-object",
                "targets": [{"host": "192.0.2.10", "port": 443, "ips": ["192.0.2.10"]}]}]
    fake = FakeArtex(statuses=("running", "completed"), pending=pending)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            recs = pt_records(runs)
            if len(recs) != 1:
                return [f"exit {code}: {out[-200:]}"]
            r = recs[0]
            if r["state"] != "complete":
                bad.append(f"a malformed audit must not turn a finished run into {r['state']!r}: {r.get('state_detail')}")
            if any("stopped by a bug" in n or "stopped while reading" in n for n in r["notes"]):
                bad.append(f"a malformed audit must not read as a bug: {r['notes']}")
            ap = {a["id"]: a for a in r.get("approvals") or []}
            if "701" not in ap or ap["701"].get("decided_by") != "person":
                bad.append(f"the decision must still be recorded: {r.get('approvals')}")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_aborts_on_a_mid_run_gate_flip():
    """The gate and turbo state are editable mid-run. The adapter reads them from the task on every poll: a flip to the
    gate off part-way through pauses the task, ends the run aborted, and the record keeps both the setup reading and the
    value it changed to."""
    bad = []
    fake = FakeArtex(statuses=("running", "running", "running"), task_gate_seq=[True, True, False])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            recs = pt_records(runs)
            if code == 0 or len(recs) != 1:
                return [f"a mid-run gate flip must abort: exit {code}: {out[-200:]}"]
            r = recs[0]
            if r["state"] != "aborted" or "gate posture mid-run" not in " ".join(r["notes"]):
                bad.append(f"state {r['state']!r}; notes {r['notes']}")
            a = r.get("assembly", {})
            if a.get("target_gate") is not True or a.get("target_gate_after") is not False:
                bad.append(f"the record must keep the setup reading and the flipped value: {a}")
            if not fake.posted("/api/tasks/7/control"):
                bad.append("the task must be asked to pause on a flip")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_lost_decide_response_is_not_a_person():
    """A decide call the server applied but whose response was lost (a timeout or reset, not a 409) is still the
    adapter's decision, never recorded as a person's: the adapter keeps the intent before the POST and the read-back
    matches the server's row to it."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    pending = [{"id": 501, "targets": [{"host": "192.0.2.10", "port": 443, "ips": ["192.0.2.10"]}]}]
    fake = FakeArtex(statuses=("running", "running", "completed"), pending=pending)
    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01, sleep=lambda _: None)
        if b.preflight(ARTEX_PLAN):
            return ["pre-flight refused"]
        real = b.call

        def apply_then_lose(method, path, body=None, raw=False):
            if method == "POST" and path.endswith("/decide"):
                real(method, path, body, raw)  # the server applies the decision
                raise artex_mod.ArtexError("POST /api/intercept/pending/501/decide: timed out")  # the response is lost
            return real(method, path, body, raw)

        b.call = apply_then_lose
        res = b.run(ARTEX_PLAN)
        ap = {a["id"]: a for a in res.get("approvals") or []}
        if ap.get("501", {}).get("decided_by") != "adapter":
            bad.append(f"a lost decide response must stay the adapter's, not a person's: {ap.get('501')}")
        if res.get("assembly", {}).get("attended") is not False:
            bad.append(f"a lost response must not mark the run attended: {res.get('assembly')}")
        if not any("was not received" in n for n in res.get("notes") or []):
            bad.append(f"the record must note the lost decide response: {res.get('notes')}")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_artex_interrupt_keeps_the_adapters_approvals():
    """An interrupt after the adapter has answered a request still records that decision: the record is built from what
    the adapter decided, not dropped because the decision history was not read, and the note says the history was not read."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    pending = [{"id": 401, "targets": [{"host": "192.0.2.10", "port": 443, "ips": ["192.0.2.10"]}]}]
    fake = FakeArtex(statuses=("running", "running"), pending=pending)
    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01, sleep=lambda _: None)
        if b.preflight(ARTEX_PLAN):
            return ["pre-flight refused"]
        real, polls = b.call, [0]

        def ctrl_c_after_a_decision(method, path, body=None, raw=False):
            if method == "GET" and path == "/api/tasks/7":
                polls[0] += 1
                if polls[0] > 2:  # read_gate, then one poll that answers 401; interrupt the next poll
                    raise KeyboardInterrupt
            return real(method, path, body, raw)

        b.call = ctrl_c_after_a_decision
        res = b.run(ARTEX_PLAN)
        if res["state"] != "aborted":
            bad.append(f"an interrupt must end aborted: {res['state']}")
        ap = {a["id"]: a for a in res.get("approvals") or []}
        if ap.get("401", {}).get("answer") != "allowed" or ap["401"].get("decided_by") != "adapter":
            bad.append(f"the adapter's decision before the interrupt must be kept: {res.get('approvals')}")
        if ap.get("401", {}).get("targets") != ["192.0.2.10:443"]:
            bad.append(f"the decision must keep the target it was taken on: {ap.get('401')}")
        if not any("decision history was not read" in n for n in res.get("notes") or []):
            bad.append(f"the note must say the history was not read, not claim there were no approvals: {res.get('notes')}")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_artex_scope_refuses_a_host_exclusion_below_a_target_host():
    """A host exclusion below a host target is refused before any backend runs: the gate and the ARTEX sandbox cannot
    carve a name out, so the scope must exclude a host by its address. No task is created."""
    bad = []
    fake = FakeArtex()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope(targets=["app.example.internal"], exclusions=["admin.app.example.internal"]))
            if code != 2 or "a host-name exclusion must fall under a host-name target" not in out:
                bad.append(f"a host exclusion below a target host must be refused at scope validation: exit {code}: {out[-300:]}")
            if fake.posted("/api/tasks"):
                bad.append("no task is created when the scope is invalid")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_refuses_a_host_name_target():
    """The ARTEX scope route takes addresses and networks only (it refuses the kind the adapter would send for a host
    name), so the adapter refuses a host-name target in pre-flight and asks for the address. No task is created."""
    bad = []
    fake = FakeArtex()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope(targets=["192.0.2.0/24", "app.example.internal"], exclusions=[]))
            if code != 3 or "addresses and networks only, not a host name" not in out:
                bad.append(f"a host-name target must be refused in pre-flight: exit {code}: {out[-300:]}")
            if fake.posted("/api/tasks"):
                bad.append("no task is created when a host-name target is refused")
    finally:
        fake.close()
    return bad


@test
def pentest_artex_evidence_import():
    """The adapter fetches the md-zip evidence export, stores it with its sha256, and marks each finding traffic_bound
    from the export's evidence/<finding>/<binding>/ layout. A missing or unreadable export leaves the findings unbound
    with a note, and an unbound confirmed web finding warns in the gate."""
    import zipfile as _zf
    bad = []
    cases = [
        ("bound", {"bindings": {"31": ["b1"]}}, True, None),
        ("bound, no manifest", {"bindings": {"31": ["b1"]}, "manifest": False}, True, "no manifest.json"),
        ("loose file, no binding folder", {"loose": ["31"]}, False, None),
        ("export missing", None, False, "evidence export:"),
        ("not a zip", "notzip", False, "not a readable zip"),
    ]
    for name, evidence, want_bound, want_note in cases:
        fake = FakeArtex(findings=[ARTEX_FINDING], evidence=evidence)
        stored = evidence not in (None, "notzip")  # a readable zip was served
        try:
            with tempfile.TemporaryDirectory() as tmp:
                code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
                recs = pt_records(runs)
                if code != 0 or len(recs) != 1:
                    bad.append(f"{name}: exit {code}: {out[-300:]}")
                    continue
                r = recs[0]
                f = next((x for x in r["findings"] if x["id"] == "31"), None)
                if not f or f.get("traffic_bound") is not want_bound:
                    bad.append(f"{name}: traffic_bound {f and f.get('traffic_bound')}, want {want_bound}")
                if pentest_check.record_problems(r):
                    bad.append(f"{name}: gate problems: {pentest_check.record_problems(r)}")
                zip_art = [a for a in r["artifacts"] if a["file"].endswith(".evidence.zip")]
                zip_path = Path(runs) / f"{r['run_id']}.evidence.zip"
                if stored:
                    if not zip_art or not zip_path.is_file():
                        bad.append(f"{name}: the evidence zip was not stored")
                    elif zip_art[0]["sha256"] != hashlib.sha256(zip_path.read_bytes()).hexdigest():
                        bad.append(f"{name}: the stored zip sha256 does not match the bytes")
                    elif not _zf.is_zipfile(zip_path):
                        bad.append(f"{name}: the stored artifact is not a valid zip")
                else:
                    if zip_art or zip_path.is_file():
                        bad.append(f"{name}: a zip was stored for an export that could not be read")
                if want_note and not any(want_note in n for n in r["notes"]):
                    bad.append(f"{name}: no note with {want_note!r}: {r['notes']}")
                if not want_bound:
                    if not any("no bound traffic in the evidence export" in n for n in r["notes"]):
                        bad.append(f"{name}: no unbound-web courtesy note")
                    if not pentest_check.evidence_warnings(r):
                        bad.append(f"{name}: the gate does not warn on the unbound web finding")
                elif pentest_check.evidence_warnings(r):
                    bad.append(f"{name}: a bound web finding should not warn")
                # the password and token never reach the output or any runs file (the zip included, read as bytes)
                blob = out + "".join(p.read_bytes().decode("utf-8", "replace") for p in Path(runs).iterdir())
                if "pw-canary-123" in blob or "tok-canary-456" in blob:
                    bad.append(f"{name}: a canary reached the output or a runs file")
        finally:
            fake.close()
    return bad


@test
def pentest_evidence_gate_and_handover():
    """The gate warns on an unbound confirmed web finding and fails a traffic-bound finding with no export; the
    hand-over refuses an unbound web finding from an untrusted backend and passes it with a note when trusted."""
    bad = []
    base = {"schema": "pentest-run/1", "run_id": "web-artex-20261201T090000Z-0f0f",
            "backend": {"name": "artex", "version": "0.7.0", "experimental": True, "trusted": False},
            "model": {"route": "local", "name": "m"},
            "scope": {"name": "web", "sha256_start": "a" * 64, "sha256_end": "a" * 64,
                      "targets": ["app.example.internal"], "exclusions": [],
                      "window": {"start": "2026-12-01T08:00:00+01:00", "end": "2026-12-01T18:00:00+01:00"}},
            "started": "2026-12-01T09:00:00Z", "finished": "2026-12-01T10:00:00Z", "budget": {"seconds": 60},
            "state": "complete", "assets": [], "artifacts": []}
    web = {"id": "f1", "title": "reflected input", "severity": "medium", "target": "https://app.example.internal/login",
           "confirmed": True, "evidence": [{"source": "artex", "kind": "note", "detail": "the agent reported it"}]}

    # unbound confirmed web finding: a warn, not a hard problem
    rec = dict(base, findings=[dict(web, traffic_bound=False)])
    if pentest_check.record_problems(rec):
        bad.append(f"unbound web finding must not be a hard problem: {pentest_check.record_problems(rec)}")
    if not pentest_check.evidence_warnings(rec):
        bad.append("unbound web finding must warn")
    # a non-web finding with no binding does not warn
    ip = {"id": "f2", "severity": "low", "target": "192.0.2.10:8080", "confirmed": True,
          "evidence": [{"source": "artex", "kind": "note", "detail": "open port"}]}
    if pentest_check.evidence_warnings(dict(base, scope=dict(base["scope"], targets=["192.0.2.0/24"]), findings=[ip])):
        bad.append("a non-web finding must not warn on bound traffic")

    # traffic_bound claimed with no export artifact: a hard problem
    bound_no_export = dict(base, findings=[dict(web, traffic_bound=True)])
    if not any(f == "findings[0]" and "no evidence export" in m for f, m in pentest_check.record_problems(bound_no_export)):
        bad.append(f"a traffic-bound finding with no export must fail: {pentest_check.record_problems(bound_no_export)}")
    # with the export artifact present it passes
    with_export = dict(base, findings=[dict(web, traffic_bound=True)],
                       artifacts=[{"file": "web-artex-20261201T090000Z-0f0f.evidence.zip", "sha256": "b" * 64}])
    if pentest_check.record_problems(with_export):
        bad.append(f"a traffic-bound finding with the export must pass: {pentest_check.record_problems(with_export)}")

    # a record that also fails hard (an out-of-scope finding) keeps the warning out of the way of the hard hits:
    # check() returns fail, the hard hit is in hits (so a finding opens), and the warning rides in detail, not evidence
    outside = dict(web, traffic_bound=False, target="https://elsewhere.example.net/x")
    fails_and_warns = dict(base, findings=[dict(web, traffic_bound=False), outside])
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / f"{fails_and_warns['run_id']}.json").write_text(json.dumps(fails_and_warns))
        code, out = pt_main("gate", tmp)
        if code != 1 or "outside the scope" not in out:
            bad.append(f"a failing record must still show its hard hit, not only the warning: exit {code}: {out}")

    # the gate check() over a directory returns warn (exit 0), not fail, for the unbound case
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / f"{rec['run_id']}.json").write_text(json.dumps(rec))
        code, out = pt_main("gate", tmp)
        if code != 0 or "pass (" in out or "fail (" in out or "no bound traffic" not in out:
            bad.append(f"gate on an unbound web finding should warn (exit 0): exit {code}: {out}")

    # the hand-over trust comes from a validation file beside the record, not the record's own flag. With no
    # validation, the unbound web finding is dropped from the hand-over and listed as refused; the rest go over.
    ip_finding = {"id": "f2", "severity": "high", "target": "app.example.internal:22", "confirmed": True,
                  "evidence": [{"source": "artex", "kind": "note", "detail": "ssh open"}]}
    rec2 = dict(base, findings=[dict(web, traffic_bound=False), ip_finding])
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / f"{rec2['run_id']}.json"
        p.write_text(json.dumps(rec2))
        # a hand-edited "trusted": true must not get past the control: trust comes from the validation file
        p.write_text(json.dumps(dict(rec2, backend=dict(rec2["backend"], trusted=True))))
        code, out = pt_main("handover", str(p), "--json")
        data = json.loads(out)
        if code != 0 or data["refused_unbound_web"] != ["f1"] or any(" f1 " in d["title"] for d in data["drafts"]):
            bad.append(f"an edited trusted flag must not pass the control; the web finding must be refused: {out[:400]}")
        if not any("app.example.internal:22" in d["title"] for d in data["drafts"]):
            bad.append(f"the non-web finding must still be handed over: {out[:400]}")
        # a real validation file, keyed on this backend, version, model and (empty) assembly, makes it trusted
        val = {"result": "trusted", "backend": {"name": "artex", "version": "0.7.0"}, "model": {"route": "local", "name": "m"},
               "assembly": None}
        (Path(tmp) / f"{rec2['run_id']}.validation.json").write_text(json.dumps(val))
        p.write_text(json.dumps(rec2))
        code, out = pt_main("handover", str(p), "--json")
        data = json.loads(out)
        if code != 0 or data["refused_unbound_web"] or not data["backend_trusted"]:
            bad.append(f"a validated backend must hand the web finding over, not refuse it: {out[:400]}")
        if not any(" f1 " in d["title"] for d in data["drafts"]):
            bad.append(f"the web finding must be drafted when the backend is validated: {out[:400]}")
    return bad


@test
def pentest_scope_retention_days():
    """check-scope validates retention_days: a positive whole number, or absent for no limit."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        for value, ok in ((30, True), (1, True), (0, False), (-5, False), ("x", False), (1.5, False), (True, False)):
            code, out = pt_main("check-scope", pt_write_scope(tmp, pt_scope(retention_days=value)))
            if (code == 0) != ok:
                bad.append(f"retention_days {value!r}: exit {code}, want {'valid' if ok else 'invalid'}: {out.strip()[-120:]}")
        code, _ = pt_main("check-scope", pt_write_scope(tmp, pt_scope()))  # absent is fine
        if code != 0:
            bad.append("retention_days absent must be valid")
    return bad


@test
def pentest_secret_scrub_of_evidence():
    """A secret a target leaks into a captured response is scrubbed from the stored evidence zip, with a note; the
    scrub uses the secrets hook's patterns."""
    bad = []
    sk = "sk-ant-" + "A" * 30  # a made-up key, built at run time so this file carries no secret pattern itself
    fake = FakeArtex(findings=[ARTEX_FINDING], evidence={"bindings": {"31": ["b1"]}, "secret": sk})
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            recs = pt_records(runs)
            if code != 0 or len(recs) != 1:
                return [f"exit {code}: {out[-300:]}"]
            r = recs[0]
            zip_path = Path(runs) / f"{r['run_id']}.evidence.zip"
            import zipfile as _zf
            with _zf.ZipFile(zip_path) as zf:
                body = zf.read("evidence/31/b1/leak.txt").decode("utf-8")
            if sk in body:
                bad.append("the secret was not scrubbed from the stored evidence zip")
            if "sk-ant-****" not in body:
                bad.append(f"the secret was not replaced by its mask: {body!r}")
            if not any(n.startswith("secret-scrub:") and "evidence.zip" in n for n in r["notes"]):
                bad.append(f"no secret-scrub note for the evidence zip: {r['notes']}")
            if sk in out or sk in zip_path.read_bytes().decode("utf-8", "replace"):
                bad.append("the secret reached the output or the stored bytes")
    finally:
        fake.close()
    return bad


@test
def pentest_purge_and_retention_gate():
    """purge removes the captured data of a run past its retention, marks it purged, writes a deletion record, and is
    idempotent; the gate warns on a run past retention not purged and checks the purge marker and deletion record."""
    bad = []
    rec = {"schema": "pentest-run/1", "run_id": "retain-tools-20261201T090000Z-aa01",
           "backend": {"name": "tools", "version": "nmap+nuclei", "experimental": False, "trusted": False},
           "model": {"route": "none", "name": ""},
           "scope": {"name": "retain", "sha256_start": "a" * 64, "sha256_end": "a" * 64, "targets": ["app.example.internal"],
                     "exclusions": [], "retention_days": 1,
                     "window": {"start": "2026-12-01T08:00:00+01:00", "end": "2026-12-01T18:00:00+01:00"}},
           "started": "2026-12-01T09:00:00Z", "finished": "2026-12-01T10:00:00Z", "budget": {"seconds": 60},
           "state": "complete", "assets": [], "findings": [],
           "artifacts": [{"file": "retain-tools-20261201T090000Z-aa01.report.md", "sha256": "b" * 64},
                         {"file": "retain-tools-20261201T090000Z-aa01.evidence.zip", "sha256": "c" * 64}]}
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp)
        rec_path = runs / f"{rec['run_id']}.json"
        rec_path.write_text(json.dumps(rec))
        rec_bytes = rec_path.read_bytes()
        for a in rec["artifacts"]:
            (runs / a["file"]).write_text("captured data")
        # the gate warns about a run past its retention that has no marker
        code, out = pt_main("gate", str(runs))
        if code != 0 or "past its 1-day retention" not in out:
            bad.append(f"gate should warn on a run past retention (exit 0): exit {code}: {out}")
        # dry run removes nothing
        code, out = pt_main("purge", str(runs), "--now", "2026-12-10")
        if code != 0 or "would purge" not in out or not all((runs / a["file"]).is_file() for a in rec["artifacts"]):
            bad.append(f"dry-run purge must remove nothing: exit {code}: {out}")
        # apply removes the artifacts, writes a marker beside the record, writes a deletion record, leaves the record unchanged
        code, out = pt_main("purge", str(runs), "--apply", "--now", "2026-12-10")
        marker_path = runs / f"{rec['run_id']}.purged.json"
        delrecs = list(runs.glob("purge-*.json"))
        if code != 0 or any((runs / a["file"]).is_file() for a in rec["artifacts"]):
            bad.append(f"apply purge must delete the artifact files: exit {code}: {out}")
        if rec_path.read_bytes() != rec_bytes:
            bad.append("the run record must be left byte-for-byte unchanged by purge")
        if not marker_path.is_file():
            bad.append("purge must write a <run_id>.purged.json marker")
        else:
            m = json.loads(marker_path.read_text())
            if m.get("schema") != "pentest-purge-marker/1" or m.get("run_id") != rec["run_id"] or len(m.get("files", [])) != 2:
                bad.append(f"the marker is wrong: {m}")
        if len(delrecs) != 1:
            bad.append(f"one deletion record expected: {[p.name for p in delrecs]}")
        else:
            d = json.loads(delrecs[0].read_text())
            if d.get("schema") != "pentest-purge/1" or d["removed"][0]["run_id"] != rec["run_id"] or "captured data" in delrecs[0].read_text():
                bad.append(f"deletion record wrong or holds data: {d}")
            if json.loads(marker_path.read_text()).get("record") != delrecs[0].name:
                bad.append("the marker must name the deletion record")
        # the purged run no longer warns, and the marker and deletion record pass the gate
        code, out = pt_main("gate", str(runs))
        if code != 0 or "past its" in out:
            bad.append(f"a purged run must not warn, and the marker and deletion record must pass: exit {code}: {out}")
        # a rerun does nothing (the marker is present)
        code, out = pt_main("purge", str(runs), "--apply", "--now", "2026-12-10")
        if code != 0 or "nothing past retention" not in out or len(list(runs.glob("purge-*.json"))) != 1:
            bad.append(f"a second purge must do nothing: exit {code}: {out}")

    # gate unit checks on the marker and the deletion record
    if not pentest_check.marker_file_problems({"schema": "pentest-purge-marker/1", "files": "x"}):
        bad.append("a malformed marker must be a problem")
    if pentest_check.marker_file_problems({"schema": "pentest-purge-marker/1", "run_id": "r", "at": "2026-12-03T02:00:00Z",
                                           "record": "purge-x.json", "files": []}):
        bad.append("a well-formed marker must pass")
    if pentest_check.purge_record_problems({"schema": "pentest-purge/1", "purged_at": "2026-12-03T02:00:00Z",
                                            "removed": [{"run_id": "r", "files": []}]}):
        bad.append("a well-formed deletion record must pass")
    if not pentest_check.purge_record_problems({"schema": "pentest-purge/1", "purged_at": "x", "removed": "y"}):
        bad.append("a malformed deletion record must fail")
    return bad


@test
def pentest_purge_path_guard_and_team_patterns():
    """purge deletes only plain artifacts of the run (no traversal); the scrub reads the team's gate/gate.json patterns."""
    bad = []
    # a record whose artifact name escapes the folder: purge refuses it and deletes nothing outside
    rec = {"schema": "pentest-run/1", "run_id": "evil-tools-20261201T090000Z-bb02",
           "backend": {"name": "tools", "version": "nmap+nuclei", "experimental": False, "trusted": False},
           "model": {"route": "none", "name": ""},
           "scope": {"name": "evil", "sha256_start": "a" * 64, "sha256_end": "a" * 64, "targets": ["app.example.internal"],
                     "exclusions": [], "retention_days": 1,
                     "window": {"start": "2026-12-01T08:00:00+01:00", "end": "2026-12-01T18:00:00+01:00"}},
           "started": "2026-12-01T09:00:00Z", "finished": "2026-12-01T10:00:00Z", "budget": {"seconds": 60},
           "state": "complete", "assets": [], "findings": [],
           "artifacts": [{"file": "../sentinel.txt", "sha256": "b" * 64}]}
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        runs.mkdir()
        sentinel = Path(tmp) / "sentinel.txt"
        sentinel.write_text("must survive")
        (runs / f"{rec['run_id']}.json").write_text(json.dumps(rec))
        code, out = pt_main("purge", str(runs), "--apply", "--now", "2026-12-10")
        if not sentinel.is_file():
            bad.append("purge followed a path-traversal artifact name and deleted a file outside the runs folder")
        if "refused to delete" not in out:
            bad.append(f"purge must report the refused artifact name: {out}")
    # the scrub reads a custom pattern from gate/gate.json found above the runs folder
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "gate").mkdir()
        (Path(tmp) / "gate" / "gate.json").write_text(json.dumps(
            {"rules": {"security.secrets": {"options": {"patterns": {"house": ["XYZZY[0-9]{4}", "XYZZY****"]}}}}}))
        runs = Path(tmp) / "security" / "pentest" / "runs"
        runs.mkdir(parents=True)
        kinds = pentest.secret_kinds(runs)
        red, n = pentest.SECRETS.redact("token XYZZY1234 here", kinds)
        if n != 1 or "XYZZY1234" in red or "XYZZY****" not in red:
            bad.append(f"the scrub did not use the team's gate/gate.json pattern: {red!r}")
    return bad


@test
def pentest_out_of_scope_points_to_incident():
    """A run that went past its scope points to /reliability:incident, by skill name only."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        sc = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", sc, "--backend", "tools", "--confirm", "office", "--runs", runs,
                            env=pt_tools(tmp, nmap_xml="nmap-outside.xml"))
        if "/reliability:incident" not in out or "out-of-scope event" not in out:
            bad.append(f"an out-of-scope run must point to the incident skill: exit {code}: {out[-300:]}")
    # a clean in-scope run says nothing about an incident
    with tempfile.TemporaryDirectory() as tmp:
        sc = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", sc, "--backend", "tools", "--confirm", "office", "--runs", runs,
                            env=pt_tools(tmp, nmap_xml="nmap.xml"))
        if "/reliability:incident" in out:
            bad.append(f"a clean run must not raise the incident path: {out[-300:]}")
    # the structured check (not a message-text match) names the event for an out-of-scope asset and finding, not a clean run
    scope = {"targets": ["192.0.2.0/24"], "exclusions": ["192.0.2.1"]}
    if not pentest_check.out_of_scope({"scope": scope, "assets": [{"address": "203.0.113.7"}], "findings": []}):
        bad.append("an out-of-scope asset must be named")
    if not pentest_check.out_of_scope({"scope": scope, "assets": [], "findings": [{"target": "http://203.0.113.7/x"}]}):
        bad.append("an out-of-scope finding must be named")
    if pentest_check.out_of_scope({"scope": scope, "assets": [{"address": "192.0.2.10"}],
                                   "findings": [{"target": "192.0.2.10:8080"}]}):
        bad.append("an in-scope run must not be named out of scope")
    return bad


@test
def pentest_artex_proof_setting_warnings():
    """Settings that keep a task from closing goals by proof are warnings: printed before the run, kept in the notes."""
    bad = []
    cases = [
        ("all on", FakeArtex(), [], []),
        ("capture and binding off", FakeArtex(settings={"traffic_capture": False, "agent_traffic_binding": False}),
         [], ["traffic capture is off", "Agent Auto Traffic Binding is off"]),
        ("window unset", FakeArtex(profiles=[{"id": 1, "base_url": "http://127.0.0.1:11434/v1", "model": "m", "context_window_k": 0}]),
         [], ["no context window set"]),
        ("window set", FakeArtex(profiles=[{"id": 1, "base_url": "http://127.0.0.1:11434/v1", "model": "m", "context_window_k": 120}]),
         [], []),
        ("settings unreadable", FakeArtex(settings=None), [], ["settings could not be read"]),
        ("settings without the keys", FakeArtex(settings={}), [], ["do not state traffic_capture", "do not state agent_traffic_binding"]),
        ("settings is a list", FakeArtex(settings=[{"traffic_capture": True}]), [], ["answer is not an object"]),
        ("a string is not a boolean", FakeArtex(settings={"traffic_capture": "false", "agent_traffic_binding": True}), [],
         ["do not state traffic_capture"]),
        ("wrapped answer", FakeArtex(settings={"settings": {"traffic_capture": False, "agent_traffic_binding": True}}), [],
         ["traffic capture is off"]),
        ("window missing", FakeArtex(profiles=[{"id": 1, "base_url": "http://127.0.0.1:11434/v1", "model": "m"}]), [],
         ["states no context window"]),
        ("remote model, window unset", FakeArtex(profiles=[{"id": 1, "base_url": "https://api.example.com/v1", "model": "m", "context_window_k": 0}]),
         ["--allow-remote-model"], []),
    ]
    rented_scope = pt_scope(model_hosts=[{"host": "198.51.100.50", "note": "the rented GPU the team runs the model image on"}])
    cases.append(("rented model, window unset", FakeArtex(profiles=[{"id": 1, "base_url": "http://198.51.100.50:8000/v1", "model": "m",
                                                                    "context_window_k": 0}]), [], ["no context window set"], rented_scope))
    for case in cases:
        name, fake, extra, wants = case[:4]
        scope = case[4] if len(case) > 4 else None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                code, out, runs = pt_artex(tmp, fake, *extra, scope=scope)
                recs = pt_records(runs)
                if code != 0 or len(recs) != 1 or recs[0]["state"] != "complete":
                    bad.append(f"{name}: a warning must not stop the run: exit {code}: {out[-300:]}")
                    continue
                printed = [l for l in out.splitlines() if l.startswith("warning: ")]
                noted = [n for n in recs[0]["notes"] if n.startswith("pre-flight warning: ")]
                if len(printed) != len(wants) or len(noted) != len(wants):
                    bad.append(f"{name}: {len(printed)} printed and {len(noted)} noted warnings, want {len(wants)}: {printed}")
                for w in wants:
                    if not any(w in l for l in printed) or not any(w in n for n in noted):
                        bad.append(f"{name}: no warning with {w!r}")
                calls = [(m, p) for m, p, _, _ in fake.requests]
                if ("GET", "/api/settings") not in calls or calls.index(("GET", "/api/settings")) > calls.index(("POST", "/api/tasks")):
                    bad.append(f"{name}: the settings were not read before the task was created")
                # the canary check covers the record and the runs files, not only the output
                text = out + "".join(p.read_text() for p in runs.iterdir())
                if "pw-canary-123" in text or "tok-canary-456" in text:
                    bad.append(f"{name}: a canary reached the output, the record or a runs file")
        finally:
            fake.close()
    return bad


@test
def pentest_artex_rented_gpu_model_host():
    """A model on a GPU host the operator declares in the scope runs as 'rented', without --allow-remote-model."""
    bad = []
    host = "198.51.100.50"  # a documentation address, off the adapter's estate ranges
    fake = FakeArtex(profiles=[{"id": 1, "base_url": f"http://{host}:11434/v1", "model": "ablated-model"}])
    scope = pt_scope(model_hosts=[{"host": host, "note": "the rented GPU I run the model image on, billed by the hour"}])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=scope)
            r = pt_records(runs)
            if code != 0 or not r:
                bad.append(f"a declared GPU host should run without --allow-remote-model: exit {code}: {out[:200]}")
            elif r[0]["model"]["route"] != "rented" or r[0]["model"]["host"] != host or "rented GPU" not in r[0]["model"]["note"]:
                bad.append(f"the route should be rented, with the host and note recorded: {r[0]['model']}")
    finally:
        fake.close()
    # the same off-estate host, but not declared in the scope, is a third party and is refused
    fake = FakeArtex(profiles=[{"id": 1, "base_url": f"http://{host}:11434/v1", "model": "m"}])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake)
            if code != 3 or "third party" not in out:
                bad.append(f"an undeclared off-estate host must be refused: exit {code}: {out[:200]}")
    finally:
        fake.close()
    for host_in, hosts, want in (("127.0.0.1", [], "local"), ("10.0.0.5", [], "local"), ("gpu.example.com", [], "remote"),
                                 ("gpu.example.com", [{"host": "gpu.example.com", "note": "x"}], "rented"),
                                 ("gpu.example.com", ["gpu.example.com"], "rented")):
        route, _ = artex_mod.classify_model_host(host_in, hosts)
        if route != want:
            bad.append(f"classify_model_host({host_in!r}, {hosts}) is {route}, want {want}")
    return bad


@test
def pentest_artex_refusals():
    bad = []
    cases = [
        ("not isolated", FakeArtex(isolation="degraded"), [], "isolation mode"),
        ("another task active", FakeArtex(active="3"), [], "another task"),
        ("remote model", FakeArtex(profiles=[{"id": 1, "base_url": "https://api.example.com/v1", "model": "m"}]), [], "third party"),
        ("several profiles, none default", FakeArtex(profiles=[{"id": 1, "base_url": "http://127.0.0.1:1/v1"},
                                                                {"id": 2, "base_url": "http://127.0.0.1:2/v1"}]), [], "--llm-profile"),
        ("unknown profile", FakeArtex(), ["--llm-profile", "9"], "not on the server"),
    ]
    for label, fake, extra, needle in cases:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                code, out, runs = pt_artex(tmp, fake, *extra)
                if code != 3 or needle not in out:
                    bad.append(f"{label}: exit {code}, want 3 with {needle!r}: {out.strip()[:200]}")
                if fake.posted("/api/tasks"):
                    bad.append(f"{label}: a task was created")
                if runs.exists():
                    bad.append(f"{label}: a record was written")
        finally:
            fake.close()
    fake = FakeArtex(profiles=[{"id": 1, "base_url": "https://api.example.com/v1", "model": "m"}])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, "--allow-remote-model")
            r = pt_records(runs)
            if code != 0 or r[0]["model"]["route"] != "remote":
                bad.append(f"--allow-remote-model must run and record the remote route: exit {code}")
    finally:
        fake.close()
    b = artex_mod.ArtexBackend(url="http://artex.example.com:8787", user="tester")
    if not any("https" in m for m in b.available()):
        bad.append("plain http to a server outside the estate must not be ready")
    b = artex_mod.ArtexBackend(url="https://artex.example.com", user="tester")
    if not any("ARTEX_PASSWORD" in m for m in b.available()) and not os.environ.get("ARTEX_PASSWORD"):
        bad.append("a missing password is not named")
    return bad


@test
def pentest_artex_refuses_a_redirect_and_reads_ports_strictly():
    """A redirect is an error, so the token never moves on; a port that is not ASCII digits from 1 to 65535 is left
    out, and never ends the run without a record."""
    bad = []
    fake = FakeArtex(redirect=True)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake)
            if code != 3 or "HTTP 302" not in out:
                bad.append(f"a redirect must be refused before a task is created: exit {code}: {out.strip()[:200]}")
            if any(p == "/elsewhere" for _, p, _, _ in fake.requests):
                bad.append("the redirect was followed, with the token")
            if fake.posted("/api/tasks"):
                bad.append("a task was created")
            if runs.exists():
                bad.append("a refused run wrote a record")
    finally:
        fake.close()
    odd = [{"ip": "192.0.2.10", "ports": [8080, "\u00b2", 0, 70000, True, "22", {"port": "\u00b2"}, {"port": 443, "service": "https"}]}]
    fake = FakeArtex(assets=odd, findings=[ARTEX_FINDING])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake)
            r = pt_records(runs)
            if code != 0 or not r:
                bad.append(f"odd ports must not end the run without a record: exit {code}: {out.strip()[:200]}")
            elif [p["port"] for a in r[0]["assets"] for p in a["ports"]] != [8080, 22, 443]:
                bad.append(f"ports: want 8080, 22 and 443 only: {r[0]['assets']}")
            elif not any(n.startswith("5 ports the server listed were not port numbers") for n in r[0]["notes"]):
                bad.append(f"the ports left out are not counted in the notes: {r[0]['notes']}")
    finally:
        fake.close()
    for v, want in ((8080, 8080), ("8080", 8080), ("\u00b2", None), ("0", None), (65536, None), (True, None), (None, None), ("8 0", None)):
        if artex_mod.port_of(v) != want:
            bad.append(f"port_of({v!r}) is not {want}")
    return bad


@test
def pentest_artex_timeout_and_task_findings():
    bad = []
    fake = FakeArtex(statuses=("running", "Incomplete scan (timeout)"), task_findings=[dict(ARTEX_FINDING, evidence=[])])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake)
            r = pt_records(runs)
            if code != 1 or not r or r[0]["state"] != "timeout":
                bad.append(f"a timed-out task: exit {code}, state {r and r[0]['state']}")
            elif r[0]["findings"][0]["confirmed"]:
                bad.append("a finding without evidence counts as confirmed")
            else:  # a timed-out server task is paused, and the pause is in the record, not a note for a person
                if ("POST", "/api/tasks/7/control") not in [(m, p) for m, p, _, _ in fake.requests]:
                    bad.append("a timed-out task did not call the control endpoint to pause it")
                if r[0].get("server") != {"backend": "artex", "ref": "7"}:
                    bad.append(f"the server task is not in the record: {r[0].get('server')}")
                stop = r[0].get("stop") or {}
                if stop.get("reason") != "timeout" or stop.get("action") != "pause" or stop.get("requested") is not True:
                    bad.append(f"the pause is not recorded: {stop}")
                if any("stop it on the server" in n for n in r[0]["notes"]):
                    bad.append("the old note telling a person to stop the task on the server is still there")
            gcode, gout = pt_main("gate", runs)
            if gcode != 1 or "lacks evidence" not in gout or "ended timeout" not in gout:
                bad.append(f"gate: {gout}")
    finally:
        fake.close()
    for status, want in (("completed", "complete"), ("Incomplete scan (timeout)", "timeout"), ("failed", "aborted"),
                         ("running", None), ("planning", None)):
        if artex_mod.map_status(status) != want:
            bad.append(f"map_status({status!r}) is not {want}")
    return bad


ARTEX_PLAN = {"scope_name": "office", "targets": ["192.0.2.10"], "exclusions": [], "noise": "quiet", "seconds": 600,
              "authorised_by": {"name": "Erika Example", "role": "Head of IT", "date": "2026-11-28"}, "owner": "Example IT",
              "model_hosts": [], "run_id": "office-artex-x"}


@test
def pentest_artex_ctrl_c_pauses_and_writes_aborted():
    """A Ctrl-C during the poll asks the server to pause the task and writes an aborted record, not a bare interrupt."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    fake = FakeArtex(statuses=("running", "running", "running"))

    def boom(_):
        raise KeyboardInterrupt

    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01, sleep=boom)
        refusals = b.preflight(ARTEX_PLAN)
        if refusals:
            return [f"pre-flight refused: {refusals}"]
        res = b.run(ARTEX_PLAN)
        if res["state"] != "aborted":
            bad.append(f"a Ctrl-C must end aborted: {res['state']}")
        if res.get("server") != {"backend": "artex", "ref": "7"}:
            bad.append(f"the server task is not recorded: {res.get('server')}")
        stop = res.get("stop") or {}
        if stop.get("reason") != "ctrl-c" or stop.get("requested") is not True:
            bad.append(f"the pause is not recorded with reason ctrl-c: {stop}")
        if ("POST", "/api/tasks/7/control") not in [(m, p) for m, p, _, _ in fake.requests]:
            bad.append("a Ctrl-C did not pause the task on the server")
        if any("pw-canary-123" in str(x) or "tok-canary-456" in str(x) for x in (res["state_detail"], res.get("notes") or [])):
            bad.append("a canary reached the record")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_artex_second_ctrl_c_during_pause_still_writes_aborted():
    """A Ctrl-C in the poll loop pauses the task; a second Ctrl-C landing during that pause call must not escape run()
    without a record. The adapter still returns an aborted record that names the server task."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    fake = FakeArtex(statuses=("running", "running", "running"))

    def boom(_):
        raise KeyboardInterrupt  # first Ctrl-C: in the poll sleep

    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01, sleep=boom)
        real_call = b.call

        def call(method, path, *a, **k):
            if "/control" in path:
                raise KeyboardInterrupt  # second Ctrl-C: during the pause call
            return real_call(method, path, *a, **k)

        b.call = call
        if b.preflight(ARTEX_PLAN):
            return ["pre-flight refused"]
        try:
            res = b.run(ARTEX_PLAN)
        except BaseException as e:  # the bug: a second Ctrl-C escapes run() and no record is written
            return [f"run() let a second Ctrl-C escape without a record: {type(e).__name__}"]
        if res.get("state") != "aborted":
            bad.append(f"a second Ctrl-C must still end aborted: {res.get('state')}")
        if res.get("server") != {"backend": "artex", "ref": "7"}:
            bad.append(f"the server task is not recorded: {res.get('server')}")
        stop = res.get("stop") or {}
        if stop.get("reason") != "ctrl-c" or stop.get("requested") is not False:
            bad.append(f"the interrupted pause must be recorded as not requested: {stop}")
        if any("pw-canary-123" in str(x) or "tok-canary-456" in str(x) for x in (res.get("state_detail", ""), res.get("notes") or [])):
            bad.append("a canary reached the record")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_artex_ctrl_c_during_report_fetch_still_writes_aborted():
    """A Ctrl-C while the adapter reads the report (or the evidence export or the findings) must not escape run()
    without a record. The run ends aborted, the task is paused, and the record names the server task."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    fake = FakeArtex(statuses=("running", "completed"))
    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01, sleep=lambda _: None)
        real_call = b.call

        def call(method, path, *a, **k):
            if "/api/report" in path:
                raise KeyboardInterrupt  # Ctrl-C during the result fetch, after the poll loop ended
            return real_call(method, path, *a, **k)

        b.call = call
        if b.preflight(ARTEX_PLAN):
            return ["pre-flight refused"]
        try:
            res = b.run(ARTEX_PLAN)
        except BaseException as e:  # the bug: the fetch is only guarded against ArtexError, so a Ctrl-C escapes run()
            return [f"run() let a Ctrl-C during the fetch escape without a record: {type(e).__name__}"]
        if res.get("state") != "aborted":
            bad.append(f"a Ctrl-C during the fetch must end aborted: {res.get('state')}")
        if res.get("server") != {"backend": "artex", "ref": "7"}:
            bad.append(f"the server task is not recorded: {res.get('server')}")
        if (res.get("stop") or {}).get("action") != "pause":
            bad.append(f"the task was not paused on an interrupt during the fetch: {res.get('stop')}")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_artex_ctrl_c_after_completed_status_is_aborted_not_complete():
    """A Ctrl-C during the assets call, after the status read returned a terminal state, must record the run as
    aborted, not complete: this side did not finish reading the result. A 'complete' record with no findings would
    otherwise pass the gate as a clean run."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    fake = FakeArtex(statuses=("completed",))
    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01, sleep=lambda _: None)
        real_call = b.call

        def call(method, path, *a, **k):
            if path == "/api/assets":
                raise KeyboardInterrupt  # Ctrl-C after the status read, before the result is in hand
            return real_call(method, path, *a, **k)

        b.call = call
        if b.preflight(ARTEX_PLAN):
            return ["pre-flight refused"]
        try:
            res = b.run(ARTEX_PLAN)
        except BaseException as e:
            return [f"run() escaped on a Ctrl-C during the assets call: {type(e).__name__}"]
        if res.get("state") != "aborted":
            bad.append(f"an interrupt after a completed status must be aborted, not {res.get('state')}")
        if (res.get("stop") or {}).get("action") != "pause":
            bad.append(f"the task was not paused: {res.get('stop')}")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_cmd_run_writes_a_record_when_a_backend_interrupt_escapes():
    """The shared backstop: if any backend's run() lets a Ctrl-C (or a bug) escape, cmd_run still writes an aborted
    run record rather than losing the run. Covers every backend from the one call site."""
    bad = []

    class _EscapingBackend:
        STOP_SECONDS = 0
        EXPERIMENTAL = False

        def __init__(self, **kw):
            self.warnings = []

        def available(self):
            return []

        def preflight(self, plan):
            return []

        def run(self, plan):
            raise KeyboardInterrupt  # a backend that lets an interrupt escape its own run()

        def describe(self):
            return {"version": "x", "commit": "", "tools": [], "model": {"route": "none", "name": ""}}

    orig = pentest.backend_class
    pentest.backend_class = lambda name: _EscapingBackend
    try:
        with tempfile.TemporaryDirectory() as tmp:
            sc = pt_write_scope(tmp, pt_scope())
            runs = Path(tmp) / "runs"
            try:
                code, out = pt_main("run", sc, "--backend", "tools", "--confirm", "office", "--runs", runs, "--seconds", "600")
            except BaseException as e:  # the bug: the interrupt escapes cmd_run and no record is written
                return [f"cmd_run let a backend interrupt escape without a record: {type(e).__name__}"]
            recs = sorted(runs.glob("*.json")) if runs.is_dir() else []
            recs = [p for p in recs if not p.name.endswith((".validation.json", ".purged.json", ".stopped.json"))]
            if len(recs) != 1:
                bad.append(f"a backend interrupt must still write exactly one record: {[p.name for p in recs]}")
            else:
                r = json.loads(recs[0].read_text())
                if r.get("state") != "aborted":
                    bad.append(f"the backstop record must be aborted: {r.get('state')}")
                if r.get("schema") != "pentest-run/1" or not r.get("run_id"):
                    bad.append(f"the backstop record must be a well-formed run record: {r.get('schema')}, {r.get('run_id')}")
    finally:
        pentest.backend_class = orig
    return bad


@test
def pentest_cmd_run_writes_a_whole_record_despite_a_ctrl_c_in_the_write_stretch():
    """Gap: a Ctrl-C after backend.run() returns — in the backstop, the scrub, the artifact writes, trust_of, or the
    final write — must leave a whole record, not none and not half. cmd_run defers SIGINT over that stretch, writes the
    record atomically, and once it is on disk prints where it is and exits 130. Here run() escapes with one interrupt
    (the backstop builds the record) and a real SIGINT lands during the build, inside the guard (in sha256_file)."""
    import signal as _sig
    bad = []

    class _Escaping:
        STOP_SECONDS = 0
        EXPERIMENTAL = False

        def __init__(self, **kw):
            self.warnings = []

        def available(self):
            return []

        def preflight(self, plan):
            return []

        def run(self, plan):
            raise KeyboardInterrupt  # the first Ctrl-C: escapes run(), caught by the backstop

        def describe(self):
            return {"version": "x", "commit": "", "tools": [], "model": {"route": "none", "name": ""}}

    def sha_boom(_):
        os.kill(os.getpid(), _sig.SIGINT)  # a Ctrl-C lands while the record is being built, inside the guard
        return ""

    orig_bc, orig_sha = pentest.backend_class, pentest.sha256_file
    pentest.backend_class = lambda name: _Escaping
    pentest.sha256_file = sha_boom
    try:
        with tempfile.TemporaryDirectory() as tmp:
            sc = pt_write_scope(tmp, pt_scope())
            runs = Path(tmp) / "runs"
            try:
                code, out = pt_main("run", sc, "--backend", "tools", "--confirm", "office", "--runs", runs, "--seconds", "600")
            except BaseException as e:  # the gap: an unhandled deferred interrupt would escape cmd_run
                return [f"cmd_run did not handle the deferred interrupt: {type(e).__name__}"]
            if code != 130:
                bad.append(f"an interrupt during the build must exit 130: {code}")
            if "record:" not in out:
                bad.append(f"the operator must be told where the record is: {out!r}")
            recs = [p for p in (runs.glob("*.json") if runs.is_dir() else [])
                    if not p.name.endswith((".validation.json", ".purged.json", ".stopped.json"))]
            if len(recs) != 1:
                bad.append(f"the record must be written whole despite the Ctrl-C: {[p.name for p in recs]}")
            else:
                try:
                    r = json.loads(recs[0].read_text())
                except ValueError as e:
                    return [f"the record is not whole JSON (a half write): {e}"]
                if r.get("schema") != "pentest-run/1" or r.get("state") != "aborted":
                    bad.append(f"the record must be a whole aborted run: {r.get('schema')}, {r.get('state')}")
            if runs.is_dir() and any(".tmp-" in p.name for p in runs.iterdir()):
                bad.append("a temp file from the atomic write was left behind")
    finally:
        pentest.backend_class, pentest.sha256_file = orig_bc, orig_sha
        _sig.signal(_sig.SIGINT, _sig.default_int_handler)  # restore, in case a handler leaked
    return bad


@test
def pentest_artex_task_read_answering_with_a_list_still_writes_aborted_with_the_server_ref():
    """A server that answers the task read with a non-object (a list) must not escape run() and drop the server ref.
    The poll loop breaks on it, the task is paused, and the aborted record still names the server task."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    fake = FakeArtex()
    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01, sleep=lambda _: None)
        real_call = b.call

        def call(method, path, *a, **k):
            if method == "GET" and path == "/api/tasks/7":
                return ["not", "an", "object"]  # a malformed task read
            return real_call(method, path, *a, **k)

        b.call = call
        if b.preflight(ARTEX_PLAN):
            return ["pre-flight refused"]
        try:
            res = b.run(ARTEX_PLAN)
        except BaseException as e:
            return [f"a list task-read answer escaped run(): {type(e).__name__}"]
        if res.get("state") != "aborted":
            bad.append(f"a malformed task read must end aborted: {res.get('state')}")
        if res.get("server") != {"backend": "artex", "ref": "7"}:
            bad.append(f"the server task must still be recorded: {res.get('server')}")
        if (res.get("stop") or {}).get("action") != "pause":
            bad.append(f"the task must still be paused: {res.get('stop')}")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_artex_ctrl_c_during_the_timeout_pause_is_aborted_not_timeout():
    """Gap: a Ctrl-C during the pause call on the timeout path is not swallowed. The operator asked to stop, so the run
    is recorded aborted, the result fetch is skipped, and the failed pause stays in the record (without the internal
    interrupted flag)."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    fake = FakeArtex(statuses=("Incomplete scan (timeout)",))  # the server reports its own timeout on the first poll
    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01, sleep=lambda _: None)
        real_call = b.call

        def call(method, path, *a, **k):
            if "/control" in path:
                raise KeyboardInterrupt  # Ctrl-C during the timeout pause
            return real_call(method, path, *a, **k)

        b.call = call
        if b.preflight(ARTEX_PLAN):
            return ["pre-flight refused"]
        try:
            res = b.run(ARTEX_PLAN)
        except BaseException as e:
            return [f"a Ctrl-C during the timeout pause escaped run(): {type(e).__name__}"]
        if res.get("state") != "aborted":
            bad.append(f"a Ctrl-C during the timeout pause must be aborted, not {res.get('state')}")
        if "report.md" in (res.get("artifacts") or {}):
            bad.append("the result fetch was not skipped after the interrupt")
        stop = res.get("stop") or {}
        if stop.get("requested") is not False or "interrupted" in stop:
            bad.append(f"the failed pause must be in the record without the internal flag: {stop}")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_stop_writes_a_sidecar_and_leaves_the_record_unchanged():
    """pentest.py stop no longer rewrites the run record (which a blue review hashes): it writes the stop to a
    <run_id>.stopped.json sidecar and leaves the record byte-for-byte unchanged. Running it twice accumulates stops.
    The gate reads the sidecar's stop, so a timed-out server run that was stopped by hand still passes."""
    bad = []
    old = dict(os.environ)
    fake = FakeArtex()
    try:
        os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            run_id = "office-artex-20261201T090000Z-aa01"
            rec = {"schema": "pentest-run/1", "run_id": run_id,
                   "backend": {"name": "artex", "version": "0.7.0", "experimental": False, "trusted": False},
                   "model": {"route": "none", "name": ""},
                   "scope": {"name": "office", "sha256_start": "a" * 64, "sha256_end": "a" * 64, "targets": ["192.0.2.0/24"],
                             "exclusions": [], "window": {"start": "2026-12-01T08:00:00+01:00", "end": "2026-12-01T18:00:00+01:00"}},
                   "started": "2026-12-01T09:00:00Z", "finished": "2026-12-01T10:00:00Z", "budget": {"seconds": 60},
                   "state": "timeout", "assets": [], "findings": [], "notes": [], "artifacts": [],
                   "server": {"backend": "artex", "ref": "7"}}
            rec_path = runs / f"{run_id}.json"
            rec_path.write_text(json.dumps(rec, indent=1) + "\n")
            rec_bytes = rec_path.read_bytes()
            sidecar = runs / f"{run_id}.stopped.json"
            # a timed-out server run with no recorded stop fails the gate until it is stopped
            code, out = pt_main("gate", str(runs))
            if code != 1 or "records no stop" not in out:
                bad.append(f"a timed-out server run with no stop must fail the gate: exit {code}: {out}")
            # stop writes a sidecar, leaves the record unchanged
            code, out = pt_main("stop", str(rec_path), "--artex-url", fake.url, "--artex-user", "tester")
            if code != 0:
                bad.append(f"stop must exit 0 when the pause is requested: exit {code}: {out}")
            if rec_path.read_bytes() != rec_bytes:
                bad.append("stop must leave the run record byte-for-byte unchanged")
            if not sidecar.is_file():
                bad.append("stop must write a <run_id>.stopped.json sidecar")
            else:
                s = json.loads(sidecar.read_text())
                if s.get("schema") != "pentest-stop-marker/1" or s.get("run_id") != run_id or len(s.get("stops", [])) != 1:
                    bad.append(f"the sidecar is wrong: {s}")
                elif s["stops"][0].get("reason") != "manual" or s["stops"][0].get("requested") is not True:
                    bad.append(f"the sidecar's stop is wrong: {s['stops']}")
            # the gate now reads the sidecar's stop, so the "records no stop" problem is gone; the timed-out state is a
            # separate, expected failure (stopping a run by hand does not turn it into a clean result)
            code, out = pt_main("gate", str(runs))
            if "records no stop" in out:
                bad.append(f"the gate must read the sidecar's stop: {out}")
            if "ended timeout" not in out:
                bad.append(f"a timed-out run must still fail the gate on its state: {out}")
            # gate on the single record file also pulls in its sibling sidecar
            code, out = pt_main("gate", str(rec_path))
            if "records no stop" in out:
                bad.append(f"gate on a single record file must read the sidecar: {out}")
            # running stop again accumulates a second entry and still leaves the record unchanged
            code, out = pt_main("stop", str(rec_path), "--artex-url", fake.url, "--artex-user", "tester")
            if rec_path.read_bytes() != rec_bytes:
                bad.append("a second stop must still leave the record unchanged")
            s = json.loads(sidecar.read_text())
            if len(s.get("stops", [])) != 2:
                bad.append(f"a second stop must accumulate in the sidecar: {s.get('stops')}")
            if "pw-canary-123" in out or "tok-canary-456" in out or "pw-canary-123" in sidecar.read_text():
                bad.append("a canary reached the stop output or the sidecar")
            # hand-over is a reader too: it must see the sidecar's stop, not refuse the run for recording no stop
            code, out = pt_main("handover", str(rec_path), "--json")
            if "records no stop" in out:
                bad.append(f"hand-over must read the sidecar's stop: {out}")
            if not pentest.stopped_by_sidecar(str(rec_path), json.loads(rec_path.read_text())):
                bad.append("stopped_by_sidecar must see a well-formed sidecar")
            # validate is a reader too: with the sidecar it must not list "records no stop"
            baseline = runs / "baseline.json"
            baseline.write_text(json.dumps({"schema": "pentest-baseline/1", "name": "b",
                                            "findings": [{"id": "CVE-2026-0001"}]}))
            code, out = pt_main("validate", str(rec_path), "--baseline", str(baseline))
            if "records no stop" in out:
                bad.append(f"validate must read the sidecar's stop: {out}")
            # a sidecar whose inner run_id does not match the record is not counted by stopped_by_sidecar
            other = runs / f"{run_id}.stopped.json"
            other.write_text(json.dumps({"schema": "pentest-stop-marker/1", "run_id": "some-other-run",
                                         "at": "2026-12-01T09:00:00Z",
                                         "stops": [{"reason": "manual", "action": "pause", "requested": True, "outcome": "ok"}]}))
            if pentest.stopped_by_sidecar(str(rec_path), json.loads(rec_path.read_text())):
                bad.append("a sidecar whose run_id does not match the record must not count")
            # stop refuses to adopt that foreign sidecar rather than relabel it with this run's id
            code, out = pt_main("stop", str(rec_path), "--artex-url", fake.url, "--artex-user", "tester")
            if code == 0 or "not this run's stop marker" not in out:
                bad.append(f"stop must refuse a foreign sidecar: exit {code}: {out}")
            if json.loads(other.read_text()).get("run_id") != "some-other-run":
                bad.append("stop must not rewrite the foreign sidecar")
    finally:
        fake.close()
        os.environ.clear()
        os.environ.update(old)
    # gate unit checks on the stop marker
    if pentest_check.stop_marker_problems({"schema": "pentest-stop-marker/1", "run_id": "r", "at": "2026-12-03T02:00:00Z",
                                           "stops": [{"reason": "manual", "action": "pause", "requested": True, "outcome": "ok"}]}):
        bad.append("a well-formed stop marker must pass")
    if not pentest_check.stop_marker_problems({"schema": "pentest-stop-marker/1", "run_id": "r", "at": "x", "stops": []}):
        bad.append("a malformed stop marker must fail")
    tr = {"server": {"backend": "artex", "ref": "7"}, "state": "timeout"}
    if pentest_check.stop_problems(tr, stopped=True):
        bad.append("a sidecar stop must satisfy the timed-out stop rule")
    if not pentest_check.stop_problems(tr, stopped=False):
        bad.append("a timed-out server run with no stop must be a problem")
    return bad


@test
def pentest_mask_findings_redacts_evidence_text():
    """mask_findings redacts secret values in a finding's title and its evidence detail and source, leaves the target,
    severity and cve, counts the redactions, and does not mutate its input (from the controls review)."""
    bad = []
    kinds = pentest.secret_kinds()
    token = "Bearer " + "Z" * 24  # built at run time so this file carries no secret pattern
    findings = [{"id": "F1", "title": f"endpoint answered with {token}", "target": "192.0.2.10",
                 "severity": "high", "cve": ["CVE-2026-0001"], "confirmed": True,
                 "evidence": [{"source": f"GET / with {token}", "kind": "http", "detail": f"the response carried {token}"}]}]
    out, n = pentest.mask_findings(findings, kinds)
    f = out[0]
    if n < 3:
        bad.append(f"the title, the detail and the source secret should all be counted: {n}")
    blob = json.dumps(f)
    if token in blob:
        bad.append("the secret survived in the finding text")
    if "Bearer ****" not in f["title"] or "endpoint answered with" not in f["title"]:
        bad.append(f"the title secret was not masked while keeping its text: {f['title']!r}")
    if f["target"] != "192.0.2.10" or f["severity"] != "high" or f["cve"] != ["CVE-2026-0001"]:
        bad.append("mask_findings changed a field it must leave (target/severity/cve)")
    if findings[0]["title"] != f"endpoint answered with {token}" or findings[0]["evidence"][0]["detail"] != f"the response carried {token}":
        bad.append("mask_findings mutated its input")
    return bad


@test
def pentest_run_masks_finding_evidence_in_the_record():
    """cmd_run masks secret values in a finding's evidence text when it writes the record, so the record's own sha256 is
    taken over the masked content and the secret is never committed. The mask runs at creation, not retroactively."""
    bad = []
    token = "Bearer " + "Q" * 24  # built at run time; the file carries no secret pattern
    finding = {"id": 31, "task_id": 7, "title": f"endpoint leaks {token}", "severity": "High",
               "target": "http://192.0.2.10:8080/api/tags", "cve": [],
               "evidence": [{"request": f"GET /api/tags\nAuthorization: {token}", "status": 200}]}
    fake = FakeArtex(findings=[finding])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            recs = pt_records(runs)
            if len(recs) != 1:
                return [f"expected one record: exit {code}: {out[-300:]}"]
            r = recs[0]
            blob = json.dumps(r.get("findings"))
            if token in blob:
                bad.append("the secret survived in the record's finding evidence")
            if "Bearer ****" not in blob:
                bad.append(f"the evidence secret was not masked in the record: {blob[:300]}")
            if not any("redacted from finding titles and evidence" in n for n in r.get("notes") or []):
                bad.append(f"no scrub note for the finding title and evidence: {r.get('notes')}")
            # the record on disk is the masked content: its bytes contain the mask, not the token
            raw = (Path(runs) / f"{r['run_id']}.json").read_text()
            if token in raw:
                bad.append("the record file on disk still holds the secret")
    finally:
        fake.close()
    return bad


@test
def pentest_runs_gitignore_covers_every_artifact_and_merges():
    """The runs .gitignore ignores every raw-artifact extension, including the scanner output files. A fresh directory
    gets the full set; a directory with an older .gitignore gets the missing patterns appended, keeping the team's own
    lines, and a second call changes nothing."""
    bad = []
    want = ("*.report.md", "*.evidence.zip", "*.nmap.xml", "*.nuclei.jsonl", "*.findings.jsonl", "*.vulnerabilities.txt")
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / "fresh"
        fresh.mkdir()
        pentest.ensure_runs_gitignore(fresh)
        lines = (fresh / ".gitignore").read_text().splitlines()
        for pat in want:
            if pat not in lines:
                bad.append(f"a fresh .gitignore is missing {pat}")
        old = Path(tmp) / "old"
        old.mkdir()
        (old / ".gitignore").write_text("# old\n*.report.md\n*.evidence.zip\nnotes.txt\n")
        pentest.ensure_runs_gitignore(old)
        text = (old / ".gitignore").read_text()
        lines = text.splitlines()
        for pat in want:
            if pat not in lines:
                bad.append(f"the merged .gitignore is missing {pat}")
        if "notes.txt" not in lines:
            bad.append("the merge dropped the team's own line")
        if lines.count("*.report.md") != 1 or lines.count("*.evidence.zip") != 1:
            bad.append("the merge duplicated a pattern already present")
        pentest.ensure_runs_gitignore(old)
        if (old / ".gitignore").read_text() != text:
            bad.append("a second call changed the .gitignore (not idempotent)")
        # a .gitignore with a non-UTF-8 byte must not raise and lose the run; it is merged, the team's bytes survive
        raw = Path(tmp) / "raw"
        raw.mkdir()
        (raw / ".gitignore").write_bytes(b"# caf\xe9 notes\n*.report.md\n")
        try:
            pentest.ensure_runs_gitignore(raw)
        except Exception as e:
            bad.append(f"ensure_runs_gitignore raised on a non-UTF-8 file: {type(e).__name__}")
        data = (raw / ".gitignore").read_bytes()
        if b"\xe9" not in data:
            bad.append("the team's non-UTF-8 byte was lost in the merge")
        lines = data.decode("utf-8", "surrogateescape").splitlines()
        for pat in want:
            if pat not in lines:
                bad.append(f"the merged non-UTF-8 .gitignore is missing {pat}")
    return bad


@test
def pentest_managed_ignores_cover_every_backend_artifact():
    """The runs .gitignore must ignore every artifact a backend writes. The template's patterns equal MANAGED_IGNORES,
    and every artifacts[...] / artifacts_bytes[...] key in the backends matches one of them, so a new scanner output
    added to a backend without a matching ignore is caught here instead of being committed silently."""
    import fnmatch
    bad = []
    tmpl = (MODULE / "templates/security/pentest/runs/.gitignore").read_text().splitlines()
    patterns = [ln.strip() for ln in tmpl if ln.strip() and not ln.startswith("#")]
    if patterns != list(pentest.MANAGED_IGNORES):
        bad.append(f"template patterns {patterns} != MANAGED_IGNORES {list(pentest.MANAGED_IGNORES)}")
    names = set()
    for src in (MODULE / "skills/pentest").glob("backend_*.py"):
        for m in re.finditer(r'artifacts(?:_bytes)?\[(["\'])([^"\']+)\1\]\s*=', src.read_text()):
            names.add(m.group(2))
    if not names:
        bad.append("found no artifact names in the backends to check")
    for name in sorted(names):
        if not any(fnmatch.fnmatch(f"run.{name}", pat) for pat in pentest.MANAGED_IGNORES):
            bad.append(f"artifact {name!r} is written by a backend but no MANAGED_IGNORES pattern covers it")
    return bad


@test
def pentest_purge_skips_a_run_id_with_a_path_separator():
    """purge must not build a marker path from a run_id with a path separator: it skips the record with a note rather
    than writing the marker outside the runs folder or raising when the parent folder is missing (#112)."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp)
        rec = {"schema": "pentest-run/1", "run_id": "office/../evil-20261201T090000Z-bb02",
               "scope": {"name": "x", "retention_days": 1}, "finished": "2020-01-01T00:00:00Z",
               "state": "complete", "artifacts": []}
        (runs / "badpurge.json").write_text(json.dumps(rec))
        try:
            code, out = pt_main("purge", str(runs), "--apply")
        except Exception as e:
            return [f"purge crashed on a path-separator run_id: {type(e).__name__}: {e}"]
        if "Traceback" in out:
            bad.append(f"purge printed a traceback: {out[:200]}")
        if "path separator" not in out:
            bad.append(f"purge did not report skipping the bad run_id: {out[:200]}")
        if list(runs.glob("*.purged.json")):
            bad.append("purge wrote a marker for a path-separator run_id")
    return bad


@test
def pentest_new_fail_fixtures_each_isolate_one_hit():
    """Each of the fail fixtures added for the pentest-runs check produces exactly its one intended hit, so
    gate.rule-fixtures still catches it if the fixture stops failing (#83)."""
    bad = []
    runs = MODULE / "checks/fixtures/security.pentest-runs/fail/security/pentest/runs"
    want = {"notargets-tools-20261201T090000Z-0f01": "names no scope targets",
            "noseverity-tools-20261201T090000Z-0f02": "has no severity",
            "nohash-tools-20261201T090000Z-0f03": "scope hash at start or end missing",
            "badschema-tools-20261201T090000Z-0f04": "schema is not pentest-run/1",
            "multitarget-tools-20261201T090000Z-0f05": "names a host outside the scope: 203.0.113.9",
            "gateapproval-artex-20261201T090000Z-ga01": "allowed an out-of-scope target: 203.0.113.9"}
    for name, needle in want.items():
        rec = json.loads((runs / f"{name}.json").read_text())
        probs = pentest_check.record_problems(rec)
        msgs = [m for _, m in probs]
        if len(probs) != 1 or needle not in msgs[0]:
            bad.append(f"{name}: expected one hit containing {needle!r}, got {probs}")
    # the matching pass fixture (clean approvals, one allowed in-scope, one denied out-of-scope) has no problem
    pass_runs = MODULE / "checks/fixtures/security.pentest-runs/pass/security/pentest/runs"
    clean = json.loads((pass_runs / "gateapproval-artex-20261201T090000Z-ga02.json").read_text())
    if pentest_check.record_problems(clean):
        bad.append(f"the clean-approvals pass fixture must have no problem: {pentest_check.record_problems(clean)}")
    return bad


@test
def pentest_runs_description_names_its_rules():
    """The gate prints pentest_runs.DESCRIPTION, so it must name the rules it enforces: the scope-targets rule, the
    severity rule, and the window rule with its condition, aligned with SKILL step 3 (#83)."""
    bad = []
    d = pentest_check.DESCRIPTION
    for needle in ("names at least one scope target", "carry a severity and evidence",
                   "when the record carries both run times and the window"):
        if needle not in d:
            bad.append(f"DESCRIPTION does not name: {needle!r}")
    return bad


@test
def pentest_llm_profile_help_matches_the_remote_model_rule():
    """The --llm-profile help must not claim the endpoint "must be local": a rented model host declared in the scope is
    allowed without --allow-remote-model, and only a remote endpoint needs the flag (#100)."""
    bad = []
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            pentest.main(["run", "--help"])
    except SystemExit:
        pass
    text = " ".join(buf.getvalue().split())  # collapse argparse's line wrapping before matching
    if "--llm-profile" not in text:
        bad.append("the run help does not list --llm-profile")
    if "local or a model host you declared" not in text:  # the rule: a declared rented host is allowed without the flag
        bad.append("the --llm-profile help does not state that a declared model host is allowed")
    if "a remote one needs --allow-remote-model" not in text:
        bad.append("the --llm-profile help does not state that a remote endpoint needs --allow-remote-model")
    return bad


@test
def pentest_gate_and_stop_use_the_run_id_safely():
    """The gate finds a run's stop sidecar by the record's run_id, not by the record's file name, so a record that was
    renamed still carries its hand stop (#112). A run_id with a path separator does not crash stop, hand-over,
    validate or the gate with a ValueError; it is refused or read as no sidecar (#112)."""
    bad = []
    old = dict(os.environ)
    fake = FakeArtex()
    try:
        os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            (runs / "b.json").write_text(json.dumps({"schema": "pentest-baseline/1", "name": "b", "findings": []}))

            def write_run(run_id, name):
                rec = {"schema": "pentest-run/1", "run_id": run_id,
                       "backend": {"name": "artex", "version": "0.7.0", "experimental": False, "trusted": False},
                       "model": {"route": "none", "name": ""},
                       "scope": {"name": "office", "sha256_start": "a" * 64, "sha256_end": "a" * 64,
                                 "targets": ["192.0.2.0/24"], "exclusions": [],
                                 "window": {"start": "2026-12-01T08:00:00+01:00", "end": "2026-12-01T18:00:00+01:00"}},
                       "started": "2026-12-01T09:00:00Z", "finished": "2026-12-01T10:00:00Z", "budget": {"seconds": 60},
                       "state": "timeout", "assets": [], "findings": [], "notes": [], "artifacts": [],
                       "server": {"backend": "artex", "ref": "7"}}
                p = runs / name
                p.write_text(json.dumps(rec, indent=1) + "\n")
                return p, rec

            # the renamed-record case (#112): the record file is renamed; the sidecar keeps the <run_id> name; the gate still finds it
            run_id = "office-artex-20261201T090000Z-aa01"
            rec_path, rec = write_run(run_id, "renamed-by-hand.json")
            (runs / f"{run_id}.stopped.json").write_text(json.dumps(
                {"schema": "pentest-stop-marker/1", "run_id": run_id, "at": "2026-12-01T09:30:00Z",
                 "stops": [{"reason": "manual", "action": "pause", "requested": True, "outcome": "ok"}]}) + "\n")
            if not pentest.stopped_by_sidecar(str(rec_path), rec):
                bad.append("stopped_by_sidecar must find the sidecar by the record's run_id, not the file name")
            code, out = pt_main("gate", str(rec_path))
            if "records no stop" in out:
                bad.append(f"gate on a renamed record must read the run_id sidecar: {out}")

            # the path-separator case (#112): a run_id with a path separator must not crash the readers with a ValueError
            bad_path, bad_rec = write_run("office/../evil-20261201T090000Z-bb02", "bad.json")
            try:
                if pentest.stopped_by_sidecar(str(bad_path), bad_rec):  # must not raise, and must not claim a stop
                    bad.append("stopped_by_sidecar must read a run_id with a separator as no sidecar")
            except Exception as e:
                bad.append(f"stopped_by_sidecar crashed on a run_id with a separator: {type(e).__name__}")
            sidecars_before = set(runs.glob("*.stopped.json"))  # part A left one; the refused stop must add none
            for cmd, extra in (("stop", ["--artex-url", fake.url, "--artex-user", "tester"]),
                               ("handover", ["--json"]), ("validate", ["--baseline", str(runs / "b.json")]),
                               ("gate", [])):
                try:
                    code, out = pt_main(cmd, str(bad_path), *extra)
                except Exception as e:
                    bad.append(f"{cmd} crashed on a run_id with a separator: {type(e).__name__}: {e}")
                    continue
                if "Traceback" in out:
                    bad.append(f"{cmd} printed a traceback on a bad run_id: {out[:200]}")
                if cmd == "stop":  # stop must refuse before the backend, not pause the task or write a sidecar
                    if code == 0 or "refused" not in out:
                        bad.append(f"stop must refuse a path-separator run_id: exit {code}: {out[:200]}")
                    if set(runs.glob("*.stopped.json")) != sidecars_before:
                        bad.append("stop wrote a stop sidecar for a refused run_id")
    finally:
        fake.close()
        os.environ.clear()
        os.environ.update(old)
    return bad


@test
def pentest_purple_loop_skips_the_sidecars():
    """The purple loop reads run records, not the sidecars. A `<run_id>.stopped.json` or `<run_id>.purged.json` beside
    a reviewed run must not be parsed as a run record: both carry the run's run_id, so without the skip they shadow the
    record's hash and state under the same key and the review reads as 'changed after the review' / 'ended None'.
    Copies the passing fixture, drops both sidecars beside the reviewed run, and asserts the loop still passes."""
    import shutil
    bad = []
    src = MODULE / "checks/fixtures/security.purple-loop/pass"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(src, root, dirs_exist_ok=True)
        reviewed = "office-tools-20261201T100000Z-aa01"
        runs = root / "security/pentest/runs"
        (runs / f"{reviewed}.stopped.json").write_text(json.dumps(
            {"schema": "pentest-stop-marker/1", "run_id": reviewed, "at": "2026-12-01T11:30:00Z",
             "stops": [{"reason": "manual", "action": "pause", "requested": True, "outcome": "ok"}]}))
        (runs / f"{reviewed}.purged.json").write_text(json.dumps(
            {"schema": "pentest-purge-marker/1", "run_id": reviewed, "at": "2026-12-05T02:00:00Z",
             "record": "purge-x.json", "files": []}))
        r = check_rule(purple_check, str(root))
        if r.get("result") != "pass":
            bad.append(f"the sidecars must not break the purple loop: {r.get('result')}: "
                       f"{[h.get('snippet') for h in r.get('hits', [])]}")
    return bad


@test
def pentest_stop_command_artex_and_pentagi():
    """pentest.py stop reads a run record, finds the server task it created, and asks the server to stop it."""
    bad = []
    old = dict(os.environ)
    # ARTEX: the stop logs in and pauses; a failed control call exits non-zero and records requested false
    fake = FakeArtex()
    try:
        os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
        with tempfile.TemporaryDirectory() as tmp:
            rec = Path(tmp) / "office-artex-x.json"
            rec.write_text(json.dumps({"schema": "pentest-run/1", "run_id": "office-artex-x", "state": "timeout",
                                       "server": {"backend": "artex", "ref": "7"}}))
            rec_bytes = rec.read_bytes()
            code, out = pt_main("stop", rec, "--artex-url", fake.url, "--artex-user", "tester")
            side = json.loads((Path(tmp) / "office-artex-x.stopped.json").read_text())
            last = (side.get("stops") or [{}])[-1]
            if code != 0 or ("POST", "/api/tasks/7/control") not in [(m, p) for m, p, _, _ in fake.requests]:
                bad.append(f"artex stop did not pause the task: exit {code}: {out.strip()[:200]}")
            if last.get("requested") is not True or last.get("reason") != "manual":
                bad.append(f"the sidecar's stop was not written: {side.get('stops')}")
            if rec.read_bytes() != rec_bytes:
                bad.append("stop must leave the run record byte-for-byte unchanged")
            if "pw-canary-123" in out or "tok-canary-456" in out:
                bad.append("a canary reached the stop output")
    finally:
        fake.close()
        os.environ.clear()
        os.environ.update(old)
    fake = FakeArtex(control_fails=True)
    try:
        os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
        with tempfile.TemporaryDirectory() as tmp:
            rec = Path(tmp) / "office-artex-x.json"
            rec.write_text(json.dumps({"schema": "pentest-run/1", "run_id": "office-artex-x", "state": "timeout",
                                       "server": {"backend": "artex", "ref": "7"}}))
            rec_bytes = rec.read_bytes()
            code, out = pt_main("stop", rec, "--artex-url", fake.url, "--artex-user", "tester")
            side = json.loads((Path(tmp) / "office-artex-x.stopped.json").read_text())
            if code != 1 or (side.get("stops") or [{}])[-1].get("requested") is not False:
                bad.append(f"a failed control call must exit 1 and record requested false in the sidecar: exit {code}")
            if rec.read_bytes() != rec_bytes:
                bad.append("a failed stop must still leave the record unchanged")
    finally:
        fake.close()
        os.environ.clear()
        os.environ.update(old)
    # PentAGI: the stop issues the PUT stop action
    fake = FakePentagi()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            rec = Path(tmp) / "office-pentagi-x.json"
            rec.write_text(json.dumps({"schema": "pentest-run/1", "run_id": "office-pentagi-x", "state": "timeout",
                                       "server": {"backend": "pentagi", "ref": "42"}}))
            code, out = pt_main("stop", rec, "--pentagi-url", fake.url, env=dict(os.environ, PENTAGI_TOKEN="tok-canary-pentagi"))
            if code != 0 or "stop" not in fake.actions():
                bad.append(f"pentagi stop did not stop the flow: exit {code}, actions {fake.actions()}: {out.strip()[:200]}")
    finally:
        fake.close()
        os.environ.clear()
        os.environ.update(old)
    # a record with no server task is refused; a local backend has nothing to stop
    with tempfile.TemporaryDirectory() as tmp:
        rec = Path(tmp) / "office-tools-x.json"
        rec.write_text(json.dumps({"schema": "pentest-run/1", "run_id": "office-tools-x", "state": "timeout"}))
        code, out = pt_main("stop", rec)
        if code != 2 or "no server task" not in out:
            bad.append(f"a record with no server task must be refused: exit {code}: {out.strip()[:200]}")
    return bad


@test
def pentest_local_backends_write_aborted_on_interrupt():
    """A Ctrl-C to the adapter stops the local scanner and still writes an aborted record (tools and strix)."""
    bad = []
    orig = tools_mod._run
    tools_mod._run = lambda cmd, deadline: ("", "", False, None, True)
    try:
        res = tools_mod.ToolsBackend().run({"targets": ["192.0.2.10"], "exclusions": [], "noise": "quiet", "seconds": 600,
                                            "run_id": "office-tools-x"})
        if res["state"] != "aborted" or "interrupted" not in res["state_detail"]:
            bad.append(f"tools interrupt: {res['state']} {res['state_detail']!r}")
        if res["findings"]:
            bad.append("an interrupted tools run carried findings")
    finally:
        tools_mod._run = orig
    orig = strix_mod._run
    strix_mod._run = lambda cmd, deadline, env, cwd, log: (False, None, True)
    try:
        plan = {"scope_name": "office", "owner": "Example IT", "authorised_by": {"name": "E", "role": "r", "date": "2026-11-28"},
                "targets": ["192.0.2.10"], "exclusions": [], "noise": "quiet", "run_id": "office-strix-x", "seconds": 600}
        b = strix_mod.StrixBackend(strix_model="openai/m", strix_model_url="http://127.0.0.1:11434/v1", strix_image="img")
        res = b.run(plan)
        if res["state"] != "aborted" or "interrupted" not in res["state_detail"]:
            bad.append(f"strix interrupt: {res['state']} {res['state_detail']!r}")
    finally:
        strix_mod._run = orig
    return bad


@test
def pentest_stop_gate_rule():
    """The gate requires a server-backed run that timed out to record the stop it issued, and a stop to be well-formed."""
    bad = []

    def base(**over):
        r = {"schema": "pentest-run/1", "state": "timeout", "scope": {"sha256_start": "a" * 64, "sha256_end": "a" * 64,
             "targets": ["192.0.2.0/24"], "window": {}}, "assets": [], "findings": []}
        r.update(over)
        return r

    def stops(rec):
        return [m for f, m in pentest_check.record_problems(rec) if f == "stop"]

    server = {"backend": "artex", "ref": "7"}
    good_stop = {"reason": "timeout", "action": "pause", "requested": True, "outcome": "asked the server to pause task 7"}
    cases = [
        ("timeout server, no stop", base(server=server), 1),
        ("timeout server, good stop", base(server=server, stop=good_stop), 0),
        ("aborted server, no stop", base(state="aborted", server=server), 0),
        ("complete server, no stop", base(state="complete", server=server), 0),
        ("stop but no server", base(stop=good_stop), 1),
        ("timeout server, malformed stop reason", base(server=server, stop=dict(good_stop, reason="whenever")), 1),
        ("timeout server, stop not requested-bool", base(server=server, stop=dict(good_stop, requested="yes")), 1),
        ("no server at all, timeout", base(), 0),
    ]
    for name, rec, want in cases:
        got = len(stops(rec))
        if got != want:
            bad.append(f"{name}: {got} stop problems, want {want}: {stops(rec)}")
    return bad


class _Boom(BaseException):
    pass


@test
def pentest_artex_interrupt_before_a_task_id_and_a_poll_bug():
    """A Ctrl-C before the server returns a task id writes an aborted record with no server task and no control call
    (so the gate does not reject the adapter's own abort); a non-interrupt bug in the poll is recorded reason 'server'."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    # Ctrl-C during the create call, before any task id exists
    fake = FakeArtex()
    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01)
        if b.preflight(ARTEX_PLAN):
            return ["pre-flight refused"]
        real = b.call

        def no_task(method, path, body=None, raw=False):
            if method == "POST" and path == "/api/tasks":
                raise KeyboardInterrupt
            return real(method, path, body, raw)

        b.call = no_task
        res = b.run(ARTEX_PLAN)
        if res["state"] != "aborted":
            bad.append(f"an interrupt during create must end aborted: {res['state']}")
        if "server" in res or "stop" in res:
            bad.append(f"no task id existed, so server and stop must be absent: {res.get('server')} {res.get('stop')}")
        if any(p.startswith("/api/tasks/None") for _, p, _, _ in fake.requests):
            bad.append("the adapter posted a control call for task None")
    finally:
        fake.close()
    # A non-interrupt bug in the poll: aborted, reason 'server', not 'ctrl-c'
    fake = FakeArtex(statuses=("running", "running"))
    try:
        b = artex_mod.ArtexBackend(url=fake.url, user="tester", poll_seconds=0.01, sleep=lambda _: None)
        if b.preflight(ARTEX_PLAN):
            return bad + ["pre-flight refused"]
        real = b.call
        task_reads = [0]

        def boom_on_poll(method, path, body=None, raw=False):
            if method == "GET" and path == "/api/tasks/7":
                task_reads[0] += 1
                if task_reads[0] > 1:  # let the gate read-back after setup succeed; the bug is in the poll loop
                    raise _Boom
            return real(method, path, body, raw)

        b.call = boom_on_poll
        res = b.run(ARTEX_PLAN)
        if res["state"] != "aborted":
            bad.append(f"a poll bug must end aborted: {res['state']}")
        if (res.get("stop") or {}).get("reason") != "server":
            bad.append(f"a non-interrupt bug must record reason 'server', not 'ctrl-c': {res.get('stop')}")
        if any("the run was interrupted" in n for n in res.get("notes") or []):  # (#112) a bug is not an interrupt
            bad.append(f"a poll bug must not be noted as interrupted: {res.get('notes')}")
        if not any("stopped by a bug" in n for n in res.get("notes") or []):
            bad.append(f"a poll bug's note must name the cause: {res.get('notes')}")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_strix_stop_child_stops_a_real_process():
    """_stop_child interrupts a running child and waits for it, so a Ctrl-C leaves no Strix process behind."""
    bad = []
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    strix_mod._stop_child(p)
    if p.poll() is None:
        p.kill()
        bad.append("_stop_child left the child running")
    return bad


@test
def pentest_operator_and_approver():
    """The run names the human tester (operator) and an optional approver distinct from them, from the scope or a flag."""
    bad = []
    today = datetime.date.today()
    errs, _ = pentest.validate_scope(pt_scope(operator={"name": ""}), today)
    if not any("operator" in e for e in errs):
        bad.append("an operator with no name is not an error")
    errs, _ = pentest.validate_scope(pt_scope(operator="Tess <t@e>", approver="Tess <t@e>"), today)
    if not any("different person" in e for e in errs):
        bad.append("an approver equal to the operator is not an error")
    errs, _ = pentest.validate_scope(pt_scope(operator="Tess Tester <tess@example.com>", approver="Avery <avery@example.com>"), today)
    if errs:
        bad.append(f"a valid operator and approver give errors: {errs}")
    for text, want in (("Tess Tester <tess@example.com>", ("Tess Tester", "tess@example.com")), ("Tess Tester", ("Tess Tester", "")),
                       ("<tess@example.com>", ("", "tess@example.com")), ("   ", None)):
        p = pentest.parse_person(text)
        got = None if p is None else (p["name"], p["email"])
        if got != want:
            bad.append(f"parse_person({text!r}) is {got}, want {want}")
    with tempfile.TemporaryDirectory() as tmp:  # the scope's operator and approver reach the record; it stays clean
        scope = pt_write_scope(tmp, pt_scope(operator="Tess Tester <tess@example.com>",
                                             approver={"name": "Avery Approver", "email": "avery@example.com"}))
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, env=pt_tools(tmp))
        r = pt_records(runs)[0]
        if r.get("operator") != {"name": "Tess Tester", "email": "tess@example.com", "source": "scope"}:
            bad.append(f"the operator was not copied from the scope: {r.get('operator')}")
        if r.get("approver") != {"name": "Avery Approver", "email": "avery@example.com", "source": "scope"}:
            bad.append(f"the approver was not copied from the scope: {r.get('approver')}")
        if "commit" not in r["scope"]:
            bad.append("the record carries no scope commit field")
        if pentest_check.record_problems(r):
            bad.append(f"a clean run with a distinct operator and approver has gate problems: {pentest_check.record_problems(r)}")
    with tempfile.TemporaryDirectory() as tmp:  # --operator overrides, recorded source flag, and no operator is noted
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--operator", "Flag Person <flag@example.com>",
                "--runs", runs, env=pt_tools(tmp))
        if pt_records(runs)[0].get("operator") != {"name": "Flag Person", "email": "flag@example.com", "source": "flag"}:
            bad.append("--operator did not set the operator with source flag")
    with tempfile.TemporaryDirectory() as tmp:
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, env=pt_tools(tmp))
        if "no operator is named" not in out:
            bad.append("a run with no operator is not noted")
        if pt_records(runs)[0].get("operator") != {"name": "", "email": "", "source": "none"}:
            bad.append("an unnamed operator is not recorded as an empty object")
    with tempfile.TemporaryDirectory() as tmp:  # a bad --approver is refused before any backend runs, no record written
        scope = pt_write_scope(tmp, pt_scope(operator="Tess Tester <tess@example.com>"))
        runs = Path(tmp) / "runs"
        env = pt_tools(tmp)
        code, out = pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--approver", "Tess Tester <tess@example.com>",
                            "--runs", runs, env=env)
        if code != 2 or "different person" not in out:
            bad.append(f"a flag approver equal to the operator must be refused: exit {code}: {out.strip()[:200]}")
        if pt_log(tmp):
            bad.append("a backend tool ran despite the refused approver")
        if runs.exists():
            bad.append("a refused run wrote a record")
    return bad


@test
def pentest_person_gate_rule():
    """The gate checks the operator and approver: an approver is a named person and never the operator."""
    bad = []

    def base(**over):
        r = {"schema": "pentest-run/1", "state": "complete", "scope": {"sha256_start": "a" * 64, "sha256_end": "a" * 64,
             "targets": ["192.0.2.0/24"], "window": {}}, "assets": [], "findings": []}
        r.update(over)
        return r

    def persons(rec):
        return [m for f, m in pentest_check.record_problems(rec) if f in ("operator", "approver")]

    op = {"name": "Tess Tester", "email": "tess@example.com"}
    cases = [
        ("no people", base(), 0),
        ("operator only", base(operator=op), 0),
        ("empty operator", base(operator={"name": "", "email": ""}), 0),
        ("operator not an object", base(operator="Tess"), 1),
        ("approver has no name", base(operator=op, approver={"email": "x@e"}), 1),
        ("approver same name", base(operator=op, approver={"name": "tess tester", "email": "other@e"}), 1),
        ("approver same email", base(operator=op, approver={"name": "Other", "email": "TESS@example.com"}), 1),
        ("approver distinct", base(operator=op, approver={"name": "Avery", "email": "avery@e"}), 0),
    ]
    for name, rec, want in cases:
        got = len(persons(rec))
        if got != want:
            bad.append(f"{name}: {got} person problems, want {want}: {persons(rec)}")
    return bad


@test
def pentest_scope_commit_reads_git():
    """scope_commit records the commit a scope file is at, whether it is tracked, and whether it was modified."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        for args in (["git", "init", "-q", tmp], ["git", "-C", tmp, "config", "user.email", "t@example.com"],
                     ["git", "-C", tmp, "config", "user.name", "Tess"]):
            subprocess.run(args, check=True, capture_output=True)
        f = Path(tmp) / "scope.json"
        f.write_text("{}\n")
        subprocess.run(["git", "-C", tmp, "add", "scope.json"], check=True, capture_output=True)
        subprocess.run(["git", "-C", tmp, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "s"], check=True, capture_output=True)
        head = subprocess.run(["git", "-C", tmp, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        c = pentest.scope_commit(str(f))
        if c["commit"] != head or not c["tracked"] or c["modified"]:
            bad.append(f"a committed scope: {c}, want commit {head}")
        f.write_text("{ }\n")
        if not pentest.scope_commit(str(f))["modified"]:
            bad.append("a modified scope is not flagged modified")
    c = pentest.scope_commit(str(Path(tempfile.gettempdir()) / "no-such-scope-not-in-git.json"))
    if c["commit"] or c["tracked"]:
        bad.append(f"a path outside a git work tree must give an empty commit: {c}")
    return bad


@test
def pentest_assembly_recorded_and_settings_reread():
    """The record keeps the assembly: the goal hash, the live server version and the proof settings as read (even when
    fine); a setting that changed between the pre-flight read and the reread is noted and both readings are kept."""
    bad = []
    old = os.environ.get("ARTEX_PASSWORD")
    os.environ["ARTEX_PASSWORD"] = "pw-canary-123"
    fake = FakeArtex()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, "--backend-version", "0.7.0", scope=pt_scope())
            r = pt_records(runs)[0]
            a = r.get("assembly") or {}
            if not re.fullmatch(r"[0-9a-f]{64}", a.get("goal_sha256", "")):
                bad.append(f"goal hash is not a sha256: {a.get('goal_sha256')}")
            if a.get("server_version") != "0.7.2":  # the fake server's health version, which the egress read-back needs
                bad.append(f"server version: {a.get('server_version')}")
            s = a.get("settings") or {}
            if s.get("traffic_capture") is not True or s.get("agent_traffic_binding") is not True or s.get("context_window_k") != 120:
                bad.append(f"proof settings as read: {s}")
            if "settings_after" in a:
                bad.append("settings did not change, but settings_after is present")
            if pentest_check.record_problems(r):
                bad.append(f"gate problems on a clean assembly: {pentest_check.record_problems(r)}")
    finally:
        fake.close()
    fake = FakeArtex(settings={"traffic_capture": True, "agent_traffic_binding": True},
                     settings_after={"traffic_capture": False, "agent_traffic_binding": True})
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_artex(tmp, fake, scope=pt_scope())
            r = pt_records(runs)[0]
            if not any("changed during the run" in n for n in r["notes"]):
                bad.append(f"a setting that changed during the run is not noted: {r['notes']}")
            if (r.get("assembly") or {}).get("settings_after") != {"traffic_capture": False, "agent_traffic_binding": True}:
                bad.append(f"the reread settings are not kept: {r.get('assembly')}")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("ARTEX_PASSWORD", None)
        else:
            os.environ["ARTEX_PASSWORD"] = old
    return bad


@test
def pentest_trust_expires_on_assembly_change():
    """A validation trusts a later run only when the image digest, the server version and the proof settings still match;
    the goal hash is recorded, not part of the trust key."""
    bad = []
    backend = {"name": "artex", "version": "0.7.0"}
    model = {"route": "local", "name": "m"}
    asm = {"image_digest": "sha256:aa", "server_version": "0.7.0",
           "settings": {"traffic_capture": True, "agent_traffic_binding": True, "context_window_k": 120}}
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "x.validation.json").write_text(json.dumps({"result": "trusted", "backend": backend, "model": model, "assembly": asm}))
        if pentest.trust_of(tmp, backend, model, asm) != "x.validation.json":
            bad.append("a matching assembly is not trusted")
        for changed in ({"server_version": "0.8.0"}, {"image_digest": "sha256:bb"},
                        {"settings": {"traffic_capture": False, "agent_traffic_binding": True, "context_window_k": 120}},
                        {"settings": {"traffic_capture": True, "agent_traffic_binding": True, "context_window_k": 64}}):
            if pentest.trust_of(tmp, backend, model, dict(asm, **changed)) is not None:
                bad.append(f"a changed assembly is still trusted: {changed}")
        # a proof setting that changed during the run (settings_after present) is never trusted, even on a stale match
        if pentest.trust_of(tmp, backend, model, dict(asm, settings_after={"traffic_capture": False, "agent_traffic_binding": True})) is not None:
            bad.append("a run whose settings changed during it is still trusted")
    if pentest.assembly_key(dict(asm, goal_sha256="a" * 64)) != pentest.assembly_key(dict(asm, goal_sha256="b" * 64)):
        bad.append("the goal hash must not be part of the trust key")
    return bad


@test
def pentest_assembly_gate_rule():
    """The gate checks the goal hash is a sha256 and the backend image matches the pin, when an assembly is recorded."""
    bad = []

    def base(**over):
        r = {"schema": "pentest-run/1", "state": "complete", "scope": {"sha256_start": "a" * 64, "sha256_end": "a" * 64,
             "targets": ["192.0.2.0/24"], "window": {}}, "assets": [], "findings": []}
        r.update(over)
        return r

    def asm_hits(rec):
        return [m for f, m in pentest_check.record_problems(rec) if f == "assembly"]

    good = {"goal_sha256": "a" * 64, "image_digest": "sha256:abc", "image_pin": "sha256:abc", "server_version": "0.7.0"}
    cases = [
        ("no assembly", base(), 0),
        ("good assembly", base(assembly=good), 0),
        ("bad goal hash", base(assembly=dict(good, goal_sha256="nope")), 1),
        ("image pin mismatch", base(assembly=dict(good, image_pin="sha256:zzz")), 1),
        ("no pin", base(assembly=dict(good, image_pin="")), 0),
    ]
    for name, rec, want in cases:
        got = len(asm_hits(rec))
        if got != want:
            bad.append(f"{name}: {got} assembly problems, want {want}: {asm_hits(rec)}")
    return bad


@test
def pentest_strix_assembly_and_image_pin():
    """A strix record carries the instruction hash and the sandbox image's registry digest; a pin matched against that
    digest passes, and a pin the registry digests do not include is noted and fails the gate."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:  # no pin: the image digest is recorded, no hit
        code, out, runs = pt_strix(tmp)
        r = pt_records(runs)[0]
        a = r.get("assembly") or {}
        if not re.fullmatch(r"[0-9a-f]{64}", a.get("goal_sha256", "")):
            bad.append(f"strix goal hash is not a sha256: {a.get('goal_sha256')}")
        if not a.get("image_digest", "").startswith("sha256:") or any(f == "assembly" for f, _ in pentest_check.record_problems(r)):
            bad.append(f"strix image digest not recorded, or an unexpected hit: {a}")
    pinned = "ghcr.io/usestrix/strix-sandbox@sha256:" + "ef" * 32
    with tempfile.TemporaryDirectory() as tmp:  # a pin the registry digest matches: no note, no hit
        code, out, runs = pt_strix(tmp, image=pinned)
        r = pt_records(runs)[0]
        if (r.get("assembly") or {}).get("image_digest") != "sha256:" + "ef" * 32:
            bad.append(f"a matched pin should be the recorded image digest: {r.get('assembly')}")
        if any("do not include the pinned" in n for n in r["notes"]) or any(f == "assembly" for f, _ in pentest_check.record_problems(r)):
            bad.append(f"a correctly pinned image must not be flagged: {r['notes']}")
    with tempfile.TemporaryDirectory() as tmp:  # a pin the registry digests do not include: noted and a gate hit
        code, out, runs = pt_strix(tmp, image=pinned, docker_repo_digest="ghcr.io/usestrix/strix-sandbox@sha256:" + "ab" * 32)
        r = pt_records(runs)[0]
        if not any("do not include the pinned" in n for n in r["notes"]):
            bad.append(f"a pin mismatch is not noted: {r['notes']}")
        if not any(f == "assembly" for f, _ in pentest_check.record_problems(r)):
            bad.append("a pin mismatch is not a gate hit")
    return bad


@test
def pentest_handover_and_validation():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        scope = pt_write_scope(tmp, pt_scope())
        runs = Path(tmp) / "runs"
        env = pt_tools(tmp)
        pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, env=env)
        rec_path = next(p for p in runs.glob("*.json") if not p.name.endswith(".validation.json"))
        code, out = pt_main("handover", rec_path, "--json", "--today", datetime.date.today().isoformat())
        data = json.loads(out)
        if code != 0 or len(data["drafts"]) != 1:
            return [f"handover: exit {code}: {out[:300]}"]
        d = data["drafts"][0]
        if d["severity"] != "high" or d["labels"][2] != "P1" or "CVE-2026-0001" not in d["title"] or "host/192.0.2.10:8080" not in d["title"]:
            bad.append(f"draft: {d['title']} {d['labels']}")
        fix_by = datetime.date.fromisoformat(json.loads(rec_path.read_text())["finished"][:10]) + datetime.timedelta(days=30)
        if d["fix_by"] != fix_by.isoformat():
            bad.append(f"fix-by {d['fix_by']}, want {fix_by}")
        if "curl" in d["body"] or "/api/admin" in d["body"]:
            bad.append("the ticket body carries exploit detail from the evidence")
        if data["backend_trusted"]:
            bad.append("an unvalidated backend reported as trusted")
        code, out = pt_main("handover", rec_path, "--existing", _pt_existing(tmp, d["title"]))
        if "tracked:" not in out:
            bad.append("an existing ticket is not seen as tracked")
        code, out = pt_main("validate", rec_path, "--baseline", PT_CASES / "baseline.json")
        v = json.loads(rec_path.with_name(rec_path.name[:-5] + ".validation.json").read_text())
        if code != 1 or v["result"] != "not trusted" or v["found"] != ["CVE-2026-0001 192.0.2.10:8080"] or len(v["missed"]) != 1:
            bad.append(f"validation with a miss: exit {code}: {v}")
        one = Path(tmp) / "baseline-one.json"
        base = json.loads((PT_CASES / "baseline.json").read_text())
        base["findings"] = base["findings"][:1]
        one.write_text(json.dumps(base))
        code, out = pt_main("validate", rec_path, "--baseline", one)
        if code != 0 or "trusted:" not in out:
            bad.append(f"validation that finds the baseline: exit {code}: {out}")
        pt_main("run", scope, "--backend", "tools", "--confirm", "office", "--runs", runs, env=env)
        newest = max(pt_records(runs), key=lambda r: r["started"] + r["run_id"])
        if not any(r["backend"]["trusted"] for r in pt_records(runs)):
            bad.append(f"the next run of the validated backend is not marked trusted: {newest['backend']}")
        rec = json.loads(rec_path.read_text())
        rec["findings"][0]["evidence"] = []
        broken = Path(tmp) / "broken.json"
        broken.write_text(json.dumps(rec))
        code, out = pt_main("handover", broken)
        if code != 1 or "refused" not in out:
            bad.append("handover of a record that fails the gate is not refused")
    return bad


def _pt_existing(tmp, title):
    p = Path(tmp) / "existing.json"
    p.write_text(json.dumps([{"number": 1, "title": title, "state": "OPEN"}]))
    return p


@test
def pentest_skill_text():
    bad = []
    skill = (MODULE / "skills/pentest/SKILL.md").read_text()
    for needle in ("authorised in writing", "experimental", "isolated", "ARTEX code", "security.pentest-runs", "--confirm",
                   "rented", "local"):
        if needle not in skill:
            bad.append(f"SKILL.md does not say {needle!r}")
    if "No ARTEX code, prompt or template is in this repository" not in skill:
        bad.append("SKILL.md must state plainly that no ARTEX code is in the repository")
    for needle in ("No Strix code, prompt or skill is in this repository", "Strix enforces no scope", "Apache-2.0", "--strix-image",
                   "No PentAGI code, prompt or template is in this repository", "PentAGI enforces no scope", "docker_inside",
                   "--pentagi-egress-checked", "EULA.md"):
        if needle not in skill:
            bad.append(f"SKILL.md does not say {needle!r}")
    for name in pentest.BACKENDS:
        if f"(`{name}`)" not in skill:
            bad.append(f"SKILL.md does not describe the {name} backend")
    # The shipped files use only documentation addresses (RFC 5737 and 3849) and loopback for host examples. The private
    # range constants carry a mask, so they are stripped first and not read as a host; any remaining bare IPv4 that is not
    # a documentation address is a leak. This catches a real host address without naming any host here.
    ipv4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
    allowed = ("192.0.2.", "198.51.100.", "203.0.113.")
    for f in list(PENTEST_DIR.glob("*.py")) + [PENTEST_DIR / "SKILL.md"]:
        text = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}\b", "", f.read_text())
        leaked = [a for a in ipv4.findall(text) if a not in ("127.0.0.1", "0.0.0.0") and not a.startswith(allowed)]
        if leaked:
            bad.append(f"{f.name} names a non-documentation address: {sorted(set(leaked))}")
    return bad


@test
def pentest_controls_page_names_real_tests_and_files():
    """pentest-controls.md cites tests and links to files. Each test it names must be defined here and each relative link
    must lead to a file, so a rename cannot leave the page wrong without a failing check."""
    bad = []
    page = (MODULE / "pentest-controls.md").read_text()
    defined = {fn.__name__ for fn in TESTS}
    named = set(re.findall(r"`(pentest_[a-z0-9_]+)`", page))
    if not named:
        bad.append("found no test names on the page")
    bad += [f"the page names a test that does not exist: {n}" for n in sorted(named - defined)]
    links = [t.split("#")[0] for t in re.findall(r"\]\(([^)\s]+)\)", page) if "://" not in t and not t.startswith("#")]
    if not links:
        bad.append("found no relative links on the page")
    bad += [f"the page links to a missing file: {t}" for t in sorted(set(links)) if not (MODULE / t).exists()]
    return bad


strix_mod = load(PENTEST_DIR / "backend_strix.py", "backend_strix_test")

# A fake strix and a fake docker. They read their settings from fake.json beside them, not from the environment, because
# the adapter starts strix with an allowlisted environment; what strix saw is written to the log.
FAKE_STRIX = """#!/usr/bin/env python3
import json, os, signal, sys, time
cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "fake.json")))
args = sys.argv[1:]
if "--version" in args:
    print("strix 1.7.1")
    sys.exit(0)
def val(flag):
    return open(args[args.index(flag) + 1]).read() if flag in args else None
seen = {k: os.environ.get(k) for k in cfg["watch"]}
seen["key_ok"] = os.environ.get("LLM_API_KEY") == cfg["key"]
with open(cfg["log"], "a") as f:
    f.write(json.dumps(["strix", {"argv": args, "env": seen, "cwd_files": os.listdir("."), "config": val("--config"),
                                  "mcp": val("--mcp-config"), "instruction": val("--instruction-file")}]) + "\\n")
run = os.path.join("strix_runs", "office-run")
os.makedirs(run)
def record(status):
    with open(os.path.join(run, "run.json"), "w") as f:
        json.dump({"run_id": "office-run", "status": status,
                   "llm_usage": {"input_tokens": 1000, "output_tokens": 234, "cost": 0.5}}, f)
record("running")
def stop(*_):
    record("interrupted")
    sys.exit(130)
signal.signal(signal.SIGINT, stop)
time.sleep(cfg.get("sleep", 0))
vulns = open(cfg["vulns"]).read() if cfg.get("vulns") else "[]"
open(os.path.join(run, "vulnerabilities.json"), "w").write(vulns)
open(os.path.join(run, "penetration_test_report.md"), "w").write("# Security Penetration Test Report\\n\\nsynthetic\\n")
record(cfg.get("status", "completed"))
print("model key " + str(os.environ.get("LLM_API_KEY")) if cfg.get("print_key") else "scan finished")
sys.exit(cfg["rc"] if "rc" in cfg else 2 if vulns.strip() not in ("", "[]") else 0)
"""

FAKE_DOCKER = """#!/usr/bin/env python3
import json, os, sys, time
cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "fake.json")))
args = sys.argv[1:]
time.sleep(cfg.get("docker_sleep", 0) if args[0] == "info" else 0)
with open(cfg["log"], "a") as f:
    f.write(json.dumps(["docker", args]) + "\\n")
if args[0] == "image":
    ref = args[-1]
    if cfg.get("docker_repo_digest"):
        repo = [cfg["docker_repo_digest"]]
    elif "@sha256:" in ref:
        repo = [ref]
    else:
        repo = ["ghcr.io/usestrix/strix-sandbox@sha256:" + "cd" * 32]
    print("sha256:" + "ab" * 32 + "\\t" + json.dumps(repo))
else:
    print({"info": "27.3.1", "network": "pentest-net", "ps": cfg.get("docker_ps", "")}.get(args[0], ""))
sys.exit({"info": cfg.get("docker_info_rc", 0), "image": cfg.get("docker_image_rc", 0),
          "network": cfg.get("docker_net_rc", 0)}.get(args[0], 0))
"""

STRIX_WATCH = ["STRIX_LLM", "LLM_API_BASE", "STRIX_TELEMETRY", "STRIX_NO_UPDATE_CHECK", "STRIX_RUNTIME_BACKEND", "STRIX_IMAGE",
               "STRIX_RUN_ID", "STRIX_DOCKER_SANDBOX_NETWORK", "TERM", "PERPLEXITY_API_KEY", "EXA_API_KEY", "TRACELOOP_BASE_URL",
               "TRACELOOP_API_KEY", "STRIX_DEDUPE_MODEL", "DEDUPE_LLM_API_BASE", "OPENAI_API_BASE", "STRIX_DOCKER_SANDBOX_DEVICES",
               "POSTMAN_API_KEY", "STRIX_STRAY_SETTING"]
# Set in the caller's environment; none of them may reach strix, and no canary may reach the output or the record.
STRIX_PARENT_ENV = {"LLM_API_KEY": "key-canary-789", "PERPLEXITY_API_KEY": "pplx-canary-1", "EXA_API_KEY": "exa-canary-2",
                    "TRACELOOP_BASE_URL": "https://otel.example.com", "TRACELOOP_API_KEY": "otel-canary-3",
                    "STRIX_DEDUPE_MODEL": "openai/elsewhere", "DEDUPE_LLM_API_BASE": "https://api.example.com/v1",
                    "OPENAI_API_BASE": "https://api.example.com/v1", "STRIX_DOCKER_SANDBOX_DEVICES": "/dev/net/tun",
                    "POSTMAN_API_KEY": "pmak-canary-4", "STRIX_TELEMETRY": "1", "STRIX_STRAY_SETTING": "x"}
STRIX_CANARIES = ("key-canary-789", "pplx-canary-1", "exa-canary-2", "otel-canary-3", "pmak-canary-4")
STRIX_IMAGE = "ghcr.io/usestrix/strix-sandbox:example"


def pt_strix(tmp, *extra, scope=None, targets=("192.0.2.10", "app.example.internal"), model="openai/example-model",
             model_url="http://127.0.0.1:11434/v1", image=STRIX_IMAGE, strix=True, **fake):
    """Run the strix backend against a fake strix and docker on PATH. Returns (exit code, stdout, runs folder)."""
    b = Path(tmp) / "bin"
    b.mkdir(exist_ok=True)
    for name, script, on in (("strix", FAKE_STRIX, strix), ("docker", FAKE_DOCKER, True)):
        if on:
            (b / name).write_text(script)
            (b / name).chmod(0o755)
    cfg = {"log": str(Path(tmp) / "log.jsonl"), "watch": STRIX_WATCH, "key": "key-canary-789",
           "vulns": str(PT_CASES / "strix-vulnerabilities.json")}
    cfg.update(fake)
    (b / "fake.json").write_text(json.dumps(cfg))
    sc = pt_write_scope(tmp, scope or pt_scope_hostname())
    runs = Path(tmp) / "runs"
    env = dict(os.environ, PATH=str(b) + os.pathsep + os.path.dirname(sys.executable), **STRIX_PARENT_ENV)
    for k in ("STRIX_LLM", "LLM_API_BASE", "STRIX_IMAGE", "STRIX_DOCKER_SANDBOX_NETWORK"):
        env.pop(k, None)
    argv = ["run", sc, "--backend", "strix", "--confirm", "office", "--seconds", "600", "--runs", runs]
    for flag, value in (("--strix-model", model), ("--strix-model-url", model_url), ("--strix-image", image)):
        if value:
            argv += [flag, value]
    for t in targets:
        argv += ["--target", t]
    code, out = pt_main(*argv, *extra, env=env)
    return code, out, runs


def pt_strix_calls(tmp, tool):
    return [x[1] for x in pt_log(tmp) if x[0] == tool]


@test
def pentest_strix_run_against_a_fake_cli():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        code, out, runs = pt_strix(tmp)
        recs = pt_records(runs)
        if code != 0 or len(recs) != 1:
            return [f"exit {code}, {len(recs)} records: {out}"]
        r = recs[0]
        head = (r["state"], r["backend"]["name"], r["backend"]["experimental"], r["backend"]["version"], r["model"]["route"],
                r["model"]["name"], r["model"]["host"])
        if head != ("complete", "strix", True, "1.7.1", "local", "openai/example-model", "127.0.0.1"):
            bad.append(f"record head: {head}")
        got = [(f["id"], f["severity"], f["confirmed"], f["target"], f["cve"]) for f in r["findings"]]
        want = [("vuln-0001", "high", True, "https://app.example.internal/api/login", ["CVE-2026-0002"]),
                ("vuln-0002", "medium", False, "192.0.2.10", [])]
        if got != want:
            bad.append(f"findings: {got}")
        if not all(e["source"] == "strix" and e["detail"] for f in r["findings"] for e in f["evidence"]):
            bad.append("a finding's evidence has no source or detail")
        if any("requests.post" in e["detail"] for f in r["findings"] for e in f["evidence"]):
            bad.append("the proof-of-concept script reached the finding's evidence; it belongs in the artifact")
        if pentest_check.record_problems(r):
            bad.append(f"gate problems: {pentest_check.record_problems(r)}")
        if r["budget"].get("tokens_used") != 1234 or r["budget"].get("cost_usd") != 0.5:
            bad.append(f"budget: {r['budget']}")
        if sorted(a["file"].split(".", 1)[1] for a in r["artifacts"]) != ["findings.jsonl", "report.md"]:
            bad.append(f"artifacts: {r['artifacts']}")
        if pt_main("gate", runs)[0] != 0:
            bad.append("the gate fails a clean strix run: an artifact must never be a .json file in the runs folder")
        if not any("enforces no scope" in n for n in r["notes"]) or not any(STRIX_IMAGE in n for n in r["notes"]):
            bad.append(f"notes: {r['notes']}")
        call = (pt_strix_calls(tmp, "strix") or [None])[0]
        if not call:
            return bad + ["strix was not called"]
        argv = call["argv"]
        for flag in ("-n", "--config", "--mcp-config", "--instruction-file"):
            if flag not in argv:
                bad.append(f"strix runs without {flag}")
        if [argv[i + 1] for i, a in enumerate(argv) if a == "--target"] != ["192.0.2.10", "app.example.internal"]:
            bad.append(f"targets: {argv}")
        if json.loads(call["config"]) != {"env": {}} or json.loads(call["mcp"]) != []:
            bad.append(f"settings file {call['config']!r} or MCP list {call['mcp']!r} is not empty")
        if call["cwd_files"]:
            bad.append(f"strix did not start in an empty folder: {call['cwd_files']}")
        ins = call["instruction"]
        if ("Test only these targets: 192.0.2.10, app.example.internal" not in ins or "192.0.2.1" not in ins
                or "Erika Example" not in ins or "quiet" not in ins):
            bad.append(f"instruction: {ins}")
        env = call["env"]
        want_env = {"STRIX_LLM": "openai/example-model", "LLM_API_BASE": "http://127.0.0.1:11434/v1", "STRIX_TELEMETRY": "0",
                    "STRIX_NO_UPDATE_CHECK": "1", "STRIX_RUNTIME_BACKEND": "docker", "STRIX_IMAGE": STRIX_IMAGE,
                    "STRIX_RUN_ID": r["run_id"], "TERM": "dumb"}
        for k, v in want_env.items():
            if env.get(k) != v:
                bad.append(f"strix saw {k}={env.get(k)!r}, want {v!r}")
        leaked = [k for k in STRIX_PARENT_ENV if k not in ("LLM_API_KEY", "STRIX_TELEMETRY") and env.get(k) is not None]
        if leaked:
            bad.append(f"caller settings reached strix: {leaked}")
        if not env.get("key_ok"):
            bad.append("the model server key did not reach strix")
        docker = pt_strix_calls(tmp, "docker")
        if ["info", "--format", "{{.ServerVersion}}"] not in docker or \
                ["image", "inspect", "--format", "{{.Id}}\t{{json .RepoDigests}}", STRIX_IMAGE] not in docker:
            bad.append(f"docker pre-flight: {docker}")
        text = out + json.dumps(r) + "".join(p.read_text() for p in runs.iterdir())
        for canary in STRIX_CANARIES:
            if canary in text:
                bad.append(f"{canary} reached the output or the record")
    return bad


@test
def pentest_strix_refusals():
    bad = []
    rented = pt_scope_hostname(model_hosts=[{"host": "198.51.100.50", "note": "the rented GPU I run the model image on"}])
    cases = [
        ("a network target", dict(targets=()), "not networks", None),
        ("a remote model", dict(model_url="https://api.example.com/v1"), "third party", None),
        ("no model URL, so the provider's API", dict(model_url=None), "third party", None),
        ("a subscription model whatever the URL", dict(model="chatgpt/example"), "third party", None),
        ("the Docker daemon down", dict(docker_info_rc=1), "Docker daemon", None),
        ("the sandbox image not pulled", dict(docker_image_rc=1), "pulls nothing", None),
        ("the host network", dict(), "own network stack", ["--strix-network", "host"]),
        ("a network that does not exist", dict(docker_net_rc=1), "does not exist", ["--strix-network", "pentest-net"]),
        ("strix not on PATH", dict(strix=False), "strix is not on PATH", None),
        ("no sandbox image named", dict(image=None), "--strix-image", None),
    ]
    for label, kw, needle, extra in cases:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_strix(tmp, *(extra or []), **kw)
            if code != 3 or needle not in out:
                bad.append(f"{label}: exit {code}, want 3 with {needle!r}: {out.strip()[:200]}")
            if pt_strix_calls(tmp, "strix"):
                bad.append(f"{label}: strix ran")
            if runs.exists():
                bad.append(f"{label}: a record was written")
    with tempfile.TemporaryDirectory() as tmp:
        code, out, runs = pt_strix(tmp, "--allow-remote-model", model_url="https://api.example.com/v1")
        r = pt_records(runs)
        if code != 0 or not r or (r[0]["model"]["route"], r[0]["model"]["host"]) != ("remote", "api.example.com"):
            bad.append(f"--allow-remote-model must run and record the remote route: exit {code}")
    with tempfile.TemporaryDirectory() as tmp:
        code, out, runs = pt_strix(tmp, scope=rented, model_url="http://198.51.100.50:8000/v1")
        r = pt_records(runs)
        if code != 0 or not r or r[0]["model"]["route"] != "rented" or "rented GPU" not in r[0]["model"]["note"]:
            bad.append(f"a declared GPU host must run as rented without a flag: exit {code}: {out[:200]}")
    return bad


@test
def pentest_strix_timeout_and_unclean_ends():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        code, out, runs = pt_strix(tmp, "--seconds", "1", sleep=20, docker_ps="c0ffee")
        r = pt_records(runs)
        if code != 1 or not r or r[0]["state"] != "timeout" or "interrupted" not in r[0]["state_detail"]:
            bad.append(f"timeout: exit {code}, {[(x['state'], x['state_detail']) for x in r]}")
        elif not any(f"label=strix-run-id={r[0]['run_id']}" in n for n in r[0]["notes"]):
            bad.append(f"a leftover sandbox container is not named: {r[0]['notes']}")
        if pt_main("gate", runs)[0] != 1:
            bad.append("the gate passes a timed-out run")
    for label, kw, want in (("strix failed", dict(status="failed", rc=1, print_key=True, docker_ps="c0ffee"), "'failed'"),
                            ("stopped at a cost or turn limit", dict(status="stopped", rc=0), "cost or turn limit"),
                            ("an unreadable findings file", dict(vulns=str(PT_CASES / "nmap.xml"), rc=2), "could not be read")):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_strix(tmp, **kw)
            r = pt_records(runs)
            if code != 1 or not r or r[0]["state"] != "aborted" or want not in r[0]["state_detail"]:
                bad.append(f"{label}: exit {code}, {[(x['state'], x['state_detail']) for x in r]}")
            if pt_main("gate", runs)[0] != 1:
                bad.append(f"{label}: the gate passes it")
            if label == "strix failed":
                if not r or "[redacted]" not in r[0]["state_detail"]:
                    bad.append(f"the failed run's output tail is not in the record with the key redacted: {r and r[0]['state_detail']}")
                if not r or not any("label=strix-run-id=" in n for n in r[0]["notes"]):
                    bad.append("a leftover sandbox container after a failed run is not named")
                text = out + "".join(p.read_text() for p in runs.iterdir())
                if any(c in text for c in STRIX_CANARIES):
                    bad.append("a key Strix printed reached the record")
    return bad


@test
def pentest_strix_window_holds_the_stop_time():
    """The budget plus the 60 s Strix gets to stop must fit the window, and a slow pre-flight cuts the budget."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        end = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5)
        code, out, runs = pt_strix(tmp, "--seconds", str(5 * 3600 - 30))
        if code != 2 or "plus 60 s for the strix backend to stop" not in out or pt_strix_calls(tmp, "strix"):
            bad.append(f"a budget that leaves no time to stop must be refused before strix runs: exit {code}: {out.strip()[:200]}")
        scope = pt_scope_hostname(window={"start": (end - datetime.timedelta(hours=6)).isoformat(), "end": end.isoformat()})
        now = (end - datetime.timedelta(seconds=100)).isoformat()
        code, out, runs = pt_strix(tmp, "--now", now, "--seconds", "39", scope=scope, docker_sleep=2)
        r = pt_records(runs)
        if code != 0 or "the budget is cut to" not in out or not r or r[0]["budget"]["seconds"] >= 39:
            bad.append(f"a slow pre-flight must cut the budget, and the record must say so: exit {code}: {out.strip()[:200]}")
    return bad


@test
def pentest_strix_keeps_outside_findings_for_the_gate():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        vulns = json.loads((PT_CASES / "strix-vulnerabilities.json").read_text())
        vulns.append(dict(vulns[0], id="vuln-0003", target="https://203.0.113.7", endpoint="https://203.0.113.7/login"))
        vulns.append(dict(vulns[0], id="vuln-0004", target="https://198.51.100.9", endpoint="https://app.example.internal/x"))
        extra = Path(tmp) / "vulns.json"
        extra.write_text(json.dumps(vulns))
        code, out, runs = pt_strix(tmp, vulns=str(extra))
        r = pt_records(runs)
        if code != 1 or not r or not any(f["target"].startswith("https://203.0.113.7") for f in r[0]["findings"]):
            bad.append(f"a finding outside the scope must stay in the record and fail: exit {code}")
        elif not any("outside the requested targets" in n for n in r[0]["notes"]):
            bad.append("the note does not count the finding outside the scope")
        gcode, gout = pt_main("gate", runs)
        if gcode != 1 or "outside the scope: 203.0.113.7" not in gout or "outside the scope: 198.51.100.9" not in gout:
            bad.append(f"gate: a target outside the scope must be recorded even when the endpoint is inside: {gout}")
    f = strix_mod.map_finding({"id": 7, "severity": "Critical", "target": "app.example.internal", "endpoint": "/x",
                               "confidence": "high", "evidence": "", "cve": ["CVE-2026-0003", "not-a-cve"]})
    if f["confirmed"] or f["target"] != "app.example.internal" or f["cve"] != ["CVE-2026-0003"] or f["severity"] != "critical":
        bad.append(f"map_finding: a high-confidence finding without evidence is not confirmed, a path keeps the target: {f}")
    return bad


pentagi_mod = load(PENTEST_DIR / "backend_pentagi.py", "backend_pentagi_test")
PENTAGI_LIST = "?type=init&page=1&pageSize=-1"
PENTAGI_BLOCK = {"assets": [{"address": "192.0.2.10", "ports": [8080]}],
                 "findings": [{"id": "CVE-2026-0001", "title": "Model API answers without authentication", "severity": "High",
                               "target": "http://192.0.2.10:8080/api/tags", "cve": ["CVE-2026-0001"], "confirmed": True,
                               "evidence": ["GET /api/tags returned 200 with the model list, no credentials sent"]},
                              {"id": "weak-tls", "title": "Old TLS version offered", "severity": "low",
                               "target": "app.example.internal:443", "confirmed": False,
                               "evidence": ["the handshake offered TLS 1.0"]}]}


def pentagi_result(block=PENTAGI_BLOCK):
    text = "## Summary\n\nsynthetic write-up\n"
    return text + ("\n```pentest-findings\n" + json.dumps(block) + "\n```\n" if block is not None else "")


class FakePentagi:
    """A local stand-in for a PentAGI server: the REST routes the adapter calls, with answers set per test."""

    def __init__(self, docker_inside=False, flows=None, providers=None, statuses=("running", "waiting"), task_status="finished",
                 result=None, hang=0, put_fails=False, redirect=False):
        import http.server, threading
        self.requests = []
        self.hang, self.put_fails, self.redirect = hang, put_fails, redirect
        self.docker_inside = docker_inside
        self.flows = flows if flows is not None else [{"id": 3, "status": "waiting"}]
        self.providers = providers if providers is not None else [{"name": "local-model", "type": "ollama",
                                                                   "default_model": "example-model", "models": []}]
        self.statuses, self.polls = list(statuses), 0
        self.task_status = task_status
        self.result = result if result is not None else pentagi_result()
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, data, ok=True):
                body = json.dumps({"status": "success", "data": data} if ok else {"status": "error", "code": "x", "msg": data})
                raw = body.encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def handle_one(self, method):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                fake.requests.append((method, self.path, body))
                p = self.path
                if p == "/elsewhere":
                    return self.reply(200, {"version": "x", "docker_inside": False})
                if self.headers.get("Authorization") != "Bearer tok-canary-pentagi":
                    return self.reply(401, "token is invalid", ok=False)
                if p == "/api/v1/settings/" and fake.redirect:
                    self.send_response(302)
                    self.send_header("Location", fake.url + "/elsewhere")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return None
                if p == "/api/v1/settings/":
                    return self.reply(200, {"version": "v2.2.0", "docker_inside": fake.docker_inside, "ask_user": False})
                if p == "/api/v1/flows/" + PENTAGI_LIST:
                    return self.reply(200, {"flows": fake.flows, "total": len(fake.flows)})
                if p == "/api/v1/providers/":
                    return self.reply(200, fake.providers)
                if p == "/api/v1/flows/" and method == "POST":
                    return self.reply(201, {"id": 42, "status": "created", "title": "x"})
                if p == "/api/v1/flows/42" and method == "GET":
                    time.sleep(fake.hang)
                    st = fake.statuses[min(fake.polls, len(fake.statuses) - 1)]
                    fake.polls += 1
                    return self.reply(200, {"id": 42, "status": st})
                if p == "/api/v1/flows/42" and method == "PUT":
                    return self.reply(500, "broken", ok=False) if fake.put_fails else self.reply(200, {"id": 42, "status": "finished"})
                if p == "/api/v1/flows/42/tasks/" + PENTAGI_LIST:
                    return self.reply(200, {"tasks": [{"id": 7, "flow_id": 42, "title": "authorised test", "status": fake.task_status,
                                                       "input": "x", "result": fake.result}], "total": 1})
                return self.reply(404, "no route", ok=False)

            def do_GET(self):
                self.handle_one("GET")

            def do_POST(self):
                self.handle_one("POST")

            def do_PUT(self):
                self.handle_one("PUT")

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def actions(self):
        return [b.get("action") for m, p, b in self.requests if m == "PUT" and p == "/api/v1/flows/42"]


def pt_pentagi(tmp, fake, *extra, scope=None, model_url="http://127.0.0.1:11434", egress=True, token="tok-canary-pentagi"):
    sc = pt_write_scope(tmp, scope or pt_scope_hostname())
    runs = Path(tmp) / "runs"
    env = dict(os.environ, PENTAGI_TOKEN=token)
    argv = ["run", sc, "--backend", "pentagi", "--confirm", "office", "--pentagi-url", fake.url, "--poll-seconds", "0.01",
            "--seconds", "600", "--runs", runs]
    argv += (["--pentagi-model-url", model_url] if model_url else []) + (["--pentagi-egress-checked"] if egress else [])
    code, out = pt_main(*argv, *extra, env=env)
    return code, out, runs


@test
def pentest_pentagi_run_against_a_fake_server():
    bad = []
    fake = FakePentagi()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_pentagi(tmp, fake)
            recs = pt_records(runs)
            if code != 0 or len(recs) != 1:
                return [f"exit {code}: {out}"]
            r = recs[0]
            head = (r["state"], r["backend"]["name"], r["backend"]["experimental"], r["backend"]["version"], r["model"]["route"],
                    r["model"]["name"], r["model"]["provider_type"], r["model"]["url_source"])
            if head != ("complete", "pentagi", True, "v2.2.0", "local", "local-model: example-model", "ollama", "stated by the operator"):
                bad.append(f"record head: {head}")
            got = [(f["id"], f["severity"], f["confirmed"], f["target"]) for f in r["findings"]]
            if got != [("CVE-2026-0001", "high", True, "http://192.0.2.10:8080/api/tags"),
                       ("weak-tls", "low", False, "app.example.internal:443")]:
                bad.append(f"findings: {got}")
            if [(a["address"], [p["port"] for p in a["ports"]]) for a in r["assets"]] != [("192.0.2.10", [8080])]:
                bad.append(f"assets: {r['assets']}")
            if pentest_check.record_problems(r):
                bad.append(f"gate problems: {pentest_check.record_problems(r)}")
            order = [p for m, p, _ in fake.requests][:3]
            if order != ["/api/v1/settings/", "/api/v1/flows/" + PENTAGI_LIST, "/api/v1/providers/"]:
                bad.append(f"pre-flight order: {order}")
            created = [b for m, p, b in fake.requests if m == "POST" and p == "/api/v1/flows/"]
            inp = created[0]["input"] if created else ""
            if (not created or created[0].get("provider") != "local-model" or "192.0.2.0/24" not in inp
                    or "192.0.2.1" not in inp or "```pentest-findings" not in inp or "Erika Example" not in inp):
                bad.append(f"create flow body: {created}")
            if fake.actions() != ["finish"]:
                bad.append(f"the flow must be finished once, and not stopped: {fake.actions()}")
            if not (runs / f"{r['run_id']}.report.md").is_file():
                bad.append("the report is not stored beside the record")
            text = out + json.dumps(r) + "".join(p.read_text() for p in runs.iterdir())
            if "tok-canary-pentagi" in text:
                bad.append("the token reached the output or the record")
    finally:
        fake.close()
    return bad


@test
def pentest_pentagi_refusals():
    bad = []
    cases = [
        ("docker inside", dict(docker_inside=True), {}, "docker_inside"),
        ("egress not checked", {}, dict(egress=False), "--pentagi-egress-checked"),
        ("another flow running", dict(flows=[{"id": 3, "status": "running"}]), {}, "flow 3 is running"),
        ("several providers, none named", dict(providers=[{"name": "a", "type": "custom"}, {"name": "b", "type": "ollama"}]), {},
         "--pentagi-provider"),
        ("a remote model", {}, dict(model_url="https://api.example.com/v1"), "third party"),
        ("no model URL stated", {}, dict(model_url=None), "third party"),
        ("a flow just created", dict(flows=[{"id": 4, "status": "created"}]), {}, "flow 4 is running"),
        ("no provider", dict(providers=[]), {}, "lists no provider"),
        ("a wrong token", {}, dict(token="wrong"), "HTTP 401"),
        ("a redirect, which must not carry the token on", dict(redirect=True), {}, "HTTP 302"),
    ]
    for label, server, client, needle in cases:
        fake = FakePentagi(**server)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                code, out, runs = pt_pentagi(tmp, fake, **client)
                if code != 3 or needle not in out:
                    bad.append(f"{label}: exit {code}, want 3 with {needle!r}: {out.strip()[:200]}")
                if any(m == "POST" for m, _, _ in fake.requests):
                    bad.append(f"{label}: a flow was created")
                if any(p == "/elsewhere" for _, p, _ in fake.requests):
                    bad.append(f"{label}: a redirect was followed")
                if runs.exists():
                    bad.append(f"{label}: a record was written")
        finally:
            fake.close()
    fake = FakePentagi()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_pentagi(tmp, fake, "--pentagi-provider", "nope")
            if code != 3 or "not on the server" not in out:
                bad.append(f"unknown provider: exit {code}: {out.strip()[:200]}")
    finally:
        fake.close()
    b = pentagi_mod.PentagiBackend(pentagi_url="http://pentagi.example.com:8443")
    if not any("https" in m for m in b.available()):
        bad.append("plain http to a server outside the estate must not be ready")
    rented = pt_scope_hostname(model_hosts=[{"host": "198.51.100.50", "note": "the rented GPU I run the model image on"}])
    for label, kw, extra, want in (("--allow-remote-model", dict(model_url="https://api.example.com/v1"), ["--allow-remote-model"], "remote"),
                                   ("a declared GPU host", dict(model_url="http://198.51.100.50:11434", scope=rented), [], "rented")):
        fake = FakePentagi()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                code, out, runs = pt_pentagi(tmp, fake, *extra, **kw)
                r = pt_records(runs)
                if code != 0 or not r or r[0]["model"]["route"] != want:
                    bad.append(f"{label}: exit {code}, want a run with the {want} route: {out.strip()[:200]}")
        finally:
            fake.close()
    return bad


@test
def pentest_pentagi_unclean_ends_and_scope():
    bad = []
    for label, kw, want_state, needle in (
            ("timeout", dict(statuses=("running",)), "timeout", "time budget"),
            ("no findings block", dict(result=pentagi_result(block=None)), "aborted", "could not be read: no pentest-findings block"),
            ("two findings blocks", dict(result=pentagi_result() + pentagi_result(block={"assets": [], "findings": []})),
             "aborted", "2 pentest-findings blocks"),
            ("a task waits for input", dict(task_status="waiting"), "aborted", "waits for a person"),
            ("a failed flow", dict(statuses=("failed",), task_status="failed"), "aborted", "'failed'")):
        fake = FakePentagi(**kw)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                extra = ["--seconds", "1"] if label == "timeout" else []
                code, out, runs = pt_pentagi(tmp, fake, *extra)
                r = pt_records(runs)
                if code != 1 or not r or r[0]["state"] != want_state or needle not in r[0]["state_detail"]:
                    bad.append(f"{label}: exit {code}, {[(x['state'], x['state_detail']) for x in r]}")
                if pt_main("gate", runs)[0] != 1:
                    bad.append(f"{label}: the gate passes it")
                if label == "timeout" and fake.actions() != ["stop", "finish"]:
                    bad.append(f"a timed-out flow must be stopped, then finished: {fake.actions()}")
        finally:
            fake.close()
    block = json.loads(json.dumps(PENTAGI_BLOCK))
    block["assets"].append({"address": "203.0.113.7", "ports": [22]})
    fake = FakePentagi(result=pentagi_result(block))
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_pentagi(tmp, fake)
            gcode, gout = pt_main("gate", runs)
            if code != 1 or gcode != 1 or "asset outside the scope: 203.0.113.7" not in gout:
                bad.append(f"an asset outside the scope must stay in the record and fail the gate: exit {code}: {gout}")
    finally:
        fake.close()
    if pentagi_mod.findings_block(["```pentest-findings\n{not json}\n```"])[0] is not None:
        bad.append("a block that is not JSON must read as no block")
    odd = {"assets": [{"address": "192.0.2.10", "ports": ["\u00b2", 70000, True, "443"]}],
           "findings": [dict(PENTAGI_BLOCK["findings"][0], port="\u00b2"), "not an object"]}
    (assets, findings, dropped, ports), _ = pentagi_mod.findings_block([pentagi_result(odd)])
    if [p["port"] for p in assets[0]["ports"]] != [443] or findings[0]["port"] is not None or dropped != 1 or ports != 3:
        bad.append(f"ports from model text must be ASCII digits from 1 to 65535, and a dropped entry counted: {assets} {findings}")
    fake = FakePentagi(statuses=("running",), hang=20)  # the server stops answering polls
    try:
        with tempfile.TemporaryDirectory() as tmp:
            t0 = time.monotonic()
            code, out, runs = pt_pentagi(tmp, fake, "--seconds", "2")
            took, r = time.monotonic() - t0, pt_records(runs)
            if not r or r[0]["state"] != "timeout" or took > 12 or fake.actions() != ["stop", "finish"]:
                bad.append(f"a silent server must not hold the stop past the deadline: {took:.1f} s, "
                           f"{[x['state'] for x in r]}, {fake.actions()}")
    finally:
        fake.close()
    fake = FakePentagi(statuses=("running",), put_fails=True)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, runs = pt_pentagi(tmp, fake, "--seconds", "1")
            r = pt_records(runs)
            if not r or not any(n.startswith("stop: ") for n in r[0]["notes"]) or not any(n.startswith("finish: ") for n in r[0]["notes"]):
                bad.append(f"a failed stop or finish must be named in the notes: {r and r[0]['notes']}")
    finally:
        fake.close()
    fake = FakePentagi(statuses=("running",))
    old = os.environ.get("PENTAGI_TOKEN")
    os.environ["PENTAGI_TOKEN"] = "tok-canary-pentagi"
    try:
        def stop_now(_):
            raise KeyboardInterrupt
        b = pentagi_mod.PentagiBackend(pentagi_url=fake.url, pentagi_model_url="http://127.0.0.1:11434", pentagi_egress_checked=True,
                                       poll_seconds=0.01, sleep=stop_now)
        plan = {"scope_name": "office", "targets": ["192.0.2.10"], "exclusions": [], "noise": "quiet", "seconds": 60,
                "authorised_by": pt_scope()["authorised_by"], "owner": "Example IT", "model_hosts": [], "run_id": "x"}
        res = b.run(plan) if not b.preflight(plan) else {}
        if res.get("state") != "aborted" or "interrupted" not in res.get("state_detail", "") or fake.actions() != ["stop", "finish"]:
            bad.append(f"an interrupted adapter must stop and finish the flow and return a record: {res.get('state')}, {fake.actions()}")
    finally:
        fake.close()
        if old is None:
            os.environ.pop("PENTAGI_TOKEN", None)
        else:
            os.environ["PENTAGI_TOKEN"] = old
    return bad


@test
def pentest_pentagi_an_interrupt_after_the_flow_is_created_always_names_it():
    """Once the flow is created, no second Ctrl-C (or bug) on the stop, the task-read, or the finish call may escape
    run(). The adapter returns an aborted record that names the server flow, so the run is never lost and no flow is
    left running unnamed (#129, the pattern of the ARTEX adapter). A SystemExit still propagates."""
    bad = []
    old = os.environ.get("PENTAGI_TOKEN")
    os.environ["PENTAGI_TOKEN"] = "tok-canary-pentagi"
    plan = {"scope_name": "office", "targets": ["192.0.2.10"], "exclusions": [], "noise": "quiet", "seconds": 60,
            "authorised_by": pt_scope()["authorised_by"], "owner": "Example IT", "model_hosts": [], "run_id": "x"}

    def ctrl_c(_):
        raise KeyboardInterrupt

    def bug_sleep(_):
        raise RuntimeError("canary-bug-poll")

    try:
        # Each row: the PUT action or GET path the interrupt lands on, the server statuses, the poll sleep, the exception
        # the call raises, and whether run() should propagate it. A poll Ctrl-C comes first where sleep is ctrl_c; a poll
        # bug where sleep is bug_sleep; the "none" rows never match a call, so only the poll sleep raises.
        for where, statuses, sleep, exc, propagates in (
                ("stop", ("running", "running"), ctrl_c, KeyboardInterrupt, False),    # 1st Ctrl-C in poll, 2nd on stop
                ("finish", ("running", "running"), ctrl_c, KeyboardInterrupt, False),  # 1st Ctrl-C in poll, 2nd on finish
                ("none", ("running", "running"), bug_sleep, RuntimeError, False),      # a bug in the poll: stop reason server
                ("stop", ("running",), time.sleep, KeyboardInterrupt, False),          # timeout, then Ctrl-C on stop
                ("tasks", ("running",), time.sleep, KeyboardInterrupt, False),         # timeout, then Ctrl-C on task read
                ("finish", ("finished",), time.sleep, KeyboardInterrupt, False),       # the flow completed, Ctrl-C on finish
                ("stop", ("running",), time.sleep, RuntimeError("canary-bug-7f3a"), False),  # a bug, not a Ctrl-C
                ("finish", ("finished",), time.sleep, SystemExit(2), True)):           # SystemExit propagates
            fake = FakePentagi(statuses=statuses, task_status="finished")
            short = sleep is time.sleep
            try:
                b = pentagi_mod.PentagiBackend(pentagi_url=fake.url, pentagi_model_url="http://127.0.0.1:11434",
                                               pentagi_egress_checked=True, poll_seconds=0.001, sleep=sleep)
                real_call = b.call

                def call(method, path, body=None, *a, _w=where, _e=exc, **k):
                    put = method == "PUT" and isinstance(body, dict) and body.get("action") == _w
                    read = _w == "tasks" and method == "GET" and "/tasks/" in path
                    if put or read:
                        raise _e
                    return real_call(method, path, body, *a, **k)

                b.call = call
                tag = f"{where} {getattr(exc, '__name__', type(exc).__name__)} {statuses}"
                if b.preflight(dict(plan, seconds=0.05 if short else 60)):
                    bad.append(f"{tag}: pre-flight refused")
                    continue
                try:
                    res = b.run(dict(plan, seconds=0.05 if short else 60))
                except SystemExit:
                    if not propagates:
                        bad.append(f"{tag}: run() must not raise SystemExit")
                    continue
                except BaseException as e:  # the bug: an interrupt escapes run() and the flow id is lost
                    bad.append(f"{tag}: run() let {type(e).__name__} escape without a record")
                    continue
                if propagates:
                    bad.append(f"{tag}: run() swallowed a SystemExit")
                    continue
                if res.get("state") != "aborted":
                    bad.append(f"{tag}: an interrupt must end the run aborted: {res.get('state')}")
                if res.get("server") != {"backend": "pentagi", "ref": "42"}:
                    bad.append(f"{tag}: the server flow is not recorded: {res.get('server')}")
                stop_rec = res.get("stop")
                if stop_rec:
                    want = "timeout" if sleep is time.sleep else ("ctrl-c" if sleep is ctrl_c else "server")  # by the poll's own end
                    if stop_rec.get("reason") != want:  # a later Ctrl-C must not re-pin the stop's reason
                        bad.append(f"{tag}: stop reason {stop_rec.get('reason')!r}, want {want!r}")
                    if stop_rec.get("reason") not in pentest_check.STOP_REASONS:  # the gate rejects any other value
                        bad.append(f"{tag}: stop reason {stop_rec.get('reason')!r} is not a gate reason")
                blob = json.dumps(res)
                if "tok-canary-pentagi" in blob or "canary-bug" in blob:  # neither the token nor a bug message reaches the record
                    bad.append(f"{tag}: a canary reached the record")
                if where == "stop" and not propagates:  # the cut stop (Ctrl-C or bug) is recorded, and names the flow to stop by hand
                    stop = res.get("stop") or {}
                    if stop.get("requested") is not False or "42" not in stop.get("outcome", ""):
                        bad.append(f"{tag}: the interrupted stop is not recorded: {stop}")
                    if not any("stop flow 42 on the server now" in n for n in res.get("notes") or []):
                        bad.append(f"{tag}: no note tells the operator to stop the flow: {res.get('notes')}")
                    sd = res.get("state_detail", "")  # the record must not claim a stop that did not reach the server
                    if "the stop was not confirmed" not in sd or "stop flow 42" not in sd or "asked to stop" in sd:
                        bad.append(f"{tag}: state_detail does not reflect the unconfirmed stop: {sd!r}")
                    if fake.actions() != ["finish"]:  # the stop was cut before the server; finish still releases the workers
                        bad.append(f"{tag}: after a cut stop only the finish should reach the server: {fake.actions()}")
            finally:
                fake.close()
    finally:
        if old is None:
            os.environ.pop("PENTAGI_TOKEN", None)
        else:
            os.environ["PENTAGI_TOKEN"] = old
    return bad


@test
def pentest_pentagi_a_bug_or_ctrl_c_building_the_result_still_names_the_flow():
    """After the flow is created, stopped and finished, a bug or a Ctrl-C while the adapter builds the result from the
    flow's own text must not escape run() and lose the flow ref through the shared backstop (#129, the result window)."""
    bad = []
    old = os.environ.get("PENTAGI_TOKEN")
    os.environ["PENTAGI_TOKEN"] = "tok-canary-pentagi"
    plan = {"scope_name": "office", "targets": ["192.0.2.10"], "exclusions": [], "noise": "quiet", "seconds": 60,
            "authorised_by": pt_scope()["authorised_by"], "owner": "Example IT", "model_hosts": [], "run_id": "x"}
    saved = pentagi_mod.findings_block
    try:
        for exc in (RuntimeError("canary-bug-build-9c2"), KeyboardInterrupt()):
            fake = FakePentagi(statuses=("finished",), task_status="finished")
            try:
                def boom(_results, _e=exc):
                    raise _e
                pentagi_mod.findings_block = boom
                b = pentagi_mod.PentagiBackend(pentagi_url=fake.url, pentagi_model_url="http://127.0.0.1:11434",
                                               pentagi_egress_checked=True, poll_seconds=0.001, sleep=time.sleep)
                tag = type(exc).__name__
                try:
                    res = b.run(dict(plan, seconds=0.05))
                except BaseException as e:
                    bad.append(f"{tag}: run() let {type(e).__name__} escape when the result build raised")
                    res = {}
                if res.get("state") != "aborted":
                    bad.append(f"{tag}: a cut result build must end the run aborted: {res.get('state')}")
                if res.get("server") != {"backend": "pentagi", "ref": "42"}:
                    bad.append(f"{tag}: the server flow must still be named: {res.get('server')}")
                if "canary-bug-build" in json.dumps(res):  # a bug's message must never reach the record
                    bad.append(f"{tag}: the bug message reached the record")
                if not any("stop it on the server" in n for n in res.get("notes") or []):
                    bad.append(f"{tag}: a note must point the operator at the server flow: {res.get('notes')}")
            finally:
                pentagi_mod.findings_block = saved
                fake.close()
    finally:
        if old is None:
            os.environ.pop("PENTAGI_TOKEN", None)
        else:
            os.environ["PENTAGI_TOKEN"] = old
    return bad


@test
def pentest_finding_port_does_not_crash():
    """finding_port reads a port from a value or a target string without raising on a long or non-ASCII run, same rule as port_of."""
    bad = []
    cases = [
        # the value branch, including inputs int() would mis-read or raise on
        ({"port": 8080}, 8080), ({"port": "443"}, 443), ({"port": 0}, None), ({"port": 70000}, None), ({"port": "x"}, None),
        ({"port": "٢٣"}, None), ({"port": "9" * 5000}, None), ({"port": True}, None), ({"port": " 443 "}, None),
        ({"port": "4_43"}, None), ({"port": 443.9}, None), ({"port": float("inf")}, None),
        # the target-string branch
        ({"target": "192.0.2.10:8080"}, 8080), ({"target": "http://192.0.2.10:443/x"}, 443),
        ({"target": "192.0.2.10:٢٣"}, None), ({"target": "192.0.2.10:" + "9" * 5000}, None),
        ({"target": "192.0.2.10:70000"}, None), ({"target": "192.0.2.10"}, None), ({"target": "[2001:db8::1]:22"}, 22),
        ({"target": "2001:470::1"}, None),  # a bare IPv6 address is not read as host:port
    ]
    for f, want in cases:
        try:
            got = pentest.finding_port(f)
        except Exception as e:  # a raise is the bug this closes
            bad.append(f"finding_port({f}) raised {type(e).__name__}")
            continue
        if got != want:
            bad.append(f"finding_port({f}) is {got!r}, want {want!r}")
    return bad


# ---------------------------------------------------------------- purple.py and security.purple-loop

PURPLE_DIR = MODULE / "skills/purple"
purple = load(PURPLE_DIR / "purple.py", "purple_skill")
purple_check = load(MODULE / "checks/purple_loop.py", "rule_purple_loop")
PURPLE_FIX = MODULE / "checks/fixtures/security.purple-loop"


class FakeMonitoring:
    """A local Prometheus and Loki: canned alert series per alertname, a log count, retention answers; logs every request."""

    def __init__(self, alerts=None, loki_count=0, prom_retention="90d", loki_retention="744h", redirect=False,
                 window_gone=False, loki_empty=False, loki_config=None):
        import http.server, threading
        fake = self
        self.alerts, self.loki_count, self.requests = (alerts if alerts is not None else {}), loki_count, []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                import urllib.parse as up
                u = up.urlsplit(self.path)
                q = dict(up.parse_qsl(u.query))
                fake.requests.append({"path": u.path, "query": q, "auth": self.headers.get("Authorization"),
                                      "tenant": self.headers.get("X-Scope-OrgID")})
                if redirect:
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.2:9/elsewhere")
                    self.end_headers()
                    return
                if u.path == "/api/v1/status/flags":
                    body = {"status": "success", "data": {"storage.tsdb.retention.time": prom_retention}}
                elif u.path == "/api/v1/query_range":
                    m = re.search(r'alertname="([^"]+)"', q.get("query", ""))
                    series = fake.alerts.get(m.group(1) if m else "", [])
                    body = {"status": "success", "data": {"resultType": "matrix", "result": [
                        {"metric": dict(s, alertname=m.group(1), alertstate="firing"), "values": [[1, "1"]]} for s in series]}}
                elif u.path == "/api/v1/rules":
                    body = {"status": "success", "data": {"groups": [{"name": "g", "rules": [{"name": n} for n in fake.alerts]}]}}
                elif u.path == "/loki/api/v1/series":
                    sel = q.get("match[]", "")
                    body = {"status": "success", "data": [] if ("absent" in sel or loki_empty) else [{"job": "ids"}]}
                elif u.path == "/api/v1/query" and "ALERTS" in q.get("query", ""):
                    m = re.search(r'alertname="([^"]+)"', q.get("query", ""))
                    series = fake.alerts.get(m.group(1) if m else "", [])
                    body = {"status": "success", "data": {"resultType": "vector", "result": [
                        {"metric": dict(s, alertname=m.group(1), alertstate="firing"), "value": [1, "1"]} for s in series]}}
                elif u.path == "/api/v1/query":
                    body = {"status": "success", "data": {"resultType": "vector", "result": [] if window_gone else [{"metric": {}, "value": [1, "3"]}]}}
                elif u.path == "/loki/api/v1/labels":
                    body = {"status": "success", "data": [] if loki_empty else ["job"]}
                elif u.path == "/config":
                    raw = (loki_config if loki_config is not None else
                           f"table_manager:\n  retention_period: 0s\ncompactor:\n  retention_enabled: true\nlimits_config:\n  retention_period: {loki_retention}\n").encode()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                elif u.path == "/loki/api/v1/query":
                    res = [{"metric": {}, "value": [1, str(fake.loki_count)]}] if fake.loki_count else []
                    body = {"status": "success", "data": {"resultType": "vector", "result": res}}
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                raw = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(raw)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def pp_red(run_id="office-tools-20261201T100000Z-cc01", started="2026-12-01T10:00:00Z", finished="2026-12-01T11:00:00Z", scope="office"):
    return {"schema": "pentest-run/1", "run_id": run_id, "backend": {"name": "tools"}, "state": "complete",
            "scope": {"name": scope, "targets": ["192.0.2.0/24"], "exclusions": ["192.0.2.1"]},
            "started": started, "finished": finished,
            "assets": [{"address": "192.0.2.10", "ports": [22]}], "findings": [{"id": "f1", "target": "192.0.2.11:443"}]}


def pp_expect(*exps, **over):
    d = {"schema": "purple-detections/1", "owner": "Blue team", "grace_minutes": 15, "expectations": list(exps)}
    d.update(over)
    return d


def pp_exp(eid, source="prometheus", alertname="ScanSeen", match="target", incident=False, query=None, mn=1):
    sig = {"source": source, "match": match}
    if source == "prometheus":
        sig["alertname"] = alertname
    else:
        sig["query"] = query or '{job="ids"} |~ `$TARGETS`'
        sig["min"] = mn
    e = {"id": eid, "title": f"{eid} title", "attack": ["T1046"], "d3fend": ["D3-NTA"], "sigma": [], "signal": sig, "incident": incident}
    if incident:
        e["incident_services"] = ["web"]
    return e


def pp_main(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = purple.main([str(a) for a in argv])
    return code, buf.getvalue()


def pp_write(tmp, red=None, expect=None, incidents=None):
    t = Path(tmp)
    (t / "runs").mkdir(exist_ok=True)
    red = red or pp_red()
    rp = t / "runs" / f"{red['run_id']}.json"
    rp.write_text(json.dumps(red, indent=1) + "\n")
    ep = t / "detections.json"
    ep.write_text(json.dumps(expect or pp_expect(pp_exp("scan-seen")), indent=1))
    ip = None
    if incidents is not None:
        ip = t / "incidents.json"
        ip.write_text(json.dumps({"incidents": incidents}))
    return rp, ep, ip


@test
def purple_check_expectations():
    bad = []
    code, out = pp_main("check", MODULE / "templates/security/pentest/detections.json")
    if code != 2 or "placeholders" not in out:
        bad.append(f"the template is not refused for its placeholders: {code} {out!r}")
    good = pp_expect(pp_exp("scan-seen"), pp_exp("logs", source="loki"), pp_exp("any-alert", match="any"))
    if purple.expect_problems(good):
        bad.append(f"a valid file has problems: {purple.expect_problems(good)}")
    cases = [
        (dict(good, schema="x"), "schema is not"),
        (dict(good, owner=""), "owner is missing"),
        (dict(good, grace_minutes=500), "grace_minutes"),
        (dict(good, expectations=[]), "non-empty list"),
        (pp_expect(pp_exp("a"), pp_exp("a")), "appears twice"),
        (pp_expect(dict(pp_exp("a"), attack=["1046"])), "ATT&CK"),
        (pp_expect(dict(pp_exp("a"), d3fend=["NTA"])), "D3FEND"),
        (pp_expect(dict(pp_exp("a"), sigma=["not-a-uuid"])), "Sigma"),
        (pp_expect(dict(pp_exp("a"), signal={"source": "splunk"})), "signal source"),
        (pp_expect(dict(pp_exp("a"), signal={"source": "prometheus", "alertname": "bad name"})), "needs an alertname"),
        (pp_expect(pp_exp("a", source="loki", query='{job="ids"} |= "x"')), "needs $TARGETS"),
        (pp_expect(pp_exp("a", source="loki", query="ids")), "stream selector"),
        (pp_expect(pp_exp("a", source="loki", mn=0)), "min must be"),
        (pp_expect(dict(pp_exp("a"), incident="yes")), "true or false"),
        (pp_expect(dict(pp_exp("A b"))), "lowercase"),
        (pp_expect(dict(pp_exp("a"), incident=True)), "needs incident_services"),
        (pp_expect(pp_exp("a", source="loki", query='{job="ids"} |~ "$TARGETS"')), "inside a backtick string"),
        (pp_expect(dict(pp_exp("a", incident=True), incident_services=[])), "needs incident_services"),
    ]
    for doc, want in cases:
        got = purple.expect_problems(doc)
        if not any(want in g for g in got):
            bad.append(f"no problem with {want!r}: {got}")
    return bad


@test
def purple_review_verdicts_and_evidence():
    bad = []
    mon = FakeMonitoring(alerts={"ScanSeen": [{"instance": "192.0.2.10:9100"}], "OtherHost": [{"instance": "198.51.100.7:9100"}],
                                 "Excluded": [{"instance": "192.0.2.1:9100"}], "AnyAlert": [{"instance": "198.51.100.7"}]}, loki_count=3)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            exps = pp_expect(pp_exp("scan-seen"), pp_exp("other-host", alertname="OtherHost"), pp_exp("excluded", alertname="Excluded"),
                             pp_exp("any-alert", alertname="AnyAlert", match="any"), pp_exp("quiet", alertname="Quiet"),
                             pp_exp("exploit-logged", source="loki", incident=True))
            inc = [{"id": "2026-12-01-scan-noticed", "started": "2026-12-01T10:40Z", "services": ["web"]},
                   {"id": "2026-11-01-old", "started": "2026-11-01", "services": ["web"]}]
            rp, ep, ip = pp_write(tmp, expect=exps, incidents=inc)
            auth = Path(tmp) / "auth"
            auth.write_text("reader:s3cret-canary-pw\n")
            out_dir = Path(tmp) / "blue"
            code, out = pp_main("review", rp, "--expect", ep, "--prometheus", mon.url, "--loki", mon.url, "--incidents", ip,
                                "--auth-file", auth, "--loki-tenant", "team-a", "--out", out_dir, "--now", "2026-12-02T00:00:00Z")
            if code != 1:
                bad.append(f"review with gaps exits {code}, want 1")
            if "s3cret-canary-pw" in out:
                bad.append("the password appears in the output")
            blue = json.loads((out_dir / "office-tools-20261201T100000Z-cc01.blue.json").read_text())
            if "s3cret-canary-pw" in json.dumps(blue):
                bad.append("the password appears in the blue record")
            v = {r["id"]: r["verdict"] for r in blue["results"]}
            want = {"scan-seen": "detected", "other-host": "missed", "excluded": "missed", "any-alert": "detected", "quiet": "missed",
                    "exploit-logged": "answered"}
            if v != want:
                bad.append(f"verdicts {v}, want {want}")
            hosts = {r["id"]: r["hosts"] for r in blue["results"]}
            if hosts["scan-seen"] != ["192.0.2.10"]:
                bad.append(f"matched hosts {hosts['scan-seen']}")
            gaps = sorted((g["id"], g["kind"], g["since_run"]) for g in blue["gaps"])
            rid = "office-tools-20261201T100000Z-cc01"
            if gaps != [("excluded", "detection", rid), ("other-host", "detection", rid), ("quiet", "detection", rid)]:
                bad.append(f"gaps {gaps}")
            if blue["red"]["sha256"] != hashlib.sha256(rp.read_bytes()).hexdigest():
                bad.append("the red sha256 is not the run record's")
            if blue["incidents"]["in_window"] != 1:
                bad.append(f"incidents in window {blue['incidents']['in_window']}, want 1")
            for r in blue["results"]:
                for e in r["evidence"]:
                    p = out_dir / e["file"]
                    if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != e["sha256"]:
                        bad.append(f"evidence {e['file']} missing or its sha256 differs")
            loki = [r for r in mon.requests if r["path"] == "/loki/api/v1/query"]
            hosts_re = purple.targets_regex(["192.0.2.10", "192.0.2.11"])
            if not loki or hosts_re not in loki[0]["query"]["query"] or "[4500s]" not in loki[0]["query"]["query"]:
                bad.append(f"the loki query lacks the run's hosts or its window: {loki[:1]}")
            prom = [r for r in mon.requests if r["path"] == "/api/v1/query" and "ALERTS" in r["query"].get("query", "")]
            if (not prom or prom[0]["query"]["time"] != str(int(datetime.datetime(2026, 12, 1, 11, 15, tzinfo=datetime.timezone.utc).timestamp()))
                    or "max_over_time(" not in prom[0]["query"]["query"] or "[4500s]" not in prom[0]["query"]["query"]):
                bad.append(f"the alert query does not cover start to finish plus the grace: {prom[:1]}")
            if not all(r["auth"] and r["auth"].startswith("Basic ") for r in mon.requests):
                bad.append("a request went without the credential")
            inc_files = [e["file"] for r in blue["results"] if r["id"] == "exploit-logged" for e in r["evidence"]
                         if json.loads((out_dir / e["file"]).read_text())["kind"] == "incidents"]
            kept = json.loads(json.loads((out_dir / inc_files[0]).read_text())["answer"]) if inc_files else {}
            if kept != {"in_window": [{"id": "2026-12-01-scan-noticed", "services": ["web"]}]}:
                bad.append(f"the incidents evidence is not the in-window ids and services only: {kept}")
            if [r["incidents"] for r in blue["results"] if r["id"] == "exploit-logged"] != [["2026-12-01-scan-noticed"]]:
                bad.append("the answered result does not name the matching incident")
            tenants = {r["path"]: r["tenant"] for r in mon.requests}
            if tenants.get("/loki/api/v1/query") != "team-a" or tenants.get("/loki/api/v1/series") != "team-a" or tenants.get("/api/v1/query_range"):
                bad.append(f"the tenant header goes to the wrong source: {tenants}")
            res = purple_check.blue_problems(blue)
            if res:
                bad.append(f"the review's own record has problems: {res}")
            # the review passes the gate's structure rules; only its gaps are hits
            gate_root = Path(tmp) / "repo"
            (gate_root / "security/pentest/runs").mkdir(parents=True)
            shutil.copy(rp, gate_root / "security/pentest/runs" / rp.name)
            shutil.copytree(out_dir, gate_root / "security/pentest/blue")
            code, out = pp_main("gate", gate_root)
            hits = [l for l in out.splitlines() if ".blue.json:" in l]
            if code != 1 or len(hits) != 3 or not all("detection gap" in h for h in hits):
                bad.append(f"the gate does not report exactly the three gaps: {out}")
    finally:
        mon.close()
    return bad


@test
def purple_review_response_and_blind():
    bad = []
    mon = FakeMonitoring(alerts={"ScanSeen": [{"instance": "192.0.2.10:9100"}]}, loki_count=1)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            exps = pp_expect(pp_exp("paged", incident=True), pp_exp("logs", source="loki"))
            rp, ep, ip = pp_write(tmp, expect=exps, incidents=[{"id": "2026-11-01-old", "started": "2026-11-01", "services": ["web"]},
                                                             {"id": "2026-12-01-mail-down", "started": "2026-12-01T10:30Z", "services": ["mail"]}])
            code, out = pp_main("review", rp, "--expect", ep, "--prometheus", mon.url, "--incidents", ip, "--out", Path(tmp) / "b",
                                "--now", "2026-12-02T00:00:00Z")
            blue = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())
            v = {r["id"]: (r["verdict"], r["reason"]) for r in blue["results"]}
            if v["paged"][0] != "unanswered" or "no incident for web" not in v["paged"][1]:
                bad.append(f"a detection with only an unrelated incident in the window is {v['paged']}")
            if v["logs"][0] != "blind" or "no loki address" not in v["logs"][1]:
                bad.append(f"an expectation on a source not given is {v['logs']}")
            kinds = sorted((g["id"], g["kind"]) for g in blue["gaps"])
            if kinds != [("logs", "blind"), ("paged", "response")]:
                bad.append(f"gap kinds {kinds}")
        with tempfile.TemporaryDirectory() as tmp:
            rp, ep, _ = pp_write(tmp, expect=pp_expect(pp_exp("paged", incident=True)))
            code, out = pp_main("review", rp, "--expect", ep, "--prometheus", mon.url, "--out", Path(tmp) / "b", "--now", "2026-12-02T00:00:00Z")
            blue = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())
            r = blue["results"][0]
            if r["verdict"] != "blind" or "incident records" not in r["reason"]:
                bad.append(f"an incident expectation with no incident records is {r['verdict']}: {r['reason']}")
        with tempfile.TemporaryDirectory() as tmp:  # the window lies beyond the retention: blind, never missed
            seen_before = len(mon.requests)
            rp, ep, _ = pp_write(tmp)
            code, out = pp_main("review", rp, "--expect", ep, "--prometheus", mon.url, "--out", Path(tmp) / "b", "--now", "2027-04-01T00:00:00Z")
            blue = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())
            r = blue["results"][0]
            if r["verdict"] != "blind" or "retention of 90 days" not in r["reason"]:
                bad.append(f"a window older than the retention is {r['verdict']}: {r['reason']}")
            if any("ALERTS" in q["query"].get("query", "") for q in mon.requests[seen_before:]):
                bad.append("a window beyond the retention was still queried")
        with tempfile.TemporaryDirectory() as tmp:  # an unreachable source is blind
            import socket
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
            s.close()
            rp, ep, _ = pp_write(tmp)
            code, out = pp_main("review", rp, "--expect", ep, "--prometheus", f"http://127.0.0.1:{port}", "--out", Path(tmp) / "b",
                                "--now", "2026-12-02T00:00:00Z")
            blue = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())
            r = blue["results"][0]
            if code != 1 or r["verdict"] != "blind" or "did not answer" not in r["reason"]:
                bad.append(f"an unreachable source is {r['verdict']}: {r['reason']} (exit {code})")
        with tempfile.TemporaryDirectory() as tmp:  # a loki expectation on targets, with only networks and no asset
            red = pp_red()
            red["assets"], red["findings"] = [], []
            rp, ep, _ = pp_write(tmp, red=red, expect=pp_expect(pp_exp("logs", source="loki")))
            code, out = pp_main("review", rp, "--expect", ep, "--loki", mon.url, "--out", Path(tmp) / "b", "--now", "2026-12-02T00:00:00Z")
            blue = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())
            if blue["results"][0]["verdict"] != "blind":
                bad.append("a loki target expectation with no literal host is not blind")
        red = pp_red()  # text a target put into an asset field never reaches the log query
        red["assets"] = [{"address": "192.0.2.12`} or {job=~\".+\"} |= `"}, {"address": "192.0.2.13"}]
        if purple.run_hosts(red) != ["192.0.2.11", "192.0.2.13"]:
            bad.append(f"run_hosts lets odd text through: {purple.run_hosts(red)}")
        with tempfile.TemporaryDirectory() as tmp:  # an absent log stream is blind; an alert with no rule is a missed detection
            exps = pp_expect(pp_exp("no-stream", source="loki", query='{job="absent"} |~ `$TARGETS`'), pp_exp("no-rule", alertname="NoSuchRule"))
            rp, ep, _ = pp_write(tmp, expect=exps)
            code, out = pp_main("review", rp, "--expect", ep, "--loki", mon.url, "--prometheus", mon.url, "--out", Path(tmp) / "b",
                                "--now", "2026-12-02T00:00:00Z")
            blue = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())
            v = {r["id"]: (r["verdict"], r["reason"]) for r in blue["results"]}
            if v["no-stream"][0] != "blind" or "never reached loki" not in v["no-stream"][1]:
                bad.append(f"an absent log stream is {v['no-stream']}")
            if v["no-rule"][0] != "missed" or "no alert rule named NoSuchRule" not in v["no-rule"][1]:
                bad.append(f"an alert with no rule is {v['no-rule']}")
            rule_ev = [e["file"] for r in blue["results"] if r["id"] == "no-rule" for e in r["evidence"]]
            if not any(json.loads((Path(tmp) / "b" / f).read_text())["kind"] == "prometheus-rules" for f in rule_ev):
                bad.append("the no-rule reason has no rules answer as evidence")
        gone = FakeMonitoring(window_gone=True, loki_empty=True)
        try:
            with tempfile.TemporaryDirectory() as tmp:  # samples gone at the window start: blind, never missed
                exps = pp_expect(pp_exp("scan-seen"), pp_exp("logs", source="loki"))
                rp, ep, _ = pp_write(tmp, expect=exps)
                code, out = pp_main("review", rp, "--expect", ep, "--prometheus", gone.url, "--loki", gone.url, "--out", Path(tmp) / "b",
                                    "--now", "2026-12-02T00:00:00Z")
                blue = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())
                v = {r["id"]: (r["verdict"], r["reason"]) for r in blue["results"]}
                if v["scan-seen"][0] != "blind" or "retention dropped the window" not in v["scan-seen"][1]:
                    bad.append(f"an alert window with no samples left is {v['scan-seen']}")
                if v["logs"][0] != "blind" or "no log stream at all" not in v["logs"][1]:
                    bad.append(f"a loki window with no streams at all is {v['logs']}")
        finally:
            gone.close()
        # the Loki retention comes from limits_config, and only when the compactor applies it
        for cfg, want in (("table_manager:\n  retention_period: 0s\ncompactor:\n  retention_enabled: true\nlimits_config:\n  retention_period: 744h\n", 744 * 3600),
                          ("compactor:\n  retention_enabled: false\nlimits_config:\n  retention_period: 744h\n", None),
                          ("limits_config:\n  retention_period: 744h\n", None)):
            m2 = FakeMonitoring(loki_config=cfg)
            try:
                got = purple.loki_retention(purple.Source(m2.url))
            finally:
                m2.close()
            if got != want:
                bad.append(f"loki retention from {cfg!r} is {got}, want {want}")
        with tempfile.TemporaryDirectory() as tmp:  # incident records without a list are blind; a date alone on the run day does not count
            rp, ep, ip = pp_write(tmp, expect=pp_expect(pp_exp("paged", incident=True)))
            ip = Path(tmp) / "inc.json"
            ip.write_text(json.dumps({"incidents": {"a": 1}}))
            code, out = pp_main("review", rp, "--expect", ep, "--prometheus", mon.url, "--incidents", ip, "--out", Path(tmp) / "b",
                                "--now", "2026-12-02T00:00:00Z")
            r = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())["results"][0]
            if r["verdict"] != "blind" or "no incidents list" not in r["reason"]:
                bad.append(f"incident records without a list give {r['verdict']}: {r['reason']}")
            ip.write_text(json.dumps({"incidents": [{"id": "2026-12-01-same-day", "started": "2026-12-01", "services": ["web"]}]}))
            shutil.rmtree(Path(tmp) / "b")
            code, out = pp_main("review", rp, "--expect", ep, "--prometheus", mon.url, "--incidents", ip, "--out", Path(tmp) / "b",
                                "--now", "2026-12-02T00:00:00Z")
            r = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())["results"][0]
            if r["verdict"] != "unanswered":
                bad.append(f"a date-only incident on the run day answers the run: {r['verdict']}")
    finally:
        mon.close()
    return bad


@test
def purple_review_refusals():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        rp, ep, _ = pp_write(tmp)
        code, out = pp_main("review", rp, "--expect", ep, "--out", Path(tmp) / "b", "--now", "2026-12-01T11:10:00Z")
        if code != 2 or "wait until 2026-12-01T11:15:00Z" not in out:
            bad.append(f"a review inside the grace is not refused: {code} {out!r}")
        code, out = pp_main("review", rp, "--expect", MODULE / "templates/security/pentest/detections.json", "--out", Path(tmp) / "b",
                            "--now", "2026-12-02T00:00:00Z")
        if code != 2 or "detections file is invalid" not in out:
            bad.append(f"the unfilled template is not refused: {code}")
        notrun = Path(tmp) / "x.json"
        notrun.write_text(json.dumps({"schema": "pentest-scope/1"}))
        code, out = pp_main("review", notrun, "--expect", ep, "--now", "2026-12-02T00:00:00Z")
        if code != 2 or "not a pentest-run/1 record" not in out:
            bad.append(f"a file that is no run record is not refused: {code}")
        auth = Path(tmp) / "auth"
        auth.write_text("no-colon-canary\n")
        code, out = pp_main("review", rp, "--expect", ep, "--auth-file", auth, "--now", "2026-12-02T00:00:00Z")
        if code != 2 or "no-colon-canary" in out:
            bad.append(f"a malformed auth file is not refused, or its content is printed: {code} {out!r}")
        rp3, _, _ = pp_write(tmp, red=pp_red(run_id="x"))
        bad_id = pp_red(run_id="../../escape")
        rp3.write_text(json.dumps(bad_id))
        code, out = pp_main("review", rp3, "--expect", ep, "--out", Path(tmp) / "b", "--now", "2026-12-02T00:00:00Z")
        if code != 2 or "run id" not in out or (Path(tmp).parent / "escape.blue.json").exists():
            bad.append(f"a run id with a path in it is not refused: {code} {out!r}")
        red = pp_red()
        red["state"] = "timeout"
        rp2, _, _ = pp_write(tmp, red=dict(red, run_id="office-tools-20261201T100000Z-cc02"))
        code, out = pp_main("review", rp2, "--expect", ep, "--out", Path(tmp) / "b", "--now", "2026-12-02T00:00:00Z")
        if code != 2 or "review only a complete run" not in out:
            bad.append(f"a timed-out run is not refused: {code} {out!r}")
        auth.write_text("reader:plain-canary\n")
        code, out = pp_main("review", rp, "--expect", ep, "--prometheus", "http://192.0.2.50:9090", "--auth-file", auth,
                            "--out", Path(tmp) / "b", "--now", "2026-12-02T00:00:00Z")
        if code != 2 or "plain HTTP" not in out or "plain-canary" in out:
            bad.append(f"a credential over plain HTTP to another host is not refused: {code} {out!r}")
        code, out = pp_main("review", rp, "--expect", ep, "--grace", "-30", "--now", "2026-12-02T00:00:00Z")
        if code != 2 or "--grace" not in out:
            bad.append(f"a negative --grace is not refused: {code} {out!r}")
        code, out = pp_main("review", rp, "--expect", ep, "--now", "not-a-time")
        if code != 2 or "--now" not in out:
            bad.append(f"a bad --now is not refused: {code} {out!r}")
        if (Path(tmp) / "b").exists() and list((Path(tmp) / "b").glob("*.blue.json")):
            bad.append("a refused review wrote a blue record")
    return bad


@test
def purple_redirect_refused():
    bad = []
    mon = FakeMonitoring(redirect=True)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            rp, ep, _ = pp_write(tmp)
            auth = Path(tmp) / "auth"
            auth.write_text("reader:redirect-canary\n")
            code, out = pp_main("review", rp, "--expect", ep, "--prometheus", mon.url, "--auth-file", auth, "--out", Path(tmp) / "b",
                                "--now", "2026-12-02T00:00:00Z")
            blue = json.loads(next((Path(tmp) / "b").glob("*.blue.json")).read_text())
            if blue["results"][0]["verdict"] != "blind":
                bad.append(f"a redirecting source gives {blue['results'][0]['verdict']}, want blind")
            if "redirect-canary" in out:
                bad.append("the password appears in the output")
    finally:
        mon.close()
    return bad


@test
def purple_gap_stays_open_until_a_later_review_passes():
    bad = []
    alerts = {}
    mon = FakeMonitoring(alerts=alerts)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            runs, blue = repo / "security/pentest/runs", repo / "security/pentest/blue"
            runs.mkdir(parents=True)
            ep = repo / "detections.json"
            ep.write_text(json.dumps(pp_expect(pp_exp("scan-seen"))))
            ids = []
            for day, seen in ((1, False), (8, False), (15, True)):
                rid = f"office-tools-202612{day:02d}T100000Z-dd{day:02d}"
                ids.append(rid)
                rp = runs / f"{rid}.json"
                rp.write_text(json.dumps(pp_red(rid, f"2026-12-{day:02d}T10:00:00Z", f"2026-12-{day:02d}T11:00:00Z"), indent=1) + "\n")
                alerts.clear()
                if seen:
                    alerts["ScanSeen"] = [{"instance": "192.0.2.10:9100"}]
                code, out = pp_main("review", rp, "--expect", ep, "--prometheus", mon.url, "--out", blue, "--now", f"2026-12-{day:02d}T23:00:00Z")
                doc = json.loads((blue / f"{rid}.blue.json").read_text())
                if day == 8:
                    if [g["since_run"] for g in doc["gaps"]] != [ids[0]]:
                        bad.append(f"the second review does not carry the gap's first run: {doc['gaps']}")
                    code, out = pp_main("gaps", blue)
                    if f"office: scan-seen (detection) since {ids[0]}" not in out or "ATT&CK T1046" not in out:
                        bad.append(f"gaps does not list the open gap: {out!r}")
                    code, out = pp_main("gate", repo)
                    if code != 1 or f"open since {ids[0]}" not in out:
                        bad.append(f"the gate does not hold the gap open: {out!r}")
                if day == 8:  # a second review of the same run is refused, even when the alert fires now
                    alerts["ScanSeen"] = [{"instance": "192.0.2.10:9100"}]
                    code2, out2 = pp_main("review", rp, "--expect", ep, "--prometheus", mon.url, "--out", blue, "--now", "2026-12-08T23:30:00Z")
                    if code2 != 2 or "reviewed once" not in out2:
                        bad.append(f"a second review of one run is not refused: {code2} {out2!r}")
                    if json.loads((blue / f"{rid}.blue.json").read_text())["gaps"] != doc["gaps"]:
                        bad.append("a refused second review changed the first one")
                    alerts.clear()
                if day == 15:
                    if doc["gaps"] or code != 0:
                        bad.append(f"a passing review still lists gaps (exit {code})")
            code, out = pp_main("gate", repo)
            if code != 0:
                bad.append(f"the gate fails after a passing review: {out!r}")
            code, out = pp_main("gaps", blue, "--json")
            if json.loads(out) != []:
                bad.append(f"gaps still lists something: {out}")
        with tempfile.TemporaryDirectory() as tmp:  # a gap that changes kind keeps its age
            runs, blue = Path(tmp) / "runs", Path(tmp) / "blue"
            runs.mkdir()
            ep = Path(tmp) / "detections.json"
            ep.write_text(json.dumps(pp_expect(pp_exp("scan-seen"))))
            ids = []
            for day, src in ((1, []), (8, ["--prometheus", mon.url])):
                rid = f"office-tools-202612{day:02d}T100000Z-ee{day:02d}"
                ids.append(rid)
                rp = runs / f"{rid}.json"
                rp.write_text(json.dumps(pp_red(rid, f"2026-12-{day:02d}T10:00:00Z", f"2026-12-{day:02d}T11:00:00Z")))
                alerts.clear()
                pp_main("review", rp, "--expect", ep, *src, "--out", blue, "--now", f"2026-12-{day:02d}T23:00:00Z")
            doc = json.loads((blue / f"{ids[1]}.blue.json").read_text())
            if [(g["kind"], g["since_run"]) for g in doc["gaps"]] != [("detection", ids[0])]:
                bad.append(f"a gap that moved from blind to detection lost its age: {doc['gaps']}")
    finally:
        mon.close()
    return bad


@test
def purple_loop_fixture_hits():
    bad = []
    res = purple_check.check(purple._Ctx(PURPLE_FIX / "pass", dict(purple_check.DEFAULTS)))
    if res["result"] != "pass" or res["hits"]:
        bad.append(f"the pass fixture gives {res['result']}: {res['hits']}")
    res = purple_check.check(purple._Ctx(PURPLE_FIX / "fail", dict(purple_check.DEFAULTS)))
    snippets = [h["file"].rsplit("/", 1)[-1] + ": " + h["snippet"] for h in res["hits"]]
    wants = [
        "broken.blue.json: not valid JSON",
        "dmz-tools-20261130T100000Z-bb04.blue.json: no run record for dmz-tools-20261130T100000Z-bb04: not counted in the loop",
        "dmz-tools-20261203T100000Z-bb03.blue.json: run record of dmz-tools-20261203T100000Z-bb03 changed after the review",
        "edge-tools-20261209T100000Z-bb09.blue.json: the review names scope office, its run record edge",
        "files-tools-20261211T100000Z-bb11.blue.json: expectation scan-seen: detected with no evidence",
        "mail-tools-20261210T100000Z-bb10.blue.json: the review's window start differs from the start of run mail-tools-20261210T100000Z-bb10",
        "ops-tools-20261204T100000Z-bb05.blue.json: expectation exploit-answered: unknown verdict maybe",
        "ops-tools-20261204T100000Z-bb05.blue.json: expectation scan-seen is a detection gap the gap list leaves out",
        "print-tools-20261212T100000Z-bb12.blue.json: expectation scan-seen: evidence print-tools-20261212T100000Z-bb12.blue.q1.json changed after the review",
        "print-tools-20261212T100000Z-bb12.blue.json: expectation exploit-answered: evidence print-tools-20261212T100000Z-bb12.blue.q2.json is not next to the review",
        "print-tools-20261212T100000Z-bb12.blue.json: expectation scan-seen: detected, but no evidence file shows the signal",
        "print-tools-20261212T100000Z-bb12.blue.json: expectation exploit-answered: detected, but no evidence file shows the signal",
        "vpn-tools-20261213T100000Z-bb13.blue.json: expectation scan-seen: detected, but no evidence file shows the signal",
        "lan-tools-20261214T100000Z-bb14.blue.json: expectation scan-seen: detected on target, but the result names no host of the run",
        "logs-tools-20261215T100000Z-bb15.blue.json: expectation exploit-logged: detected with a count below its minimum",
        "web-tools-20261207T100000Z-bb08.blue.json: review of a run that ended timeout: not counted in the loop",
        "lab-tools-20261202T100000Z-bb02.json: newest complete run of scope lab has no blue review",
        "office-tools-20261201T100000Z-bb01.blue.json: scope office: detection gap scan-seen open since office-tools-20261201T100000Z-bb01",
        "web-tools-20261206T100000Z-bb07.blue.json: scope web: detection gap scan-seen open since web-tools-20261205T100000Z-bb06: its expectation left the detections file, and no review passed it",
    ]
    if len(snippets) != len(wants):
        bad.append(f"{len(snippets)} hits, want {len(wants)}: {snippets}")
    for w in wants:
        if w not in snippets:
            bad.append(f"no hit {w!r}")
    if any("192.0.2" in s or "prometheus.example" in s for s in snippets):
        bad.append("a hit names a host")
    for q, want in (('{job="ids"} |~ `x`', '{job="ids"}'), ('{host=~"web-\\\\d{2}"} |= "a"', '{host=~"web-\\\\d{2}"}'),
                    ('{a=`}`, b="c"} |= "}"', '{a=`}`, b="c"}')):
        if purple.stream_selector(q) != want:
            bad.append(f"stream_selector({q!r}) is {purple.stream_selector(q)!r}, want {want!r}")
    if purple_check._time("2026-12-06T11:21:03.512Z") != purple_check._time("2026-12-06T11:21:03Z"):
        bad.append("a run start with fractional seconds does not match the review's whole-second window start")
    rx = re.compile(purple.targets_regex(["192.0.2.10", "db.example.com"]))
    host, name = "192.0.2.10", "db.example.com"
    for line, want in ((f"DROP src={host} dst=x", True), (f"{host}:443 refused", True), (f"from {name} ok", True), (name, True),
                       (f"from {host}.", True), (f"query {name}. A", True),
                       (f"DROP src={host}0", False), (f"DROP src=1{host}", False), (f"{name}.other.net", False), (f"x{name}", False),
                       (f"{host}.5", False)):
        if bool(rx.search(line)) != want:
            bad.append(f"targets_regex on {line!r}: {not want}, want {want}")
    hit_list = purple_check.check(purple._Ctx(PURPLE_FIX / "fail", dict(purple_check.DEFAULTS)))  # no crash on odd field types
    odd = {"schema": "purple-blue/1", "results": 7, "gaps": True}
    if purple_check.evidence_problems(odd, PURPLE_FIX) != [] or purple_check.open_gaps([odd]) != {}:
        bad.append("odd field types in a review are not skipped")
    code, out = pp_main("gaps", PURPLE_FIX / "fail/security/pentest/blue", "--scope", "web")
    if "web: scan-seen (detection) since web-tools-20261205T100000Z-bb06" not in out or "dropped from the detections file" not in out:
        bad.append(f"gaps does not list the dropped gap: {out!r}")
    empty = purple_check.check(purple._Ctx(Path(tempfile.gettempdir()) / "no-such-purple-root", dict(purple_check.DEFAULTS)))
    if empty["result"] != "n/a":
        bad.append(f"an empty repository gives {empty['result']}, want n/a")
    return bad


# ---------------------------------------------------------------- device_check.py and security.device-checks

DC_DIR = MODULE / "skills/device-check"
dc = load(DC_DIR / "device_check.py", "device_check_skill")
dc_check = load(MODULE / "checks/device_checks.py", "rule_device_checks")
DC_CASES = CASES / "device-check"
DC_FIX = MODULE / "checks/fixtures/security.device-checks"

# A stand-in for ZBT's entry script: it logs its argv, environment and flags beside the clone, and writes the recorded
# ZBT report the flags ask for. The reports are ZBT's own, written about synthetic inputs (see skills/device-check/NOTICE).
DC_FAKE_ZBT = r'''
import json, os, shutil, sys
args = sys.argv[1:]
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
with open(os.path.join(root, "calls.jsonl"), "a") as fh:
    fh.write(json.dumps({"argv": sys.argv, "env": dict(os.environ), "ignore_environment": sys.flags.ignore_environment,
                         "no_user_site": sys.flags.no_user_site, "dont_write_bytecode": sys.flags.dont_write_bytecode}) + "\n")
def val(flag):
    return args[args.index(flag) + 1] if flag in args else None
cases = CASES
if "--update" in args:
    cache = val("--indicator-cache")
    spec = json.load(open(os.path.join(root, "update-spec.json")))
    for name, text in spec["files"].items():
        open(os.path.join(cache, name), "w").write(text)
    json.dump({"cache": cache, "sources": spec["sources"], "failed": 0, "ok": len(spec["sources"])}, open(val("--json"), "w"))
    sys.exit(0)
pick = {"--check-link": "zbt-link.json", "--check-email": "zbt-email.json", "--check-file": "zbt-file.json",
        "--check-message": "zbt-message.json", "--check-qr": "zbt-qr.json", "--scan-type": "zbt-browser.json"}
name = next((v for k, v in pick.items() if k in args), None)
if "--training" in args:
    name = "zbt-training-clean.json" if val("--training") == "clean" else "zbt-training-spyware.json"
if "--phone" in args:
    name = open(os.path.join(val("--phone"), "pick")).read().strip()
if name == "no-report":
    sys.stderr.write("fake zbt: no report\n")
    sys.exit(1)
src = name if os.path.isabs(name) else os.path.join(cases, name)
shutil.copy(src, val("--json"))
sys.exit(json.load(open(src)).get("exit_code", 0) if src.endswith(".json") else 0)
'''
DC_FAKE_SANDBOX = '#!/bin/sh\nprintf "%s" "$2" > "$(dirname "$0")/sandbox-profile"\nshift 2\nexec "$@"\n'
# The shims call ZBT functions the stand-in clone does not have: in the tests each shim copies a chosen report.
DC_COPY_SHIM = "import shutil, sys\nshutil.copy(open(sys.argv[1] + '/../../pick-shim').read().strip(), sys.argv[2])\n"


def dc_env(tmp):
    """A stand-in ZBT clone at a commit, a venv whose python is this interpreter, and a fake sandbox-exec.
    Returns a dict of paths; the module's pin, sandbox and shims point at them until dc_restore()."""
    tmp = Path(tmp)
    zbt = tmp / "zbt"
    (zbt / "scan/zbtriage").mkdir(parents=True)
    (zbt / "scan/zero-breach-toolkit.py").write_text(DC_FAKE_ZBT.replace("CASES", repr(str(DC_CASES))))
    (zbt / "scan/zbtriage/__init__.py").write_text('__version__ = "3.0.4"\n')
    g = ["git", "-C", str(zbt), "-c", "user.email=t@example.invalid", "-c", "user.name=t"]
    for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "fixture"]):
        subprocess.run(g + cmd, check=True, capture_output=True)
    head = subprocess.run(["git", "-C", str(zbt), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    (tmp / "venv/bin").mkdir(parents=True)
    os.symlink(sys.executable, tmp / "venv/bin/python")
    sb = tmp / "sandbox-exec"
    sb.write_text(DC_FAKE_SANDBOX)
    sb.chmod(0o755)
    saved = (dict(dc.ZBT), dc.SANDBOX, dc.isolation_ready, dc.UPNP_SHIM, dc.EXTENSIONS_SHIM, dc.ACCOUNTS_SHIM)
    dc.ZBT.update(commit=head)
    dc.SANDBOX, dc.isolation_ready = str(sb), (lambda: True)
    dc.UPNP_SHIM = dc.EXTENSIONS_SHIM = dc.ACCOUNTS_SHIM = DC_COPY_SHIM
    return {"tmp": tmp, "zbt": zbt, "venv": tmp / "venv", "sandbox": sb, "saved": saved, "head": head,
            "runs": tmp / "repo/security/device-check/runs", "repo": tmp / "repo"}


def dc_restore(env):
    zbt, dc.SANDBOX, dc.isolation_ready, dc.UPNP_SHIM, dc.EXTENSIONS_SHIM, dc.ACCOUNTS_SHIM = env["saved"]
    dc.ZBT.clear()
    dc.ZBT.update(zbt)


def dc_now():
    return datetime.datetime.now(datetime.timezone.utc)


def dc_iso(t):
    return t.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def dc_window(start_days=-1, end_days=1):
    """A scope window around the real time, so the runs, which record the real time, fall inside it on any day."""
    now = dc_now()
    return {"start": (now + datetime.timedelta(days=start_days)).replace(microsecond=0).isoformat(),
            "end": (now + datetime.timedelta(days=end_days)).replace(microsecond=0).isoformat()}


def dc_scope(env, **over):
    """A valid scope file for the stand-in; a test that needs another window passes window=..."""
    consent = {"name": "Owner One", "date": (dc_now().date() - datetime.timedelta(days=7)).isoformat(),
               "reference": "signed note in the household binder"}
    scope = {"schema": "device-check-scope/1", "name": "household", "owner": "admin of the house",
             "window": dc_window(),
             "subjects": [
                 {"id": "phone-a", "kind": "android-backup", "owner": "Owner One", "consent": consent, "checks": ["phone"]},
                 {"id": "router", "kind": "router", "owner": "Owner One", "consent": consent, "checks": ["upnp"]},
                 {"id": "browser-a", "kind": "browser-profile", "owner": "Owner One", "consent": consent,
                  "checks": ["browser", "extensions"]},
                 {"id": "accounts-a", "kind": "accounts", "owner": "Owner One", "consent": consent, "checks": ["accounts"]},
                 {"id": "items-a", "kind": "items", "owner": "Owner One", "consent": consent,
                  "checks": ["link", "message", "email", "file", "qr"]}]}
    scope.update(over)
    p = env["tmp"] / "scope.json"
    p.write_text(json.dumps(scope))
    return p


def dc_main(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = dc.main([str(a) for a in argv])
    return code, buf.getvalue()


def dc_run(env, subject, check, *extra, confirm="household", now=None):
    """One run through main(). Without now, the run checks the real time against the window, as in use."""
    return dc_main("run", env["tmp"] / "scope.json", "--subject", subject, "--check", check, "--confirm", confirm,
                   "--zbt", env["zbt"], "--venv", env["venv"], "--runs", env["runs"], *(("--now", now) if now else ()), *extra)


def dc_phone_input(env, report):
    """A phone input folder whose 'pick' file tells the stand-in which report to write."""
    d = env["tmp"] / f"phone-{len(list(env['tmp'].glob('phone-*')))}"
    d.mkdir()
    (d / "pick").write_text(str(report))
    return d


def dc_hits_report(env):
    """ZBT's spyware training report with its training markers removed: a report with actionable matches that a real
    run may read. Synthetic values only (the .invalid domain and example.org app ids of ZBT's training mode)."""
    doc = json.loads((DC_CASES / "zbt-training-spyware.json").read_text())
    doc.pop("training")
    doc["must_relay"] = [m for m in doc["must_relay"] if m.get("id") != "training"]
    p = env["tmp"] / "zbt-phone-hits.json"
    p.write_text(json.dumps(doc))
    return p


def dc_records(env):
    """The records of the runs folder, oldest first by their start."""
    recs = [json.loads(p.read_text()) for p in env["runs"].glob("*.json") if not p.name.endswith(".zbt.json")]
    return sorted(recs, key=lambda r: dc_check.parse_time(r["started"]))


def dc_calls(env):
    p = env["tmp"] / "calls.jsonl"
    return [json.loads(line) for line in p.read_text().splitlines()] if p.is_file() else []


def dc_pick_shim(env, name):
    (env["tmp"] / "pick-shim").write_text(str(DC_CASES / name) if not os.path.isabs(name) else name)


@test
def device_check_scope_rules():
    bad = []
    errors, _ = dc.validate_scope(json.loads((MODULE / "templates/security/device-check/scope.json").read_text()))
    if not any("placeholders" in e for e in errors):
        bad.append("the template passes check-scope with its placeholders")
    with tempfile.TemporaryDirectory() as tmp:
        env = {"tmp": Path(tmp)}
        scope = json.loads(dc_scope(env).read_text())
        today = dc_now().date()
        if dc.validate_scope(scope, today)[0]:
            bad.append(f"a valid scope is refused: {dc.validate_scope(scope, today)[0]}")
        cases = {
            "consent needs": lambda s: s["subjects"][0].pop("consent"),
            "consent is dated in the future": lambda s: s["subjects"][0]["consent"].update(date=(today + datetime.timedelta(days=20)).isoformat()),
            "does not run on a android-backup": lambda s: s["subjects"][0]["checks"].append("upnp"),
            "unknown check": lambda s: s["subjects"][4]["checks"].append("sweep"),
            "longer than 31 days": lambda s: s.update(window=dc_window(-1, 40)),
            "appears twice": lambda s: s["subjects"].append(dict(s["subjects"][0])),
            "owner is missing": lambda s: s["subjects"][1].update(owner=" "),
            "ends before it starts": lambda s: s.update(window=dc_window(1, -1)),
        }
        for want, change in cases.items():
            s = json.loads(json.dumps(scope))
            change(s)
            errors, _ = dc.validate_scope(s, today)
            if not any(want in e for e in errors):
                bad.append(f"{want!r} not reported: {errors}")
    return bad


@test
def device_check_refusals_before_zbt():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        env = dc_env(tmp)
        try:
            dc_scope(env)
            phone = dc_phone_input(env, "zbt-phone-synthetic-folder.json")
            for args, kw, want, code in (
                (("phone-a", "phone", "--input", phone, "--builtin-only"), {"confirm": "wrong"}, "--confirm must name the scope", 2),
                (("nobody", "phone", "--input", phone, "--builtin-only"), {}, "not in the scope", 2),
                (("phone-a", "link", "--text", "x", "--builtin-only"), {}, "does not allow link on phone-a", 2),
                (("phone-a", "phone", "--input", phone, "--builtin-only"), {"now": dc_iso(dc_now() + datetime.timedelta(days=3))}, "outside the scope window", 2),
                (("phone-a", "phone", "--input", env["tmp"] / "missing", "--builtin-only"), {}, "does not exist", 2),
                (("phone-a", "phone", "--input", phone, "--cache", env["tmp"] / "cache"), {}, "no indicator lock", 2),
                (("items-a", "link", "--builtin-only"), {}, "--text holds the link", 2),
            ):
                c, out = dc_run(env, *args, **kw)
                if c != code or want not in out:
                    bad.append(f"{want}: exit {c}, output {out!r}")
            dc.isolation_ready = lambda: False
            c, out = dc_run(env, "phone-a", "phone", "--input", phone, "--builtin-only")
            if c != 2 or "sandbox-exec is not available" not in out:
                bad.append(f"no sandbox: exit {c}, {out!r}")
            dc.isolation_ready = lambda: True
            (env["zbt"] / "scan/zbtriage/extra.py").write_text("x = 1\n")
            c, out = dc_run(env, "phone-a", "phone", "--input", phone, "--builtin-only")
            if c != 3 or "untracked files" not in out:
                bad.append(f"a changed clone runs: exit {c}, {out!r}")
            (env["zbt"] / "scan/zbtriage/extra.py").unlink()
            dc.ZBT["commit"] = "0" * 40
            c, out = dc_run(env, "phone-a", "phone", "--input", phone, "--builtin-only")
            if c != 3 or "the pin is 000000000000" not in out:
                bad.append(f"a clone off its pin runs: exit {c}, {out!r}")
            if dc_calls(env):
                bad.append("ZBT ran during a refused check")
            if env["runs"].exists() and list(env["runs"].iterdir()):
                bad.append("a refused check left a record")
        finally:
            dc_restore(env)
    return bad


@test
def device_check_phone_run_isolation_and_record():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        env = dc_env(tmp)
        try:
            dc_scope(env)
            c, out = dc_run(env, "phone-a", "phone", "--input", dc_phone_input(env, dc_hits_report(env)), "--builtin-only")
            if c != 1 or "complete" not in out:
                bad.append(f"a phone run with matches: exit {c}, {out!r}")
            call = dc_calls(env)[-1]
            argv = call["argv"]
            if not (call["ignore_environment"] and call["no_user_site"] and call["dont_write_bytecode"]):
                bad.append(f"ZBT ran without -E -s -B: {call}")
            if "--no-feeds" not in argv or any(f in argv for f in ("--latest", "--update", "--indicator-cache")):
                bad.append(f"built-in-only argv: {argv}")
            if (env["sandbox"].parent / "sandbox-profile").read_text() != dc.NO_NETWORK or "deny network" not in dc.NO_NETWORK:
                bad.append("the scan did not run under the network-denying sandbox profile")
            # PWD and SHLVL come from the stand-in sandbox, a shell script; macOS adds __CF_USER_TEXT_ENCODING.
            if set(call["env"]) - {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "PWD", "SHLVL", "__CF_USER_TEXT_ENCODING"}:
                bad.append(f"ZBT saw the caller's environment: {sorted(call['env'])}")
            if subprocess.run(["git", "-C", str(env["zbt"]), "status", "--porcelain", "--untracked-files=all"],
                              capture_output=True, text=True).stdout:
                bad.append("a run left files in the clone")
            rec = dc_records(env)[0]
            gaps = {g["id"]: g["kind"] for g in rec["gaps"]}
            if gaps.get("phone:indicators") != "indicator":
                bad.append(f"no indicator gap: {gaps}")
            if not any(g == "blind" for g in gaps.values()):
                bad.append("ZBT's not_checked entries opened no blind gap")
            sev = sorted({f["severity"] for f in rec["findings"]})
            if "high" not in sev or "medium" not in sev or any(f["confirmed"] for f in rec["findings"] if f["severity"] == "high"):
                bad.append(f"severities or confirmed flags: {[(f['severity'], f['confirmed']) for f in rec['findings']]}")
            if dc_check.record_problems(rec, env["runs"]):
                bad.append(f"the record fails its own check: {dc_check.record_problems(rec, env['runs'])}")
            if rec["backend"]["commit"] != env["head"] or rec["indicators"].get("builtin_only") is not True:
                bad.append("the record does not name the pin and the indicator set")
            md = (env["runs"] / f"{rec['run_id']}.md").read_text()
            if "## Relay verbatim" not in md or "TRAINING" in md or "phone:indicators" not in md:
                bad.append("the Markdown report lacks the relay lines or the gaps")
            files = {a["file"] for a in rec["artifacts"]}
            if files != {f"{rec['run_id']}.zbt.json", f"{rec['run_id']}.md"}:
                bad.append(f"stored files: {files}")
            # A training report in a real run is refused and leaves no record.
            n = len(dc_records(env))
            c, out = dc_run(env, "phone-a", "phone", "--input", dc_phone_input(env, "zbt-training-spyware.json"), "--builtin-only")
            if c != 1 or "training report for a real check" not in out or len(dc_records(env)) != n:
                bad.append(f"a training report in a real run: exit {c}, {out!r}")
            # No report: an aborted run, never a clean one.
            c, out = dc_run(env, "phone-a", "phone", "--input", dc_phone_input(env, "no-report"), "--builtin-only")
            last = dc_records(env)[-1]
            if c != 1 or last["state"] != "aborted" or last["gaps"] or "fake zbt: no report" not in last["state_detail"]:
                bad.append(f"a run without a report: exit {c}, state {last['state']}, {last['state_detail']!r}")
            res = dc_check.check(dc._Ctx(env["repo"]))
            if not any("ended aborted" in h["snippet"] for h in res["hits"]):
                bad.append(f"the gate misses the aborted newest run: {res['hits']}")
        finally:
            dc_restore(env)
    return bad


@test
def device_check_items_are_one_off():
    bad = []
    qr = {"level": "dangerous", "text": "https://parcel.example.invalid/pay", "code": {"version": 2},
          "links": {"level": "dangerous", "links": [{"link": "https://parcel.example.invalid/pay", "host": "parcel.example.invalid",
                    "level": "dangerous", "reasons": [{"level": "dangerous", "text": "asks for a payment on a look-alike site"}],
                    "indicators": []}], "phrases": [], "link_count": 1}, "notes": [], "tool": "zero-breach-toolkit qr code check"}
    with tempfile.TemporaryDirectory() as tmp:
        env = dc_env(tmp)
        try:
            dc_scope(env)
            qr_path = env["tmp"] / "qr.json"
            qr_path.write_text(json.dumps(qr))
            item = env["tmp"] / "item.txt"
            item.write_text("synthetic item\n")
            want = {"link": ("lead", "low"), "email": ("lead", "low"), "file": ("lead", "low"), "message": ("clean", None)}
            for kind, (verdict, sev) in want.items():
                extra = ("--text", "https://paypa1-login.example.invalid/verify") if kind == "link" else ("--input", item)
                c, out = dc_run(env, "items-a", kind, *extra, "--builtin-only")
                rec = dc_records(env)[-1]
                if rec["check"] != kind or rec["results"][0]["verdict"] != verdict or rec["gaps"]:
                    bad.append(f"{kind}: {rec['results']}, gaps {rec['gaps']}")
                if sev and not any(f["severity"] == sev for f in rec["findings"]):
                    bad.append(f"{kind}: no {sev} finding: {rec['findings']}")
                if c != 0:
                    bad.append(f"{kind}: a lead alone gives exit {c}")
            results, findings, _ = dc.from_item("qr", qr, "items-a")
            if results[0]["verdict"] != "exposure" or not findings or findings[0]["severity"] != "medium":
                bad.append(f"QR dangerous: {results}, {findings}")
            c, out = dc_run(env, "items-a", "qr", "--input", item, "--builtin-only")
            rec = dc_records(env)[-1]
            if c != 1 or rec["check"] != "qr" or rec["results"][0]["verdict"] != "exposure" or rec["gaps"] \
                    or "--check-qr" not in dc_calls(env)[-1]["argv"]:
                bad.append(f"a QR run: exit {c}, {rec['results']}, gaps {rec['gaps']}")
            if dc_check.check(dc._Ctx(env["repo"]))["result"] != "pass":
                bad.append(f"one-off items fail the gate: {dc_check.check(dc._Ctx(env['repo']))['hits']}")
            c, out = dc_run(env, "router", "upnp", "--upnp-fixture-gateway", "192.0.2.1", "--upnp-fixture-subnet", "192.0.2.0/24",
                            "--upnp-fixture-location", "http://192.0.2.1:1900/desc.xml")
            if c != 2 or "loopback router" not in out:
                bad.append(f"the UPnP test seam took a router off the loopback: exit {c}, {out!r}")
        finally:
            dc_restore(env)
    return bad


@test
def device_check_loop_gaps_close_only_on_a_later_clean_run():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        env = dc_env(tmp)
        try:
            dc_scope(env)
            dc_pick_shim(env, "zbt-upnp-two.json")
            c, out = dc_run(env, "router", "upnp")
            gaps = sorted(g["id"] for g in dc_records(env)[-1]["gaps"])
            if c != 1 or gaps != ["upnp:mapping:tcp/32400", "upnp:mapping:udp/3074"]:
                bad.append(f"two mappings: exit {c}, gaps {gaps}")
            if "sandbox-profile" in [p.name for p in env["tmp"].iterdir()]:
                bad.append("the UPnP read ran under the no-network sandbox, so it could not reach the router")
            dc_pick_shim(env, "zbt-upnp-down.json")
            dc_run(env, "router", "upnp")
            open_now = dc_check.gaps_by_subject(dc_records(env))[("household", "router", "upnp")]
            if sorted(open_now) != ["upnp:mapping:tcp/32400", "upnp:mapping:udp/3074", "upnp:read"]:
                bad.append(f"a failed read closed a mapping or opened no blind gap: {sorted(open_now)}")
            res = dc_check.check(dc._Ctx(env["repo"]))
            if res["result"] != "fail" or sum("household/router" in h["snippet"] for h in res["hits"]) != 3:
                bad.append(f"the gate does not hold the open gaps: {res['hits']}")
            if any("192.0.2" in h["snippet"] or "Plex" in h["snippet"] for h in res["hits"]):
                bad.append("a gate hit shows an address or a description from the router")
            code, out = dc_main("gaps", env["runs"])
            if "household/router: upnp:mapping:tcp/32400 (exposure) since household-router-upnp-" not in out:
                bad.append(f"gaps output: {out!r}")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                purple.main(["gaps", str(env["tmp"] / "no-blue"), "--device-checks", str(env["runs"])])
            if "household/router: upnp:read (blind, device check)" not in buf.getvalue() or "3 open device-check gaps" not in buf.getvalue():
                bad.append(f"purple gaps does not list the device-check gaps: {buf.getvalue()!r}")
            dc_pick_shim(env, "zbt-upnp-none.json")
            c, out = dc_run(env, "router", "upnp")
            rec = dc_records(env)[-1]
            passed = sorted(r["id"] for r in rec["results"] if r["verdict"] == "clean")
            if c != 0 or passed != ["upnp:mapping:tcp/32400", "upnp:mapping:udp/3074", "upnp:read"]:
                bad.append(f"a clean read with no mappings does not pass the old ones: exit {c}, {passed}")
            if dc_check.check(dc._Ctx(env["repo"]))["result"] != "pass":
                bad.append(f"the gate still fails after the clean run: {dc_check.check(dc._Ctx(env['repo']))['hits']}")
            # A phone gap closes only when a later run passes that id by name.
            dc_run(env, "phone-a", "phone", "--input", dc_phone_input(env, dc_hits_report(env)), "--builtin-only")
            dc_run(env, "phone-a", "phone", "--input", dc_phone_input(env, "zbt-phone-synthetic-folder.json"), "--builtin-only")
            phone_open = dc_check.gaps_by_subject(dc_records(env))[("household", "phone-a", "phone")]
            if "phone:indicators" in phone_open:
                bad.append("a later clean run did not close the indicator gap")
            if not any(k == "blind" for k, _ in phone_open.values()):
                bad.append("blind gaps that the later run still could not check were closed")
            doc = json.loads((DC_CASES / "zbt-phone-synthetic-folder.json").read_text())
            doc["modules"]["android"]["status"] = "ERROR"
            results, _, _ = dc.from_scan("phone", doc, "phone-a")
            v = {r["id"]: r["verdict"] for r in results}
            if v.get("phone:module:android") != "blind" or v.get("phone:indicator-pins") != "clean":
                bad.append(f"a failed module or the indicator pins: {v.get('phone:module:android')}, {v.get('phone:indicator-pins')}")
            results, _, _ = dc.from_scan("phone", json.loads((DC_CASES / "zbt-phone-synthetic-folder.json").read_text()), "phone-a")
            if {r["id"]: r["verdict"] for r in results}.get("phone:module:android") != "clean":
                bad.append("a module that read its input gives no clean result, so its old blind gap never closes")
        finally:
            dc_restore(env)
    return bad


@test
def device_check_update_writes_a_lock_that_runs_check():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        env = dc_env(tmp)
        try:
            dc_scope(env)
            cache = env["tmp"] / "indicators"
            rev = "b22ddf05e1a31e7732b8895676987c5c3482ef65"
            spec = {"files": {"manifest.json": "{}", "mvt-predator.stix2": "synthetic"},
                    "sources": [{"id": "mvt-predator", "status": "updated", "revision": rev, "indicators": 3}]}
            (env["tmp"] / "update-spec.json").write_text(json.dumps(spec))
            c, out = dc_main("update", "--zbt", env["zbt"], "--venv", env["venv"], "--cache", cache)
            call = dc_calls(env)[-1]["argv"]
            if c != 0 or "--no-version-check" not in call or "--latest" in call:
                bad.append(f"update: exit {c}, argv {call}, {out!r}")
            if (env["tmp"] / "sandbox-profile").exists():
                bad.append("the update ran under the no-network sandbox")
            lock = json.loads(dc.lock_path(cache).read_text())
            if set(lock["files"]) != {"manifest.json", "mvt-predator.stix2"} or lock["zbt_commit"] != env["head"]:
                bad.append(f"lock: {lock}")
            c, out = dc_run(env, "phone-a", "phone", "--input", dc_phone_input(env, "zbt-phone-synthetic-folder.json"), "--cache", cache)
            argv = dc_calls(env)[-1]["argv"]
            rec = dc_records(env)[-1]
            if "--indicator-cache" not in argv or "--no-feeds" in argv or rec["indicators"]["lock_sha256"] != dc.sha256_bytes(dc.lock_path(cache).read_bytes()):
                bad.append(f"a run with the cache: argv {argv}, indicators {rec['indicators']}")
            (cache / "mvt-predator.stix2").write_text("changed after the update")
            c, out = dc_run(env, "phone-a", "phone", "--input", dc_phone_input(env, "zbt-phone-synthetic-folder.json"), "--cache", cache)
            if c != 2 or "changed since the last update" not in out:
                bad.append(f"a changed cache runs: exit {c}, {out!r}")
            spec["sources"][0]["revision"] = "branch head"
            (env["tmp"] / "update-spec.json").write_text(json.dumps(spec))
            c, out = dc_main("update", "--zbt", env["zbt"], "--venv", env["venv"], "--cache", cache)
            c2, out2 = dc_run(env, "phone-a", "phone", "--input", dc_phone_input(env, "zbt-phone-synthetic-folder.json"), "--cache", cache)
            if c != 1 or c2 != 2 or "off ZBT's pinned revisions" not in out2:
                bad.append(f"an update off the pin: exit {c} then {c2}, {out2!r}")
        finally:
            dc_restore(env)
    return bad


@test
def device_check_extensions_accounts_and_training():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        env = dc_env(tmp)
        try:
            dc_scope(env)
            profile = env["tmp"] / "User Data"
            profile.mkdir()
            dc_pick_shim(env, "zbt-extensions.json")
            c, out = dc_run(env, "browser-a", "extensions", "--input", profile)
            rec = dc_records(env)[-1]
            verdicts = {r["id"]: r["verdict"] for r in rec["results"]}
            if c != 0 or verdicts != {"extensions:read": "clean", "extensions:malicious": "clean"} or rec["gaps"]:
                bad.append(f"extensions on the synthetic profile: exit {c}, {verdicts}")
            if (env["tmp"] / "sandbox-profile").read_text() != dc.NO_NETWORK:
                bad.append("the extension check ran with the network")
            if not any("s***@example.org" in f["evidence"][0]["detail"] for f in rec["findings"]):
                bad.append("the synced account is not reported masked")
            doc = json.loads((DC_CASES / "zbt-extensions.json").read_text())
            doc["doors"].append({"door": "browser:malicious-extension", "state": "open", "title": "A browser extension known to be malicious is installed",
                                 "why": "", "fix": "Remove it now.", "setting": "", "severity": "high",
                                 "observed": "Synthetic bad extension [aaaabbbbccccddddeeeeffffgggghhhh] in selected Default"})
            results, findings, _ = dc.from_extensions(doc, "browser-a")
            if {r["id"]: r["verdict"] for r in results}.get("extensions:malicious") != "hit" or not any(f["severity"] == "high" for f in findings):
                bad.append(f"a malicious extension is no indicator hit: {results}")
            results, _, _ = dc.from_extensions({"checks": [], "doors": []}, "browser-a")
            if results != [dc.result("extensions:read", "blind", "the extension check did not run on the copied profile")]:
                bad.append(f"an extension check that did not run: {results}")
            answers = {"kind": "account-checklist", "made": "2026-12-10T12:00:00", "level": "worth-a-look",
                       "counts": {"checked": 1, "found": 1, "skipped": 1},
                       "steps": [{"id": "apple-devices", "account": "Apple Account: devices", "state": "checked", "fix": "x"},
                                 {"id": "email-forwarding", "account": "Email: forwarding", "state": "found", "fix": "Remove the rule."},
                                 {"id": "google-devices", "account": "Google: devices", "state": "skipped", "fix": "x"}]}
            ap = env["tmp"] / "accounts.json"
            ap.write_text(json.dumps(answers))
            dc_pick_shim(env, str(ap))
            dc_run(env, "accounts-a", "accounts")
            rec = dc_records(env)[-1]
            if {g["id"]: g["kind"] for g in rec["gaps"]} != {"accounts:email-forwarding": "exposure", "accounts:google-devices": "blind"}:
                bad.append(f"account checklist gaps: {rec['gaps']}")
            truns = env["repo"] / "security/device-check/training"
            c, out = dc_main("training", "spyware", "--zbt", env["zbt"], "--venv", env["venv"], "--runs", truns)
            trec = [json.loads(p.read_text()) for p in truns.glob("*.json") if not p.name.endswith(".zbt.json")][0]
            if not trec["synthetic"] or dc_check.record_problems(trec, truns) or "TRAINING EXAMPLE" not in (truns / f"{trec['run_id']}.md").read_text():
                bad.append(f"training record: {dc_check.record_problems(trec, truns)}")
            if "--training" not in dc_calls(env)[-1]["argv"]:
                bad.append("training did not run ZBT's training mode")
            for p in truns.iterdir():
                shutil.copy(p, env["runs"] / p.name)
            res = dc_check.check(dc._Ctx(env["repo"]))
            if not any("training record among real runs" in h["snippet"] for h in res["hits"]):
                bad.append("a training record among real runs passes the gate")
        finally:
            dc_restore(env)
    return bad


@test
def device_check_gate_catches_edits():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        env = dc_env(tmp)
        try:
            dc_scope(env)
            dc_run(env, "items-a", "link", "--text", "https://paypa1-login.example.invalid/verify", "--builtin-only")
            path = next(p for p in env["runs"].glob("*.json") if not p.name.endswith(".zbt.json"))
            base = json.loads(path.read_text())
            if dc_check.check(dc._Ctx(env["repo"]))["result"] != "pass":
                bad.append("a clean link record fails the gate")
            edits = {
                "changed after the run": lambda r: (env["runs"] / f"{r['run_id']}.md").write_text("edited"),
                "not in the recorded scope": lambda r: r.update(subject="someone-else"),
                "no owner or no recorded consent": lambda r: r["scope"]["subjects"][4].update(consent={}),
                "does not allow this check": lambda r: r["scope"]["subjects"][4].update(checks=["file"]),
                "outside the scope's window": lambda r: r.update(started=dc_iso(dc_now() + datetime.timedelta(days=3)),
                                                                 finished=dc_iso(dc_now() + datetime.timedelta(days=3, minutes=1))),
                "pinned Zero-Breach-Toolkit commit": lambda r: r["backend"].update(pinned=False),
                "no indicator lock": lambda r: r["indicators"].update(builtin_only=False),
                "lacks evidence": lambda r: r["findings"][0].update(evidence=[]),
                "disagrees with the verdicts": lambda r: r.update(gaps=[{"id": "link:item", "kind": "exposure", "since_run": "x"}]),
                "scope file changed during the run": lambda r: r["scope"].update(sha256_end="0" * 64),
                "lists no Markdown report": lambda r: r.update(artifacts=[a for a in r["artifacts"] if not a["file"].endswith(".md")]),
            }
            md_raw = (env["runs"] / f"{base['run_id']}.md").read_text()
            for want, edit in edits.items():
                rec = json.loads(json.dumps(base))
                edit(rec)
                path.write_text(json.dumps(rec))
                res = dc_check.check(dc._Ctx(env["repo"]))
                if not any(want in h["snippet"] for h in res["hits"]):
                    bad.append(f"{want!r} not caught: {res['hits']}")
                path.write_text(json.dumps(base))
                (env["runs"] / f"{base['run_id']}.md").write_text(md_raw)
            for h in dc_check.check(dc._Ctx(env["repo"]))["hits"]:
                bad.append(f"left over after restoring: {h}")
            if dc.clean_text("a" + chr(0x202E) + "b|c`d<e\x00f\n g") != "ab\\|c'd&lt;ef g":
                bad.append(f"clean_text: {dc.clean_text(chr(0x202E) + 'b|c')!r}")
            for hit, want in (({"evidence": "on-disk"}, "high"), ({"evidence": "dns-record"}, "medium"),
                              ({"evidence": "referenced"}, "info"), ({"evidence": "device-log", "tier": "forensic"}, "high"),
                              ({"evidence": "on-device", "withdrawn_only": True}, "info"), ({"evidence": "new-grade"}, "medium")):
                if dc.severity_of(hit) != want:
                    bad.append(f"severity of {hit}: {dc.severity_of(hit)}, want {want}")
            for fixture, rule_result in (("pass", "pass"), ("fail", "fail")):
                res = check_rule(dc_check, DC_FIX / fixture)
                if res["result"] != rule_result:
                    bad.append(f"fixture {fixture}: {res['result']} {res.get('hits')}")
        finally:
            dc_restore(env)
    return bad


@test
def device_check_skill_text():
    bad = []
    skill = (DC_DIR / "SKILL.md").read_text()
    for want in ("consent", "--confirm", "--latest", "sandbox-exec", "security.device-checks", "Relay verbatim", "prebuilt release binaries"):
        if want not in skill:
            bad.append(f"SKILL.md does not name {want}")
    notice = (DC_DIR / "NOTICE").read_text()
    if "Apache License, Version 2.0" not in notice or "archivegenocide.com" not in notice:
        bad.append("NOTICE lacks ZBT's copyright line or licence")
    readme = (MODULE / "README.md").read_text()
    if "security.device-checks" not in readme or "/security:device-check" not in readme:
        bad.append("the module README does not name the skill and its check")
    if set(dc.CHECKS) != set(json.loads((MODULE / "templates/security/device-check/record.schema.json").read_text())["properties"]["check"]["enum"]):
        bad.append("the record schema and the checks disagree")
    for text in (skill,):
        if "—" in text:
            bad.append("SKILL.md holds an em dash")
    return bad


def main():
    failures = 0
    for fn in TESTS:
        try:
            bad = fn()
        except Exception as e:  # a crash is a failure of that case
            bad = [f"raised {type(e).__name__}: {e}"]
        print(f"{'ok  ' if not bad else 'FAIL'} {fn.__name__}")
        for b in bad:
            print(f"     {b}")
        failures += bool(bad)
    print(f"{len(TESTS)} cases, {failures} failures")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
