"""Read-only planner and independent checks for the single npm sample. Run from repo root."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys

PACKAGE = "@azure/msal-node"
SOURCE = "AzureAD/microsoft-authentication-library-for-js"
MANIFEST = Path("App/package.json")
LOCK = Path("App/package-lock.json")
FILES = [str(p.as_posix()) for p in (LOCK, MANIFEST)]
RUNTIMES = [16, 18, 20]


def cmd(*args):
    return subprocess.check_output(args, text=True).strip()


def api(endpoint):
    return json.loads(cmd("gh", "api", endpoint))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def stable(version):
    require(isinstance(version, str) and re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", version),
            "expected stable npm version")
    return tuple(map(int, version.split(".")))


def discover(manifest, lock):
    deps = manifest["dependencies"]
    require([key for key in deps if key.startswith("@azure/msal-")] == [PACKAGE], "identity inventory changed")
    require(lock["packages"][""]["dependencies"] == deps, "manifest and lock disagree")
    current = lock["packages"]["node_modules/" + PACKAGE]["version"]
    stable(current)
    require(deps[PACKAGE] in (current, "^" + current), "unsupported specification or baseline drift")
    return current


def decision(current, meta, overlapping):
    latest = meta["version"]
    require(meta["name"] == PACKAGE and stable(latest) >= stable(current), "invalid latest tag or downgrade")
    if overlapping or latest == current:
        return "skip"
    engine = re.fullmatch(r">=\s*(\d+)(?:\.0(?:\.0)?)?", meta["engines"]["node"])
    require(engine and int(engine[1]) <= min(RUNTIMES),
            "blocked: runtime migration or unrecognized engine range; review release and change policy separately")
    return "ready"


def check_support_table(version, text):
    major = stable(version)[0]
    row = re.search(rf"(?im)^\|\s*{major}\.x(?:\.x)?\s*\|[^|\n]*\|([^|\n]+)\|", text)
    require(row and re.fullmatch(r"\s*\d+(?:\s*,\s*\d+)*\s*", row[1]), "cannot verify SDK support table")
    require(set(RUNTIMES).issubset(map(int, row[1].split(","))), "documented SDK support drops a sample runtime")


def overlap(repo):
    # Inspect paths, not only branch names or PR titles. Never truncate a large PR silently.
    pulls = json.loads(cmd("gh", "api", "--paginate", "--slurp", f"repos/{repo}/pulls?state=open&per_page=100"))
    for page in pulls:
        for pr in page:
            pages = json.loads(cmd("gh", "api", "--paginate", "--slurp",
                                   f"repos/{repo}/pulls/{pr['number']}/files?per_page=100"))
            files = [f for batch in pages for f in batch]
            require(len(files) < 3000, "PR diff exceeds GitHub file limit")
            if any(f.get(k) in FILES for f in files for k in ("filename", "previous_filename")):
                return True
    return False


def plan():
    repo = os.environ["GITHUB_REPOSITORY"]
    require(repo in ("Azure-Samples/ms-identity-node", "hossnrabbit/ms-identity-node"), "repository not allowed")
    info = api("repos/" + repo)
    branch = info["default_branch"]
    sha = os.environ["GITHUB_SHA"]
    require(os.environ["GITHUB_REF"] == "refs/heads/" + branch and
            api(f"repos/{repo}/commits/{branch}")["sha"] == sha, "stale or untrusted base")
    current = discover(read(MANIFEST), read(LOCK))
    meta = json.loads(cmd("npm", "view", PACKAGE + "@latest", "--json", "--registry=https://registry.npmjs.org"))
    latest = meta["version"]
    stable(latest)
    tag = "msal-node-v" + latest
    release = api(f"repos/{SOURCE}/releases/tags/{tag}")
    commit = api(f"repos/{SOURCE}/commits/{tag}")["sha"]
    require(not release["draft"] and not release["prerelease"] and release["tag_name"] == tag, "unverified release")
    path = "lib/msal-node/package.json"
    source = json.loads(base64.b64decode(api(f"repos/{SOURCE}/contents/{path}?ref={commit}")["content"]))
    require(source["name"] == PACKAGE and source["version"] == latest and source["engines"] == meta["engines"]
            and meta["gitHead"] == commit, "release/source/registry mismatch")
    require(re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", meta["dist"]["integrity"]), "invalid integrity")
    status = decision(current, meta, overlap(repo))
    if status == "ready":
        policy = api(f"repos/{SOURCE}/contents/lib/msal-node/README.md?ref={commit}")
        check_support_table(latest, base64.b64decode(policy["content"]).decode())
    return dict(status=status, current=current, latest=latest,
                release=release["html_url"], source=f"https://github.com/{SOURCE}/blob/{commit}/{path}",
                integrity=meta["dist"]["integrity"], base=sha, runtimes=RUNTIMES)


def validate(p):
    require(p["status"] == "ready" and stable(p["latest"]) > stable(p["current"]), "not an update")
    require(sorted(cmd("git", "diff", "--name-only", "HEAD").splitlines()) == sorted(FILES), "unexpected diff")
    original = lambda path: json.loads(cmd("git", "show", "HEAD:" + path.as_posix()))
    expected = original(MANIFEST)
    expected["dependencies"][PACKAGE] = "^" + p["latest"]
    manifest, lock = read(MANIFEST), read(LOCK)
    require(manifest == expected and discover(manifest, lock) == p["latest"], "unexpected manifest or lock")
    packages = lock["packages"]
    require(packages["node_modules/" + PACKAGE]["integrity"] == p["integrity"], "registry integrity mismatch")
    before = original(LOCK)
    def closure(entries):
        seen = set()
        def visit(key):
            if key in seen:
                return
            seen.add(key)
            for name in entries[key].get("dependencies", {}):
                parent = key
                while True:
                    child = (parent + "/" if parent else "") + "node_modules/" + name
                    if child in entries:
                        visit(child)
                        break
                    require(parent, "unresolved locked dependency")
                    parent = parent.rpartition("node_modules/")[0].rstrip("/")
        visit("node_modules/" + PACKAGE)
        return seen
    old = before["packages"]
    allowed = closure(old) | closure(packages)
    for key in (old.keys() | packages.keys()) - allowed - {""}:
        require(old.get(key) == packages.get(key), "unrelated lock change: " + key)
    old[""]["dependencies"][PACKAGE] = "^" + p["latest"]
    require(old[""] == packages[""] and {**before, "packages": None} == {**lock, "packages": None},
            "unexpected lock metadata")
    for key in allowed & packages.keys():
        require(packages[key]["resolved"].startswith("https://registry.npmjs.org/") and packages[key]["integrity"],
                "non-registry dependency")


if __name__ == "__main__":
    if sys.argv[1:] == ["plan"]:
        print(json.dumps(plan(), sort_keys=True))
    elif len(sys.argv) == 3 and sys.argv[1] == "validate":
        validate(read(Path(sys.argv[2])))
    else:
        sys.exit("usage: updater.py plan | validate PLAN.json")
