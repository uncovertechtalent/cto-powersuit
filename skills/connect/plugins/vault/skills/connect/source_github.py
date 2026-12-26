"""The GitHub side of /vault:connect: what may be asked, what comes back, and what stays out.

connect.py knows nothing about GitHub. It calls four functions here, and the next tool gets its own file with the same
four: list (what is there), read (the text of one item), gone (is a missing item really gone), links (what a text
points to). It also names the variable of its key as TOKEN_VAR, so that connect.py can keep the key away from the search.

Read-only by construction. Six kinds of address at api.github.com are known, each with GET, and any other is refused
before it is sent: the repository, its issue list, its comment list, its file list, one file, and one issue to confirm
that it is gone. Redirects are not followed. Code, secrets, logs, security alerts, people, and attachments have no
address here, so no scope file can ask for them.

The key is optional. A public repository is read without one. CONNECT_GITHUB_TOKEN is the only variable that is read:
GITHUB_TOKEN and the login of the gh command often may write, and they are left alone. A classic key that may write is
refused. GitHub does not tell what a fine-grained key may do, so that one is the owner's to create as read-only.

Standard library only, Python 3.9+.
"""
import base64, hashlib, http.client, json, os, posixpath, re, time
import urllib.error, urllib.parse, urllib.request

API = "https://api.github.com"
WEB = "https://github.com"
TOKEN_VAR = "CONNECT_GITHUB_TOKEN"
MAX_REPLY = 64 * 2**20
MAX_FILE = 2**20
MAX_PAGES = 200
RETRIES = 2
TIMEOUT = 30
READ = ("issues", "pulls", "documents")

_NAME = r"[A-Za-z0-9._-]+"
REPO = re.compile(rf"{_NAME}/{_NAME}")
ALLOWED = [re.compile(rf"/repos/{_NAME}/{_NAME}" + tail) for tail in (
    r"",
    r"/issues\?state=all&sort=created&direction=asc&per_page=100&page=\d+",
    r"/issues/comments\?sort=created&direction=asc&per_page=100&page=\d+",
    r"/git/trees/[^/?#]+\?recursive=1",
    r"/git/blobs/[0-9a-f]{40}",
    r"/issues/\d+",
)]
INSIDE = {"OWNER": "owner", "MEMBER": "member", "COLLABORATOR": "member"}
CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+$", re.I)
NUMBER_REF = re.compile(r"(?<![\w&/#])(?:(?P<repo>[A-Za-z0-9._-]+/[A-Za-z0-9._-]+))?#(?P<n>[1-9]\d{0,8})\b")
URL_REF = re.compile(r"https://github\.com/(?P<repo>[A-Za-z0-9._-]+/[A-Za-z0-9._-]+)/(?:(?:issues|pull)/(?P<n>[1-9]\d{0,8})\b"
                     r"|blob/[^/\s)]+/(?P<path>[^\s)#?>\"'`]+\.md))")
FILE_REF = re.compile(r"\]\((?!https?:|mailto:|#|/)(?P<path>[^\s)#?]+\.md)(?:#[^\s)]*)?\)")
CODE = re.compile(r"^ {0,3}(`{3,}|~{3,}).*?(?:^ {0,3}\1[`~]*[ \t]*$|\Z)|(`+)[^\n]*?\2", re.M | re.S)


class Stop(Exception):
    """The run ends before anything is written."""


class Item:
    """One issue, pull request, or document. parts is a list of (heading or None, text as the tool gave it)."""

    def __init__(self, key, label, stem, kind, url, title, fields, parts=None, skip=None, blob=None):
        self.key, self.label, self.stem, self.kind, self.url = key, label, stem, kind, url
        self.title, self.fields, self.parts, self.skip, self.blob = title, fields, parts, skip, blob


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is an answer to look at, never to follow: it would carry the key to another address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Http:
    """GET at api.github.com. Returns (status, headers with lower-case names, body). Raises Stop when GitHub cannot be reached."""

    def __init__(self, version="0"):
        self.token = os.environ.get(TOKEN_VAR, "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]*", self.token):
            raise Stop(f"{TOKEN_VAR} holds a character that no key has; copy it again")
        self.opener = urllib.request.build_opener(_NoRedirect)
        self.version = version

    def __call__(self, path):
        headers = {"User-Agent": f"cto-powersuit-vault-connect/{self.version}", "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        for attempt in range(RETRIES + 1):
            try:
                with self.opener.open(urllib.request.Request(API + path, headers=headers), timeout=TIMEOUT) as r:
                    body = r.read(MAX_REPLY + 1)
                    if len(body) > MAX_REPLY:
                        raise Stop(f"an answer is larger than {MAX_REPLY} bytes: {path}")
                    return r.status, {k.lower(): v for k, v in r.headers.items()}, body
            except urllib.error.HTTPError as e:
                e.close()
                if e.code < 500 or attempt == RETRIES:
                    return e.code, {k.lower(): v for k, v in e.headers.items()}, b""
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                if attempt == RETRIES:
                    raise Stop(f"GitHub cannot be reached: {getattr(e, 'reason', None) or type(e).__name__}")
            time.sleep(1 + attempt)


def pattern(glob):
    """A path pattern as a regular expression: * stays within a folder, ** crosses folders."""
    out, i = "", 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif glob.startswith("**", i):
            out, i = out + ".*", i + 2
        elif glob[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif glob[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(glob[i]), i + 1
    return re.compile(out + r"\Z")


def stem(name):
    """The repository part of a note name. A name such as .github loses its dot: the search skips hidden files."""
    return name.split("/")[1].lstrip("._") or "repository"


def _strings(value, where):
    if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
        raise Stop(f"scope: {where} is not a list of texts")
    return value


def check_entry(entry, i):
    """The GitHub part of one repository in the scope file, with its defaults filled in."""
    where = f"repositories[{i}]"
    if not isinstance(entry, dict):
        raise Stop(f"scope: {where} is not an object")
    extra = set(entry) - {"name", "private", "read", "documents", "never"}
    if extra:
        raise Stop(f"scope: {where} has an unknown key: {', '.join(sorted(extra))}")
    name = entry.get("name")
    if not isinstance(name, str) or not REPO.fullmatch(name) or any(p.strip(".") == "" for p in name.split("/")):
        raise Stop(f"scope: {where}.name is not owner/repository")
    if not isinstance(entry.get("private", False), bool):
        raise Stop(f"scope: {where}.private is not true or false")
    read = _strings(entry.get("read"), f"{where}.read")
    if not read or set(read) - set(READ):
        raise Stop(f"scope: {where}.read names something else than {', '.join(READ)}")
    never = entry.get("never", {})
    if not isinstance(never, dict) or set(never) - {"labels", "numbers", "paths"}:
        raise Stop(f"scope: {where}.never holds something else than labels, numbers, and paths")
    numbers = never.get("numbers", [])
    if not isinstance(numbers, list) or not all(type(n) is int and n > 0 for n in numbers):
        raise Stop(f"scope: {where}.never.numbers is not a list of numbers")
    documents = _strings(entry.get("documents", []), f"{where}.documents")
    if ("documents" in read) != bool(documents):
        raise Stop(f"scope: {where} needs both documents in read and the list of patterns in documents, or neither")
    return {"name": name, "private": entry.get("private", False), "read": set(read), "documents": [pattern(g) for g in documents],
            "never_labels": {l.strip().lower() for l in _strings(never.get("labels", []), f"{where}.never.labels")},
            "never_numbers": set(numbers),
            "never_paths": [pattern(g) for g in _strings(never.get("paths", []), f"{where}.never.paths")]}


class GitHub:
    tool = "github"
    title = "GitHub"

    def __init__(self, scope, http):
        self.outside, self.bots, self.http = scope["outside_text"], scope["bots"], http
        self.remaining = self.reset = None
        self.branch = {}

    # ---------------- asking ----------------

    def get(self, path):
        if not any(a.fullmatch(path) for a in ALLOWED):
            raise Stop(f"refused: this connector does not know the address {path}")
        status, headers, body = self.http(path)
        if str(headers.get("x-ratelimit-remaining", "")).isdigit():
            self.remaining, self.reset = int(headers["x-ratelimit-remaining"]), headers.get("x-ratelimit-reset")
        scopes = [s.strip() for s in headers.get("x-oauth-scopes", "").split(",") if s.strip()]
        may_write = [s for s in scopes if not s.startswith("read:")]
        if may_write:
            raise Stop(f"the key in {TOKEN_VAR} may do more than read ({', '.join(may_write)}). "
                       "Use a fine-grained key with read-only rights on the named repositories")
        if status == 401:
            raise Stop(f"GitHub refuses the key in {TOKEN_VAR}")
        if status == 429 or status == 403 and self.remaining == 0:
            raise Stop(f"the hourly limit of requests is used up; {self.again()}")
        return status, headers, body

    def again(self):
        if not str(self.reset or "").isdigit():
            return "try again in an hour"
        return "try again after " + time.strftime("%H:%M", time.localtime(int(self.reset)))

    def json(self, path, kind):
        status, headers, body = self.get(path)
        if status != 200:
            raise Stop(f"GitHub answers {status} for {path}")
        try:
            data = json.loads(body.decode("utf-8"))
        except ValueError:
            raise Stop(f"the answer for {path} is not JSON; it may be cut short")
        if not isinstance(data, kind):
            raise Stop(f"the answer for {path} has another form than expected")
        return data, headers

    def pages(self, path):
        out = []
        for page in range(1, MAX_PAGES + 1):
            data, headers = self.json(f"{path}&per_page=100&page={page}", list)
            out += data
            if 'rel="next"' not in headers.get("link", ""):
                return out
        raise Stop(f"more than {MAX_PAGES} pages for {path}")

    # ---------------- the four functions ----------------

    def list(self, entry):
        """Every item of one repository, with the reason in `skip` for each that stays out."""
        name = entry["name"]
        status, _, body = self.get(f"/repos/{name}")
        if status != 200:
            raise Stop(f"{name} does not answer (GitHub says {status}). It may be deleted, renamed, or private, or the key may be "
                       "missing. From here these look the same, so nothing is deleted. If its notes have to go, use: forget " + name)
        try:
            repo = json.loads(body.decode("utf-8"))
            full, private, branch = repo["full_name"], repo["private"] or repo.get("visibility", "public") != "public", repo["default_branch"]
        except (ValueError, KeyError, TypeError):
            raise Stop(f"the answer for {name} has another form than expected")
        if full != name:
            raise Stop(f"GitHub calls this repository {full}; write it like that in the scope")
        if private and not entry["private"]:
            raise Stop(f"{name} is private, and the scope does not say so. Nothing is read")
        if not private and entry["private"]:
            raise Stop(f"the scope calls {name} private, and it is public. Check that first")
        self.branch[name] = branch
        items = self.numbered(entry) if entry["read"] & {"issues", "pulls"} else []
        return items + (self.documents(entry, branch) if "documents" in entry["read"] else [])

    def role(self, thing):
        user = thing.get("user") or {}
        if user.get("type") == "Bot" or str(user.get("login", "")).endswith("[bot]"):
            return "bot"
        return INSIDE.get(thing.get("author_association"), "outside")

    def stays_out(self, role):
        return {"bot": not self.bots, "outside": not self.outside}.get(role, False)

    def numbered(self, entry):
        name = entry["name"]
        comments = {}
        for c in self.pages(f"/repos/{name}/issues/comments?sort=created&direction=asc"):
            n = str(c.get("issue_url", "")).rsplit("/", 1)[-1]
            comments.setdefault(n, {})[c["id"]] = c
        items = {}
        for x in self.pages(f"/repos/{name}/issues?state=all&sort=created&direction=asc"):
            n, pull = x["number"], x.get("pull_request")
            labels = [l["name"] if isinstance(l, dict) else str(l) for l in x.get("labels", [])]
            role, hit = self.role(x), sorted(entry["never_labels"] & {l.strip().lower() for l in labels})
            skip = None
            if ("pulls" if pull else "issues") not in entry["read"]:
                skip = "this kind is not in the scope"
            elif n in entry["never_numbers"]:
                skip = "its number is on the never list"
            elif hit:
                skip = "a label on the never list"
            elif self.stays_out(role):
                skip = "written by a bot" if role == "bot" else "written from outside"
            state = "merged" if pull and pull.get("merged_at") else x["state"]
            fields = {"number": str(n), "state": state}
            if x.get("state_reason") not in (None, "completed", "reopened"):
                fields["state-reason"] = x["state_reason"].replace("_", " ")
            fields.update({"opened": x["created_at"][:10], **({"closed": x["closed_at"][:10]} if x.get("closed_at") else {}),
                           "opened-by": role, "labels": labels})
            parts, out = [(None, x.get("body") or "")], {"outside": 0, "bot": 0}
            for k, c in enumerate(sorted(comments.get(str(n), {}).values(), key=lambda c: (c["created_at"], c["id"])), 1):
                who = self.role(c)
                if self.stays_out(who):
                    out[who] += 1
                else:
                    parts.append((f"Comment {k}, {c['created_at'][:10]}, {who}", c.get("body") or ""))
            if any(out.values()):
                fields["left-out"] = f"comments: {out['outside']} from outside, {out['bot']} from bots"
            items[n] = Item(str(n), f"#{n}", f"{stem(name)}-{n}", "pull-request" if pull else "issue",
                            f"{WEB}/{name}/{'pull' if pull else 'issues'}/{n}", x["title"], fields, parts, skip)
        return list(items.values())

    def documents(self, entry, branch):
        name = entry["name"]
        tree, _ = self.json(f"/repos/{name}/git/trees/{urllib.parse.quote(branch, safe='')}?recursive=1", dict)
        if tree.get("truncated") is not False:
            raise Stop(f"GitHub cuts the file list of {name} short, so a missing document cannot be told from a deleted one")
        items = []
        for f in tree["tree"]:
            path = f.get("path", "")
            if f.get("type") != "blob" or not path.lower().endswith(".md") or not any(p.match(path) for p in entry["documents"]):
                continue
            skip = None
            if any(p.match(path) for p in entry["never_paths"]):
                skip = "its path is on the never list"
            elif f.get("mode") not in ("100644", "100755"):
                skip = "not an ordinary file"
            elif f.get("size", 0) > MAX_FILE:
                skip = f"larger than {MAX_FILE} bytes"
            elif not all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", p) and "__" not in p for p in path.split("/")):
                skip = "its path has characters that a note name cannot hold"
            url = f"{WEB}/{name}/blob/{urllib.parse.quote(branch)}/{urllib.parse.quote(path)}"
            items.append(Item(path, path, f"{stem(name)}__{path[:-3].replace('/', '__')}", "document", url, None, {"path": path, "blob": f["sha"]},
                              skip=skip, blob=f["sha"]))
        return items

    def room(self, n):
        """Stop before the documents when the hour has not enough requests left for them."""
        if self.remaining is not None and n > self.remaining:
            raise Stop(f"{n} documents to read and {self.remaining} requests left in this hour; {self.again()}, or set a "
                       f"read-only key in {TOKEN_VAR}")

    def read(self, entry, item):
        """The text of a document, checked against the hash that the file list names."""
        data, _ = self.json(f"/repos/{entry['name']}/git/blobs/{item.blob}", dict)
        try:
            raw = base64.b64decode(data["content"])
        except (KeyError, ValueError, TypeError):
            raise Stop(f"the answer for {item.key} has another form than expected")
        if hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() != item.blob:
            raise Stop(f"{item.key} does not match its hash; the download may be cut short")
        try:
            item.parts = [(None, raw.decode("utf-8"))]
        except UnicodeDecodeError:
            item.skip = "not UTF-8 text"

    def gone(self, entry, key, kind):
        """Why a note's item is not in the list any more, or None when it is still there after all."""
        if kind == "document":
            return "not in the repository any more" if "documents" in entry["read"] else "this kind is not in the scope"
        if ("pulls" if kind == "pull-request" else "issues") not in entry["read"]:
            return "this kind is not in the scope"
        status, _, _ = self.get(f"/repos/{entry['name']}/issues/{int(key)}")
        if status in (404, 410):
            return "deleted"
        if status in (301, 302, 307, 308):
            return "moved to another repository"
        if status == 200:
            return None
        raise Stop(f"GitHub answers {status} for #{key} of {entry['name']}, so it is not clear whether it is gone")

    def links(self, entry, item, text):
        """(relation, repository, key) for every item that a text points to, outside code."""
        name, out = entry["name"], []
        plain = CODE.sub(" ", text)
        for m in NUMBER_REF.finditer(plain):
            closes = item.kind == "pull-request" and CLOSES.search(plain[max(0, m.start() - 20):m.start()])
            out.append(("closes" if closes else "mentions", m.group("repo") or name, m.group("n")))
        for m in URL_REF.finditer(plain):
            out.append(("mentions", m.group("repo"), m.group("n") or urllib.parse.unquote(m.group("path"))))
        if item.kind == "document":
            for m in FILE_REF.finditer(plain):
                out.append(("mentions", name, posixpath.normpath(posixpath.join(posixpath.dirname(item.key), urllib.parse.unquote(m.group("path"))))))
        return out


Source = GitHub  # the name under which connect.py finds the tool
