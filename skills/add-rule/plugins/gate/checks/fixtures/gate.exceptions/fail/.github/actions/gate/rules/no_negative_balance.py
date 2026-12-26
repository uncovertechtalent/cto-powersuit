"""A team's own rule: no account below zero, except the accounts in its option allow."""
import csv

ID = "ledger.no-negative-balance"
DESCRIPTION = "No account in the ledger stands below zero, except the accounts listed in the option allow."
DEFAULTS = {"ledger": "ledger/accounts.csv", "allow": []}


def check(ctx):
    path = ctx.root / ctx.options["ledger"]
    if not path.is_file():
        return {"result": "n/a", "detail": f"no ledger at {ctx.options['ledger']}"}
    allow, hits, rows = set(ctx.options["allow"]), [], 0
    for row in list(csv.reader(ctx.read(path).splitlines()))[1:]:
        if len(row) < 2:
            continue
        rows += 1
        account, balance = row[0].strip(), int(row[1])
        if balance < 0 and account not in allow:
            hits.append({"file": ctx.rel(path), "snippet": f"{account}: {balance}"})
    return {"result": "fail" if hits else "pass", "detail": f"{rows} accounts, {len(hits)} below zero", "hits": hits}
