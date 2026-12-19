"""commands.py - the edits of each task.py command: journal, judge, new, decide, supersede, drop, validate, close, defer,
consolidate, merged, abandon.

Each command edits only the lines it owns (comments and order stay), through the repo's lib/yamledit, and
returns the line task.py prints; a Refusal is printed as an ERROR. The sync and the check that follow every
command are task.py's. Loaded by task.py by its file path as `task_commands` (see the skill's CLAUDE.md).
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

from lib import ghutil  # noqa: E402
from lib import gitutil  # noqa: E402
from lib import modules  # noqa: E402
from lib import yamledit as ye  # noqa: E402
from lib import yamlio  # noqa: E402

verdict = modules.load(os.path.join(HERE, "verdict.py"), "task_verdict")
autonomy = modules.load(os.path.join(HERE, "autonomy.py"), "task_autonomy")
brief = modules.load(os.path.join(HERE, "brief.py"), "task_brief")
checks = modules.load(os.path.join(HERE, "checks.py"), "task_checks")
task_step = modules.load(os.path.join(HERE, "step.py"), "task_step")  # pr_feature()


class Refusal(Exception):
    pass


# ---------------------------------------------------------------- ids and files

def file_ids(root, sub, prefix):
    """The ids of the `<prefix>-<n>-<slug>.yaml` files in `sub/`."""
    return [m.group(1) for p in glob.glob(os.path.join(root, sub, "%s-*.yaml" % prefix))
            for m in [re.match(r"(%s-\d+)-" % prefix, os.path.basename(p))] if m]


def find_file(root, sub, ident):
    hits = glob.glob(os.path.join(root, sub, "%s-*.yaml" % ident))
    if not hits:
        raise Refusal("%s is not defined in %s/" % (ident, sub))
    return hits[0]


def split_refs(text):
    return [r.strip() for r in (text or "").split(",") if r.strip()]


# The file each item that `close` ends lives in, by id prefix, in an open task and in a closed folder.
ITEM_FILE = {"P": "pending.yaml", "FU": "follow-ups.yaml"}

# The journal types: the events the closing timeline shows, then `note` for any other event.
TIMELINE_TYPES = ("start", "decision", "consolidate", "plan", "spike", "spec", "build", "validation", "review",
                  "outbound", "pr", "merge", "finish", "abandon", "correction")
JOURNAL_TYPES = TIMELINE_TYPES + ("note",)


# ---------------------------------------------------------------- commands

def cmd_journal(root, a):
    path = os.path.join(root, "journal.yaml")
    notes = yamlio.load(path, []) or []
    ident = yamlio.next_id([n.get("id") for n in notes if isinstance(n, dict)], "J", 3)
    fields = [("id", ident), ("date", yamlio.today()), ("type", a.type), ("text", a.text), ("refs", split_refs(a.refs))]
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if session:
        fields.append(("session", session))
    ye.append_item(path, ye.item_lines(fields), notes)
    return "%s journal note" % ident


def cmd_judge(root, a):
    """Append the judge's verdict to judge.yaml as the next JV-nnn and say who answers the stop."""
    text = a.answer
    if a.answer_file is not None:
        try:
            with open(a.answer_file, encoding="utf-8") as f:
                text = f.read()
        except OSError as exc:
            raise Refusal("cannot read %s: %s; the stop goes to the user" % (a.answer_file, exc.strerror))
    try:
        block = verdict.answer(text)
        category = autonomy.load()[a.stop]
    except (verdict.Malformed, autonomy.Invalid) as exc:
        raise Refusal("%s; the stop goes to the user" % exc)
    path = os.path.join(root, "judge.yaml")
    entries = yamlio.load(path, []) or []
    ident = yamlio.next_id([e.get("id") for e in entries if isinstance(e, dict)], "JV", 3)
    fields = [("id", ident), ("date", yamlio.today()), ("stop", a.stop), ("target", a.target),
              ("mode", category["mode"]), ("model", category["model"])]
    fields += [(k, block[k]) for k in verdict.KEYS] + [("user_answer", None)]
    ye.append_item(path, ye.item_lines(fields), entries)
    return "%s %s · %s" % (ident, block["verdict"], autonomy.who(category["mode"], block["verdict"]))


def cmd_answer(root, a):
    """Record whether the owner agrees with verdict `a.id`, with the reason of a disagreement."""
    if bool(a.why) != a.disagree:
        raise Refusal("--disagree needs --why, and --agree takes none")
    path = os.path.join(root, "judge.yaml")
    lines = ye.read_lines(path) if os.path.isfile(path) else []
    blocks = ye.item_blocks(lines, "id", a.id)
    if len(blocks) != 1:
        raise Refusal("%s is not defined in judge.yaml" % a.id)
    start, end, indent = blocks[0]
    answer = "disagree" if a.disagree else "agree"
    ye.set_key(lines, start, end, indent, "user_answer", answer)
    end = ye.block_end(lines, start, indent - 2)
    if a.disagree:
        ye.set_key(lines, start, end, indent, "user_note", ye.scalar(a.why), after="user_answer")
    else:
        ye.remove_key(lines, start, end, indent, "user_note")
    ye.write_lines(path, lines, lambda d: any(e.get("id") == a.id and e.get("user_answer") == answer and
                                              e.get("user_note") == (a.why or None) for e in d))
    return "%s %s" % (a.id, answer)


def cmd_autonomy(root, a):
    """Show each category's mode and model, or flip one field of a category in autonomy.yaml."""
    changes = [(f, getattr(a, f)) for f in autonomy.FIELDS if getattr(a, f)]
    if bool(a.stop) != bool(changes):
        raise Refusal("--stop needs --mode or --model, and they need --stop")
    try:
        if changes:
            return "\n".join(autonomy.flip(a.stop, changes))
        table = autonomy.load()
    except autonomy.Invalid as exc:
        raise Refusal(str(exc))
    used = autonomy.source()
    lines = ["from %s" % os.path.basename(used) + ("" if used == autonomy.FILE else ": no autonomy.yaml yet")]
    return "\n".join(lines + ["%s: %s, %s" % (c, table[c]["mode"], table[c]["model"]) for c in verdict.STOPS])


def append_entry(root, prefix, fields):
    """Append an entry with the next `prefix` id to its file (ITEM_FILE), created with the first one; returns the id."""
    path = os.path.join(root, ITEM_FILE[prefix])
    items = yamlio.load(path, []) or []
    ident = yamlio.next_id([i.get("id") for i in items if isinstance(i, dict)], prefix)
    ye.append_item(path, ye.item_lines([("id", ident)] + fields), items)
    return ident


def cmd_new_pending(root, a):
    return "%s pending" % append_entry(root, "P", [
        ("with", split_refs(a.who)), ("action", a.action), ("refs", split_refs(a.refs)), ("status", "open")])


def cmd_new_follow_up(root, a):
    if not a.text.strip():
        raise Refusal("a follow-up needs --text: the improvement, in one sentence")
    return "%s follow-up" % add_follow_up(root, a.text, split_refs(a.refs))


def add_follow_up(root, text, refs):
    return append_entry(root, "FU", [("text", text), ("refs", refs), ("status", "open"), ("closed", None)])


def cmd_new_decision(root, a):
    ident = yamlio.next_id(file_ids(root, "decisions", "D"), "D", 2)
    path = os.path.join(root, "decisions", "%s-%s.yaml" % (ident, a.slug))
    fields = [("id", ident), ("title", a.title), ("status", "open"), ("date", yamlio.today()), ("context", []),
              ("born_from", split_refs(a.born_from)), ("discuss_with", split_refs(a.discuss_with)),
              ("question", a.question)]
    if a.requirement:
        link_requirements(root, a.requirement, rooted_by(ident))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("".join(l for k, v in fields for l in ye.render(k, v)))
    return "%s %s" % (ident, os.path.relpath(path, root))


def rooted_by(decision):
    """The link that makes `decision` a requirement's root: (key, value, key it goes after)."""
    return lambda req: ("decision", decision, "text")


def proven_by(validation):
    """The link that adds `validation` to a requirement's validations, once: (key, value, key it goes after)."""
    def link(req):
        current = [str(v) for v in req.get("validations") or []]
        if validation not in current:
            current.append(validation)
        return "validations", "[%s]" % ", ".join(current), "decision"
    return link


def link_requirements(root, reqs, link):
    """Write on each requirement of the comma list `reqs` the (key, value, after) that link(requirement) returns.

    Every requirement is found once, before acs.yaml is written, so an unknown one leaves the file as it was."""
    path = os.path.join(root, "acs.yaml")
    lines = ye.read_lines(path)
    by_id = {r.get("id"): r for item in (yamlio.load(path, []) or []) if isinstance(item, dict)
             for r in item.get("requirements") or [] if isinstance(r, dict)}
    found = []
    for req in dict.fromkeys(split_refs(reqs)):
        blocks = ye.item_blocks(lines, "id", req)
        if len(blocks) != 1 or req not in by_id:
            raise Refusal("requirement %s is not defined in acs.yaml" % req)
        found.append((blocks[0], by_id[req]))
    # last block first, so an edit that changes the line count leaves the earlier blocks where they were
    for (start, end, indent), req in sorted(found, key=lambda f: f[0][0], reverse=True):
        key, value, after = link(req)
        ye.set_key(lines, start, end, indent, key, value, after=after)
    ye.write_lines(path, lines, lambda d: True)


def cmd_new_validation(root, a):
    ident = yamlio.next_id(file_ids(root, "validations", "V"), "V", 2)
    path = os.path.join(root, "validations", "%s-%s.yaml" % (ident, a.slug))
    fields = [("id", ident), ("title", a.title), ("status", "pending"), ("date", None), ("where", a.where),
              ("depends_on", []), ("how", a.how), ("expected", a.expected), ("evidence", ""), ("attachments", [])]
    if a.decides:
        if a.requirement:
            raise Refusal("a spike proves no requirement: drop --requirement or --decides")
        fields.insert(6, ("decides", split_refs(a.decides)))
    if a.requirement:
        link_requirements(root, a.requirement, proven_by(ident))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("".join(l for k, v in fields for l in ye.render(k, v)))
    return "%s %s%s" % (ident, os.path.relpath(path, root), " (spike)" if a.decides else "")


def cmd_decide(root, a):
    path = find_file(root, "decisions", a.id)
    state = "proposed" if a.proposed else "decided"
    current = yamlio.load(path, {}).get("status")
    if current in ("decided", "superseded", "dropped"):
        raise Refusal("%s is %s; to change course write a new decision and `supersede` it" % (a.id, current))
    if state == "decided" and not a.why:
        raise Refusal("a decided decision needs --why (use --proposed to recommend without deciding)")

    def change(lines):
        ye.put(lines, "status", state)
        ye.put(lines, "date", yamlio.today(), after="status")
        ye.put(lines, "decision", a.decision, after="question")
        if a.why:
            ye.put(lines, "why", a.why, after="decision")
        if a.pr_note:
            ye.put(lines, "pr_note", a.pr_note)

    ye.edit(path, None, change, lambda d: d.get("status") == state)
    return "%s %s" % (a.id, state)


def cmd_supersede(root, a):
    old, new = find_file(root, "decisions", a.old), find_file(root, "decisions", a.new)

    def old_change(lines):
        ye.put(lines, "status", "superseded")
        ye.put(lines, "date", yamlio.today(), after="status")
        ye.put(lines, "superseded_by", a.new, after="born_from")

    if not yamlio.load(old, {}).get("decision"):
        raise Refusal("%s has no decision to supersede; drop it with `task.py drop`" % a.old)
    ye.edit(old, None, old_change, lambda d: d.get("superseded_by") == a.new)
    ye.edit(new, None, lambda lines: ye.put(lines, "supersedes", a.old, after="born_from"), lambda d: d.get("supersedes") == a.old)
    return "%s superseded by %s" % (a.old, a.new)


def cmd_drop(root, a, active_children):
    """Set a decision dropped: the question no longer exists. Its reason replaces `why`.
    `active_children(root)` is derive.py's {decision: its active children}, passed in by task.py."""
    path = find_file(root, "decisions", a.id)
    current = yamlio.load(path, {}).get("status")
    if current in ("superseded", "dropped"):
        raise Refusal("%s is already %s" % (a.id, current))
    children = sorted(active_children(root).get(a.id, []), key=lambda d: int(d.split("-")[1]))
    if children:
        raise Refusal("%s has active children %s; drop or re-parent them first" % (a.id, ", ".join(children)))
    drop_decision(path, a.why)
    return "%s dropped" % a.id


def drop_decision(path, why):
    def change(lines):
        ye.put(lines, "status", "dropped")
        ye.put(lines, "date", yamlio.today(), after="status")
        has_decision = any(l.startswith("decision:") for l in lines)
        ye.put(lines, "why", why, after="decision" if has_decision else "question")

    ye.edit(path, None, change, lambda d: d.get("status") == "dropped")


EVIDENCE = "validations/evidence/"


def evidence_name(root, given):
    """The bare name an attachment is recorded as; refused unless it is a file right in validations/evidence/."""
    name = given
    for prefix in (EVIDENCE, EVIDENCE.replace("/", "\\")):
        if name.startswith(prefix):
            name = name[len(prefix):]
    if "/" in name or "\\" in name or name in ("", ".", "..") or not os.path.isfile(os.path.join(root, EVIDENCE, name)):
        raise Refusal("attachment %s is not in %s; write it there first" % (name, EVIDENCE))
    return name


def cmd_validate(root, a):
    path = find_file(root, "validations", a.id)
    if yamlio.load(path, {}).get("status") == "dropped":
        raise Refusal("%s is dropped: what it proved left the task" % a.id)
    if a.status in ("passed", "failed") and not (a.evidence or yamlio.load(path, {}).get("evidence", "").strip()):
        raise Refusal("%s needs --evidence: date, environment and output of the run" % a.status)
    set_validation(path, a.status, a.evidence, [evidence_name(root, f) for f in a.attach or []])
    return "%s %s" % (a.id, a.status)


def set_validation(path, state, evidence, attachments):
    def change(lines):
        ye.put(lines, "status", state)
        ye.put(lines, "date", yamlio.today(), after="status")
        if evidence:
            ye.put(lines, "evidence", evidence)
        if attachments:
            ye.put(lines, "attachments", attachments)

    ye.edit(path, None, change, lambda d: d.get("status") == state)


def open_item(path, ident):
    """The open entry `ident` of a pending.yaml or follow-ups.yaml; refused when missing or already ended."""
    name = os.path.basename(path)
    found = [i for i in yamlio.load(path, []) or [] if isinstance(i, dict) and i.get("id") == ident]
    if len(found) != 1:
        raise Refusal("%s is not defined in %s" % (ident, name))
    if found[0].get("status") in ("done", "dropped"):
        raise Refusal("%s is already %s" % (ident, found[0]["status"]))
    return found[0]


def end_item(path, ident, state, extra=None):
    """Set the open entry `ident` to `state` with today's `closed`, then the (key, value) `extra`."""
    open_item(path, ident)
    lines = ye.read_lines(path)
    start, end, indent = ye.item_blocks(lines, "id", ident)[0]
    fields = [("status", state, None), ("closed", yamlio.today(), "status")]
    if extra:
        fields.append((extra[0], ye.scalar(extra[1]), "closed"))
    for key, value, after in fields:
        ye.set_key(lines, start, end, indent, key, value, after=after)
        end = ye.block_end(lines, start, indent - 2)
    ye.write_lines(path, lines, lambda d: any(i.get("id") == ident and i.get("status") == state for i in d))


def cmd_close(root, a):
    """Close item `a.id` in the file its prefix names (ITEM_FILE): status and closed date (and link)."""
    name = ITEM_FILE.get(a.id.split("-")[0])
    if not name:
        raise Refusal("%s is neither a P-n nor an FU-n" % a.id)
    end_item(os.path.join(root, name), a.id, a.status, ("link", a.link) if a.link else None)
    return "%s %s" % (a.id, a.status)


def cmd_defer(root, a):
    """Turn open pending item `a.id` into a follow-up with its action and refs, and drop it naming the new id."""
    if not a.id.startswith("P-"):
        raise Refusal("%s is not a P-n" % a.id)
    path = os.path.join(root, ITEM_FILE["P"])
    item = open_item(path, a.id)
    if not str(item.get("action") or "").strip():
        raise Refusal("%s has no 'action' to defer: write it in pending.yaml first" % a.id)
    follow_up = add_follow_up(root, item["action"], item.get("refs") or [])
    end_item(path, a.id, "dropped", ("deferred_to", follow_up))
    return "%s dropped, deferred to %s" % (a.id, follow_up)


DEFAULT_TARGET = "main"


def unmerged(repo, features):
    """One line per PR or branch of README `repo` that has not reached its target; [] when it has.

    A repo whose features carry a `pr:` is merged when each PR is MERGED into its target, or into another
    branch with its merge commit in the target, or carried there by a parent PR's squash (`pr_lines`); any other
    repo is a local merge, merged when its branch is an ancestor of its target, or, once the branch is gone, when
    every task commit of its features is, and none is recorded counts as not merged. A task that names its own
    `repo` committed to another repository, so its commit is not checked here."""
    name = str(repo.get("name"))
    mine = [(f, feat) for f, feat in sorted(features.items()) if feat.get("repo") == name]
    target = str(repo.get("target") or DEFAULT_TARGET)
    with_pr = [(f, feat.get("pr")) for f, feat in mine if feat.get("pr")]
    if with_pr:
        return pr_lines([(feature, str(url)) for feature, url in with_pr], target)
    origin, branch = repo.get("origin"), repo.get("branch")
    if not origin or not branch:
        return ["%s: needs origin and branch in the README to check a local merge" % name]
    origin = os.path.expanduser(str(origin))
    if not os.path.isdir(origin):
        return ["%s: clone %s is gone, so its merge cannot be checked; "
                "clone it again, or abandon the task if the project ended" % (name, origin)]
    if gitutil.branch_exists(origin, str(branch)):
        if gitutil.is_ancestor(origin, str(branch), target):
            return []
        return ["%s: %s is not in %s" % (name, branch, target)]
    shas = [str(t.get("sha")) for _, feat in mine
            for t in yamlio.as_list(feat.get("tasks")) if isinstance(t, dict) and t.get("sha") and not t.get("repo")]
    if not shas:
        return ["%s: %s is gone and no task commit is recorded to check" % (name, branch)]
    return ["%s: %s is gone and %s is not in %s" % (name, branch, sha, target)
            for sha in shas if not gitutil.is_ancestor(origin, sha, target)]


def pr_lines(with_pr, target):
    """One line per (feature, url) pair of `with_pr` whose PR has not reached `target`. A PR merged into
    another branch, as a stacked PR is, reached it when GitHub finds its merge commit in `target`, or when it
    merged into the head branch of another of these PRs that reached it, before that PR merged (a stack
    squash-merged by hand, whose child reaches `target` inside its parent's squash commit), even when the
    compare on its own merge commit fails."""
    prs = {}
    for url in dict.fromkeys(url for _, url in with_pr):
        try:
            prs[url] = ghutil.pr_merge(url)
        except ghutil.GhError as exc:
            prs[url] = exc
    lines = {}

    def line(url):
        if url not in lines:
            lines[url] = pr_line(url, prs[url], target, carried)
        return lines[url]

    def carried(pr):
        # The strict merge order also ends the recursion: each step goes to a PR merged later.
        return any(isinstance(parent, dict) and parent["state"] == "MERGED" and parent["head"] == pr["base"]
                   and pr["merged_at"] < parent["merged_at"] and line(url) is None
                   for url, parent in prs.items())

    return ["%s: %s" % (feature, line(url)) for feature, url in with_pr if line(url)]


def pr_line(url, pr, target, carried):
    """Why PR `pr` at `url` (its pr_merge answer, or the GhError reading it) has not reached `target`, else
    None; `carried(pr)` tells whether a parent PR's squash carried it there."""
    if isinstance(pr, ghutil.GhError):
        return "PR %s could not be read: %s" % (url, pr)
    if pr["state"] != "MERGED":
        return "PR %s is %s" % (url, pr["state"])
    if pr["base"] == target:
        return None
    head = "PR %s merged into %s;" % (url, pr["base"])
    sha = pr["merge_commit"]
    try:
        if ghutil.in_branch(ghutil.repo_of(url), sha, target):
            return None
        missing = "its commit %s is not in %s and no PR of the task carries it there" % (sha[:7], target)
    except ghutil.GhError as exc:
        missing = "whether %s is in %s could not be read: %s" % (sha[:7], target, exc)
    return None if carried(pr) else "%s %s" % (head, missing)


def open_pr_features(features, repo=None):
    """The PRs' own features not `done`, of README repo `repo`, or of every repo when it is None."""
    return [f for f, feat in sorted(features.items()) if task_step.pr_feature(feat) and feat.get("status") != "done"
            and (repo is None or feat.get("repo") == repo)]


def cmd_merged(root, a, features):
    """Write `merged: <today>` on every README repo once each one's PRs or branch reached its target.

    `features(root)` is the task's features by name (status.py's load). Repos already merged are not
    checked again; when any other repo is not merged, it writes nothing and refuses with one line each."""
    path, lines, close = readme_header(root)
    head = lines[1:close]
    repos = [r for r in yamlio.as_list((yamlio.parse("".join(head), path) or {}).get("repos")) if isinstance(r, dict)]
    if not repos:
        raise Refusal("README.md lists no repos")
    todo = [r for r in repos if not r.get("merged")]
    if not todo:
        return "merged: every repo was already recorded"
    feats = features(root)
    problems = [line for repo in todo for line in unmerged(repo, feats)]
    problems += ["%s: PR feature is open: finish it once its PR merged" % f
                 for repo in todo for f in open_pr_features(feats, repo.get("name"))]
    if problems:
        raise Refusal("not merged yet, nothing written:\n" + "\n".join(problems))
    today = yamlio.today()
    # last block first, so an inserted line leaves the earlier blocks where they were
    blocks = [b for repo in todo for b in ye.item_blocks(head, "name", str(repo.get("name")))]
    for start, end, indent in sorted(blocks, reverse=True):
        ye.set_key(head, start, end, indent, "merged", today)
    data = yamlio.parse("".join(head), path) or {}
    if not all(r.get("merged") for r in yamlio.as_list(data.get("repos")) if isinstance(r, dict)):
        raise ye.EditError("the edit to %s did not apply" % path)
    lines[1:close] = head
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("".join(lines))
    return "merged: %s on %s" % (today, ", ".join(str(r.get("name")) for r in todo))


def readme_header(root):
    """README.md's path, its lines and the index of the --- that closes its YAML header."""
    path = os.path.join(root, "README.md")
    if not os.path.isfile(path):
        raise Refusal("README.md does not exist")
    lines = ye.read_lines(path)
    close = ye.header_end(lines)
    if close is None or close == -1:
        raise Refusal("README.md has no closed YAML header")
    return path, lines, close


def cmd_abandon(root, a):
    """Record the task abandoned: `abandoned` and `abandoned_why` in the README header, and every open or
    proposed decision and every pending or failed validation dropped with the reason."""
    path, lines, close = readme_header(root)
    head = lines[1:close]
    if (yamlio.parse("".join(head), path) or {}).get("abandoned"):
        raise Refusal("the task is already abandoned")
    today = yamlio.today()
    ye.put(head, "abandoned", today, after="link")
    ye.put(head, "abandoned_why", a.why, after="abandoned")
    if str((yamlio.parse("".join(head), path) or {}).get("abandoned")) != today:
        raise ye.EditError("the edit to %s did not apply" % path)
    dropped = []
    for ident in sorted(file_ids(root, "decisions", "D")):
        dec_path = find_file(root, "decisions", ident)
        if yamlio.load(dec_path, {}).get("status") in ("open", "proposed"):
            drop_decision(dec_path, a.why)
            dropped.append(ident)
    for ident in sorted(file_ids(root, "validations", "V")):
        val_path = find_file(root, "validations", ident)
        if yamlio.load(val_path, {}).get("status") in ("pending", "failed"):
            set_validation(val_path, "dropped", a.why, [])
            dropped.append(ident)
    lines[1:close] = head
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("".join(lines))
    return "abandoned: %s; dropped %s" % (today, ", ".join(dropped) or "nothing")


def cmd_consolidate(root, a, task, sources_digest):
    """Write brief.md's generated blocks and stamp its date and the digest of its sources, or refuse and write nothing.

    `task` is a load of the task, `sources_digest(root)` status.py's. The ids are read once the blocks are
    written, so what an old block cites refuses nothing."""
    path = os.path.join(root, "brief.md")
    if not os.path.isfile(path):
        raise Refusal("brief.md does not exist yet: write it from templates/brief.md first")
    raw = task.model.raw(path)
    nl = brief.line_ending(raw)
    lines = raw.splitlines(True)
    close = ye.header_end(lines)
    if close is None:
        raise Refusal("brief.md has no YAML header")
    if close == -1:
        raise Refusal("brief.md header is not closed")
    head = [line.replace("\r\n", "\n") for line in lines[1:close]]  # ye edits LF lines
    ye.put(head, "date", yamlio.today())
    ye.put(head, "sources", {g: ye.Quoted(h) for g, h in sources_digest(root).items()}, after="date")
    lines[1:close] = [line.replace("\n", nl) for line in head]
    text, problems = brief.write_blocks(task, "".join(lines))
    problems = problems or checks.dead_citations(task, text)
    if problems:
        raise Refusal("brief.md was not written:\n%s" % "\n".join("- %s" % p for p in problems))
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return "brief.md date %s, sources stamped" % yamlio.today()
