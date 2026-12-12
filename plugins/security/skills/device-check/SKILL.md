---
name: device-check
description: >
  Offline spyware and hygiene checks with the owner's consent, through the
  open-source Zero-Breach-Toolkit run from source at a pinned commit: an iPhone
  backup or Android collection against the MVT and curated spyware indicators,
  a copied browser profile and its extensions, the router's UPnP port mappings,
  a guided account checklist, and one link, message, email, file or QR code. A
  scope file names each subject, the person it belongs to, and their written
  consent; every run writes a record a gate check reads, and its gaps join the
  purple loop. Downloads only in the separate update step. Activates on
  "/device-check", "check my phone for spyware", "scan this iPhone backup",
  "is this link safe", "check this email", "check the router's open ports",
  "UPnP port mappings", "malicious browser extension", "stalkerware check".
user-invocable: true
---

# Device check

`/security:pentest` tests what an attacker can reach over the network, and `/security:purple` checks whether the monitoring saw it. Neither looks at a phone, a browser profile, or the router's own list of forwarded ports. This skill does, through the Zero-Breach-Toolkit (ZBT), an offline checker for mercenary spyware, stalkerware and everyday account hygiene by archivegenocide.com, Apache-2.0. The powersuit ships the controls around ZBT and never ZBT: the script clones it, checks the clone against a pinned commit, runs it from source in its own venv, and turns its report into a record.

**Consent comes first.** Checking someone's phone, browser or accounts without their agreement is itself surveillance, the thing ZBT looks for. A subject enters the scope file only with the name of the person who agreed (the owner, or a child's guardian), the date, and where the consent is written down. Never run a check covertly, and never on a device whose owner has not been told.

Script next to this file, Python 3.9+, standard library only: `device_check.py`. The gate check is `checks/device_checks.py` in the module. Run it on a macOS machine that holds no keys that matter, such as a sandbox box: offline checks need `sandbox-exec` to deny ZBT the network.

## What it covers

| Check | Subject kind | Input | What ZBT reads |
|---|---|---|---|
| `phone` | `ios-backup`, `android-backup` | `--input` a local iPhone backup folder, an AndroidQF collection or an Android bug report | Apps, certificates, processes, files, settings, logs, messages and browser history against MVT and the curated spyware sets; risky settings |
| `browser` | `browser-profile` | `--input` a copy of one browser profile folder | History, caches and bookmarks against the indicator sets |
| `extensions` | `browser-profile` | `--input` a copy of the browser's data folder (Chrome: `User Data`) or a Firefox profile | Installed extensions against ZBT's list of known malicious ones; extensions that read every site; ad blocking; the synced account (masked) |
| `upnp` | `router` | none: the router of the local network | The router's UPnP description and its list of ports forwarded to the internet, through ZBT's own read-only calls. No sweep of the network |
| `accounts` | `accounts` | none: the owner answers in the terminal | ZBT's guided checklist: linked devices, sharing, forwarding rules, recovery settings |
| `link`, `message`, `email`, `file`, `qr` | `items` | `--text` a link, or `--input` a text, `.eml`, file or picture | Look-alike sites, sender tricks, disguised file types, and matches to the indicator sets |

Out of scope: a network sweep (that is ARTEX and `/security:pentest`), a scan of the live machine, ZBT's Windows hardening (`--fix-it`), its online hash lookups, and its guided Android download (`--collect-android`).

## The steps

1. **Install ZBT at the pin** (once per machine). Clones over the network when the folder is missing, checks the commit and a clean tree, removes stale byte code, and makes the venv. `--with-backups` adds ZBT's hash-pinned `cryptography` wheel for encrypted backups.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/device-check/device_check.py" setup --zbt ~/untrusted/zbt --venv ~/untrusted/device-check/zbt-venv
   ```

2. **Update the indicator lists** (the one step that downloads). ZBT's `--update` fetches each source from `raw.githubusercontent.com` under its allow-listed repositories, at the commit its release pins, and checks each file against the SHA-256 the release records; it also fetches the CISA list of exploited software and the IEEE maker list. The script never passes `--latest`. It then writes `<cache>.lock.json`: the sha256 of every file in the cache. A later run refuses a cache that no longer matches its lock.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/device-check/device_check.py" update --zbt ~/untrusted/zbt --venv <venv> --cache ~/untrusted/device-check/indicators
   ```

3. **Write the scope file** from `templates/security/device-check/scope.json` (schema `device-check-scope/1`): who runs the checks, a window of at most 31 days, and per subject an id that names no person, its kind, its owner, the consent, and the checks allowed on it. Validate it:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/device-check/device_check.py" check-scope security/device-check/scope.json
   ```

4. **Run one check, after the owner's go.** `--confirm` takes the scope's name, typed after the owner said yes in this conversation. The run is refused before ZBT starts when the scope is invalid, the subject or check is not in it, the time lies outside the window, the clone is off its pin or changed, or the indicator cache does not match its lock (`--builtin-only` uses only the sets built into the pinned release instead).

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/device-check/device_check.py" run security/device-check/scope.json \
     --subject <id> --check phone --confirm <scope name> --input <backup folder> \
     --zbt ~/untrusted/zbt --venv <venv> --cache <cache>
   ```

   For an encrypted iPhone backup add `--backup-password`: ZBT asks for it itself, in the terminal, and it never passes through the command line or the record. Run `accounts` in a terminal the owner can type into.

   The run writes, under `security/device-check/runs/`, `<run id>.json` (schema `device-check/1`, `templates/security/device-check/record.schema.json`), `<run id>.md` (the readable report), and `<run id>.zbt.json` (ZBT's own report), each file with its sha256 in the record. The record has the envelope of a pentest run record (run id, backend with version and commit, scope with its sha256 at start and end, start, end, state, findings with evidence, stored files) and the verdict list of a blue review (`results`, `gaps`), so the purple loop reads its gaps.

   | Verdict | Meaning | Gap kind |
   |---|---|---|
   | `clean` | The check ran and found nothing | none |
   | `hit` | An actionable indicator match, or a known malicious extension | `indicator` |
   | `exposure` | An open setting of medium or high weight, a forwarded router port, an account step where the owner found something | `exposure` |
   | `blind` | The check could not run or read part of its input (ZBT's `not_checked`, an unreadable router, a skipped checklist step, an indicator source off its pin) | `blind` |
   | `lead` | One received item ZBT rates worth a look | none (one-off items have no later run) |

   Exit 0 when nothing was found, 1 for findings, gaps or a run that did not complete, 2 when refused, 3 when ZBT or the venv is missing.

5. **Read and relay.** Read the Markdown report with the owner. Relay the lines under "Relay verbatim" in full: they are ZBT's fixed caveats, chosen by its verdict. A match is evidence for a qualified person to interpret, never an infection verdict; only ZBT's `on-disk` grade is conclusive. On an indicator match: do not delete, open or clean anything, keep the device and the report, and get expert help (the report's next steps name where). Severity in the record follows ZBT's evidence grade: `high` for a match on the device or on disk, a contact, persistence, or a Cellebrite trace; `medium` for a log, DNS or message record; `info` for a reference or a withdrawn indicator.

6. **Gaps into the purple loop.** A gap of a phone, browser, extension, UPnP or account check stays open until a later complete run of the same subject and check passes it. A forwarded port or a setting that a later clean read no longer shows counts as passed. List them:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/device-check/device_check.py" gaps security/device-check/runs
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/purple/purple.py" gaps --device-checks security/device-check/runs
   ```

7. **Gate check** `security.device-checks`. It fails when a record is unreadable, its scope file changed during the run, its subject is missing from the scope or lacks an owner and consent, its check is not allowed for that subject, it ran outside the window, it names no pinned ZBT commit or no indicator lock, a finding lacks evidence or names another subject, its gaps disagree with its verdicts, a stored file is missing or changed, a training record sits among real runs, the newest run of a subject and check did not complete, and for every gap still open. A hit names the record, the subject and the gap, never a path, an indicator or text from the device.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/device-check/device_check.py" gate .
   ```

   Install it like the other security checks (module README, "Enable them"): copy `checks/device_checks.py` into the gate's rules and add `"security.device-checks": {"tier": "warn"}`, in the private repository that keeps the records.

## Practice first

`training <spyware|worth-a-look|clean|cellebrite>` runs ZBT's made-up phone and made-up indicators and writes a record marked synthetic under `security/device-check/training/`. Use it to show someone what a report looks like before a real check. A training record among real runs fails the gate.

## Moving the pin

The pin is four values at the top of `device_check.py`: repository, commit, version, and report contract. Move it only in a pull request that names the upstream diff read for it: ZBT's code, its feed pins (`FEED_PINS` and `FEED_FILE_SHA256` in `scan/zbtriage/feeds.py`), and its report contract (`scan/CONTRACT.md`). After the move, run `setup` and `update` again; the old lock no longer matches. Never run ZBT's prebuilt release binaries: only the source at the pin has been read.

## Rules

- Only subjects whose owner, or a child's guardian, agreed in writing, inside the window, one check at a time after the owner's go.
- Offline: every check but `upnp` runs with the network denied by the OS; `upnp` talks only to the local router; `update` and `setup` (when cloning) are the only steps that download.
- Records hold device details, masked account names, router port mappings and internal addresses. Keep `security/device-check/` in a private repository or store, never in a public one, and never paste a record, a path or an indicator hit into a ticket, chat or post.
- A finding is a lead for the owner and a qualified helper. The skill never removes an app, an extension or a port mapping, and never changes a router or an account.
- A gap closes only through a later run that passes it. Never edit a record to close a gap: the gate compares every stored file with its sha256.

## Check the scripts

`python3 "${CLAUDE_PLUGIN_ROOT}/tests/test_security.py"` runs the device-check cases next to the rest of the module, with a fake ZBT and ZBT's own reports from synthetic inputs. Every line must read `ok`.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/security" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/security/` exists, read its `README.md` first, then the files in `security/device-check/` if that folder exists (your scope files and where ZBT lives). Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
