"""A fake git for tests: answers what gitutil.py asks, in memory, without starting a process.

    fake = fakegit.install(monkeypatch)   # gitutil.git now talks to the fake
    fake.init(tmp_path, ["code.txt"])     # a repository tracking code.txt, with one commit "init" on main
    sha = fake.commit(tmp_path, "feat: x")  # commit -a: snapshots the tracked files
    fake.branch(tmp_path, "feat")         # branch, checkout, merge (--no-ff) and delete_branch
                                          # build a history with branches

Answers `status --porcelain [-- <pathspec>...]` (a tracked file whose content on disk changed;
plain paths and `:(exclude)<path>`), `rev-parse --short <ref>^{commit}`,
`rev-parse --verify --quiet <ref>[^{commit}]`, `log -1 --format=%s <ref>` and
`merge-base --is-ancestor <ref> <ref>`, where <ref> is HEAD, a branch (`<name>` or `refs/heads/<name>`)
or a sha prefix. Any other command raises UnknownCommand, inside a repository or not, so a new git
call fails its test instead of getting a wrong answer. Not modelled: untracked files, ignores and
deleted files (a tracked file missing on disk raises), and the files a checkout or a merge writes
(they stay on disk as they are), which a test checking them leaves to real git.
"""
import hashlib
import os
import subprocess
import types

from lib import gitutil

NOT_A_REPO = 128
DEFAULT_BRANCH = "main"


class UnknownCommand(Exception):
    pass


class _Repo:
    def __init__(self, root):
        self.root = root
        self.commits = []  # (full sha, subject), oldest first
        self.parents = {}  # full sha -> [full sha]
        self.branches = {}  # branch name -> full sha
        self.head = DEFAULT_BRANCH  # the branch checked out
        self.tracked = {}  # path relative to root, with "/" -> content at the last commit


class FakeGit:
    def __init__(self):
        self.repos = {}
        self.counter = 0

    # ------------------------------------------------------------ building history

    def init(self, root, files=(), subject="init"):
        """Make `root` a repository tracking `files` (paths relative to it) and commit them on main."""
        root = _key(root)
        repo = self.repos[root] = _Repo(root)
        for name in files:
            repo.tracked[name.replace("\\", "/")] = None
        self.commit(root, subject)
        return repo

    def commit(self, root, subject):
        """`git commit -a`: record every tracked file as it is on disk; return the short sha."""
        repo = self._repo(_key(root))
        for name in repo.tracked:
            repo.tracked[name] = _read(repo.root, name)
        tip = repo.branches.get(repo.head)
        return self._add(repo, subject, [tip] if tip else [])

    def branch(self, root, name):
        """`git branch <name>`: a branch at HEAD."""
        repo = self._repo(_key(root))
        repo.branches[name] = repo.branches[repo.head]

    def checkout(self, root, name):
        """`git checkout <name>`: later commits go to that branch."""
        repo = self._repo(_key(root))
        if name not in repo.branches:
            raise KeyError("no branch %s" % name)
        repo.head = name

    def merge(self, root, name, subject):
        """`git merge --no-ff <name>`: a merge commit on HEAD; return its short sha."""
        repo = self._repo(_key(root))
        return self._add(repo, subject, [repo.branches[repo.head], repo.branches[name]])

    def delete_branch(self, root, name):
        """`git branch -D <name>`."""
        del self._repo(_key(root)).branches[name]

    def _add(self, repo, subject, parents):
        self.counter += 1
        sha = hashlib.sha1(("%s\0%d" % (repo.root, self.counter)).encode("utf-8")).hexdigest()
        repo.commits.append((sha, subject))
        repo.parents[sha] = parents
        repo.branches[repo.head] = sha
        return sha[:7]

    def _repo(self, root):
        if root not in self.repos:
            raise KeyError("not a fake repository: %s" % root)
        return self.repos[root]

    # ------------------------------------------------------------ answering

    def run(self, args, cwd=None, **_):
        args = list(args)
        answer = self._answer(args[1:]) if args[:1] == ["git"] else None
        if answer is None:
            raise UnknownCommand(" ".join(args))
        cwd = _key(cwd or os.getcwd())
        repo = self._find(cwd)
        if repo is None:
            return _result(NOT_A_REPO, "", "fatal: not a git repository")
        return answer(repo, cwd)

    def _answer(self, rest):
        """The function answering `git <rest>` from (repo, cwd), or None for a command the fake does not know."""
        if rest[:2] == ["status", "--porcelain"]:
            return lambda repo, cwd: _result(0, self._status(repo, cwd, rest[2:]))
        if rest[:2] == ["rev-parse", "--short"] and len(rest) == 3:
            return lambda repo, cwd: self._found(repo, rest[2], 0)
        if rest[:3] == ["rev-parse", "--verify", "--quiet"] and len(rest) == 4:
            return lambda repo, cwd: _result(0 if self._resolve(repo, rest[3]) else 1, "")
        if rest[:3] == ["log", "-1", "--format=%s"] and len(rest) == 4:
            return lambda repo, cwd: self._found(repo, rest[3], 1)
        if rest[:2] == ["merge-base", "--is-ancestor"] and len(rest) == 4:
            return lambda repo, cwd: self._is_ancestor(repo, rest[2], rest[3])
        return None

    def _found(self, repo, ref, field):
        """The short sha (field 0) or the subject (field 1) of `ref`, or exit 128 when it names no commit."""
        found = self._resolve(repo, ref)
        if not found:
            return _result(NOT_A_REPO, "", "unknown revision")
        return _result(0, (found[0][:7] if field == 0 else found[1]) + "\n")

    def _is_ancestor(self, repo, ref, target):
        """Exit 0 when `ref` is reachable from `target`, 1 when not, 128 when either names no commit."""
        a, b = self._resolve(repo, ref), self._resolve(repo, target)
        if not a or not b:
            return _result(NOT_A_REPO, "", "fatal: Not a valid object name")
        seen, todo = set(), [b[0]]
        while todo:
            sha = todo.pop()
            if sha == a[0]:
                return _result(0, "")
            if sha not in seen:
                seen.add(sha)
                todo.extend(repo.parents[sha])
        return _result(1, "")

    def _find(self, cwd):
        path = cwd
        while True:
            if path in self.repos:
                return self.repos[path]
            parent = os.path.dirname(path)
            if parent == path:
                return None
            path = parent

    @staticmethod
    def _resolve(repo, ref):
        """(full sha, subject) of `ref`, or None when it names no commit."""
        if ref.endswith("^{commit}"):
            ref = ref[:-len("^{commit}")]
        subjects = dict(repo.commits)
        if ref == "HEAD":
            ref = repo.head
        name = ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref
        if name in repo.branches:
            sha = repo.branches[name]
            return sha, subjects[sha]
        if ref.startswith("refs/") or len(ref) < 4 or any(c not in "0123456789abcdef" for c in ref.lower()):
            return None
        matches = [c for c in repo.commits if c[0].startswith(ref.lower())]
        return matches[0] if len(matches) == 1 else None

    @staticmethod
    def _status(repo, cwd, rest):
        prefix = os.path.relpath(cwd, repo.root).replace("\\", "/")
        prefix = "" if prefix == "." else prefix + "/"
        specs = rest[1:] if rest[:1] == ["--"] else rest
        include = [_norm(prefix + s) for s in specs if not s.startswith(":(exclude)")]
        exclude = [_norm(prefix + s[len(":(exclude)"):]) for s in specs if s.startswith(":(exclude)")]
        if not include:
            include = [_norm(prefix or ".")]
        lines = []
        for name in sorted(repo.tracked):
            if not any(_under(name, p) for p in include) or any(_under(name, p) for p in exclude):
                continue
            if _read(repo.root, name) != repo.tracked[name]:
                lines.append(" M %s" % name)
        return "".join(line + "\n" for line in lines)


def install(monkeypatch):
    """Point gitutil at a new FakeGit for this test; return the fake."""
    fake = FakeGit()
    fake_subprocess = types.SimpleNamespace(run=fake.run, PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL)
    monkeypatch.setattr(gitutil, "subprocess", fake_subprocess)
    return fake


def _result(code, out, err=""):
    return types.SimpleNamespace(returncode=code, stdout=out, stderr=err)


def _key(path):
    return os.path.normcase(os.path.realpath(str(path)))


def _norm(path):
    path = os.path.normpath(path).replace("\\", "/")
    return "" if path == "." else path


def _under(name, path):
    return path == "" or name == path or name.startswith(path + "/")


def _read(root, name):
    with open(os.path.join(root, name), "rb") as f:
        return f.read()
