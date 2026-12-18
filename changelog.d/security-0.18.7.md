### Added

- `security` 0.18.7: the `/security:pentest` ARTEX backend uses ARTEX's own target gate. The create request now turns
  the target gate on (`target_gate: true`), sets turbo off (`turbo: false`, which ARTEX would otherwise default on when
  the field is left out), and carries an allow rule per in-scope entry (`intercept_rules`, an address as `exact_ip`, a
  network as `cidr`). With turbo off, each target the agent reaches, the in-scope ones included, raises an approval
  request and the worker blocks on it. An answerer in the adapter decides those requests each poll: it approves a
  request only when every host and resolved address it names is inside the scope, denies an out-of-scope request and a
  request that names no target, and never approves anything general on its own. With `--attended`, a person answers the
  in-scope requests in ARTEX's web UI instead; the adapter still denies the out-of-scope ones, and the run record is
  marked attended. The adapter reads the task's gate and turbo state back from the server after setup and on every poll
  (both are editable mid-run) and aborts the run if the server does not report the gate on and turbo off, or changes
  either under the run, the same detect-and-pause shape as the sandbox egress read-back; a mid-run change is kept in
  `assembly.target_gate_after` / `turbo_after`. The record's `assembly` keeps the gate and turbo state as read back, and
  a new `approvals` list holds every decision with its targets, resolved addresses, answer, who answered (the adapter, a
  person with their name, or the server), and the wait between the request and the decision; the `attended` flag says
  whether a person answered. A decision the adapter sent is recorded as its own even when the response is lost (the
  intent is kept before the call and matched to the server's row), so a lost response is never read as a person's; on an
  interrupt during the poll loop, the adapter's own decisions are still recorded; an interrupt while the results are
  fetched does not yet rebuild them (a known limit). Read in the source of
  ARTEX 0.7.2 and tried against the adapter's stand-in server only, not against a live 0.7.2 server; one proven refusal
  on the real server is the later proof run's job, not part of this change.

### Changed

- `security` 0.18.7: the sandbox egress read-back (security 0.18.5) now accepts the adapter's own allow rules. The
  allow rules the create request carries mirror the scope and are folded into the sandbox egress allowlist, so they add
  no address the scope did not already grant; the read-back still refuses an allow rule beyond the ones the adapter
  sent, and the enforced allowlist must still equal the scope exactly. A pentest run's trust (the backend validation)
  now expires when the gate state or the turbo state changes, so a run that reproduced the baseline with the gate on and
  turbo off does not lend its trust to one with the gate off or turbo on. An ARTEX validation recorded before 0.18.7 has
  neither field, so it expires on upgrade and the backend must be validated again.

### Security

- `security` 0.18.7: the `security.pentest-runs` gate check fails a run record whose target-gate approval decisions show
  an out-of-scope host or resolved address allowed, an `allowed` decision that named no target, or an `allowed` decision
  turbo took (turbo auto-accepts and the adapter sets it off). Denying an out-of-scope request is never a problem. The
  run record schema gained the optional `assembly.target_gate`, `assembly.turbo`, `assembly.attended` and top-level
  `approvals` fields (each decision with its targets, resolved addresses, answer and actor); the additions are optional,
  so records written before this version still validate. The answerer fails closed on a target entry it cannot read (a
  non-object entry, or a resolved_ips that is not a list): the whole request is denied rather than approved on the
  entries it could read. An IPv6 host with a port is recorded as `[addr]:port`, so the gate check reads the address and
  not the port as part of it. The answerer approves a request only when its host and every resolved address is a literal
  IP address (no URL-style parsing), so a confusable host (an at-sign, a path or a userinfo form) cannot be reduced to an
  in-scope address; the gate check refuses an `allowed` decision whose recorded target is not a literal address, so the
  record cannot pass what the answerer should have denied. A non-object `audit` in a request's detail no longer turns a
  finished run into an aborted one, a non-boolean gate or turbo value is recorded as null rather than a raw string, and
  the recorded tool, agent and source are length-capped.
