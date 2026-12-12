"""step.py - the /task step to take next, and who it waits on.

step() reads the status.Task facade it is given after its checks ran, and returns the first bar not
met in the order of ../docs/step.md. unproven() is the one rule for an item the PR may
not leave silent: the review step and the pr gate (gates.py) both read it. Loaded by status.py by
its file path as `task_step`.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

from lib import modules  # noqa: E402
from lib.yamlio import as_list  # noqa: E402

task_brief = modules.load(os.path.join(HERE, "brief.py"), "task_brief")
task_derive = modules.load(os.path.join(HERE, "derive.py"), "task_derive")
flow_roadmap = modules.load(os.path.join(HERE, "..", "..", "flow", "scripts", "roadmap.py"), "flow_roadmap")

# Steps whose next action is always the user's, whoever its blockers wait on (docs/step.md).
ALWAYS_YOURS = ("consolidate", "plan", "build", "pr", "finish", "close")

# The file each step reads, relative to this skill; FLOW_FILES relative to the flow skill.
STEP_FILES = {
    "decide": "steps/decide.md", "consolidate": "steps/consolidate.md", "plan": "steps/plan.md",
    "spike": "steps/spike.md", "build": "steps/plan.md", "review": "steps/review.md", "pr": "steps/pr.md",
    "merge": "steps/finish.md", "finish": "steps/finish.md", "close": "steps/close.md",
}
FLOW_FILES = {"build": "steps/build.md"}


def pr_note(entry):
    """The pr_note of an item or decision, stripped; "" when it has none."""
    return str(entry.get("pr_note") or "").strip()


def unproven(task):
    """(item, status) of each active item neither concluded nor carrying a pr_note."""
    out = []
    for item in task.active_items():
        state = task.item_status(item)
        if state != "concluded" and not pr_note(item):
            out.append((item, state))
    return out


def open_refs(task):
    """The ids in the refs of the open pending items."""
    return {str(r) for p in task_derive.open_entries(task.pending) for r in as_list(p.get("refs"))}


def waits(task, ident, in_pending):
    """Whether the entity ident waits on someone else: it is in the refs of an open pending item
    (in_pending), or it is a proposed decision whose discuss_with names only others than me."""
    if ident in in_pending:
        return True
    dec = task.decisions.get(ident)
    if isinstance(dec, dict) and dec.get("status") == "proposed":
        who = [str(w) for w in as_list(dec.get("discuss_with"))]
        return bool(who) and "me" not in who
    return False


def item_waits(task, ident, in_pending):
    """Whether everything missing() lists for the requirements of item ident waits on someone else."""
    item = next((i for i in task.active_items() if i.get("id") == ident), {})
    entries = [m for req in as_list(item.get("requirements")) for m in task.missing(req)]
    return bool(entries) and all(m["id"] is not None and waits(task, str(m["id"]), in_pending) for m in entries)


def milestone_pr(task):
    """(milestone id, feature folders) of the milestone PR due before the build goes on, or None.

    Only a done milestone with a mergeable_alone, followed by a milestone not done, opens one; it carries
    the done features of it and of every milestone before it that have no PR and whose repo takes PRs."""
    data = task.model.load(task.path(".specs", "roadmap.yaml"), {}) or {}
    if not isinstance(data, dict):
        return None
    links = flow_roadmap.links_of(task.features)
    local = {str(r.get("name")) for r in task.repos() if r.get("merge") == "local"}
    milestones = flow_roadmap.statuses(data, flow_roadmap.linked_statuses(links))
    due = []
    for i, (milestone, features, state) in enumerate(milestones):
        if state != "done":
            return None
        for feature, _ in features:
            for folder, _ in links.get(str(feature["id"]), []):
                f = task.features[folder]
                if not f.get("pr") and str(f.get("repo")) not in local:
                    due.append(folder)
        later = [s for _, _, s in milestones[i + 1:]]
        if str(milestone.get("mergeable_alone") or "").strip() and any(s != "done" for s in later) and due:
            return str(milestone.get("id")), due
    return None


def next_command(task, slug):
    """The command that opens the next session: on a build step the feature it starts on, else the step."""
    current = step(task)["step"]
    if current != "build":
        return "/task %s %s" % (slug, current)
    links = flow_roadmap.links_of(task.features)
    linked = flow_roadmap.linked_statuses(links)
    started = [rid for rid in task.roadmap if linked.get(rid) not in (None, "done")]
    started += [name for name, f in task.features.items() if f.get("roadmap") is None and f.get("status") != "done"]
    data = task.model.load(task.path(".specs", "roadmap.yaml"), {}) or {}
    ready = flow_roadmap.ready(data, links) if isinstance(data, dict) else []
    return " ".join(["/task", slug] + (started + ready)[:1])


def step(task):
    """The /task step to take next: the first bar not met, in the order of docs/step.md.

    Besides the reason the CLI prints, it returns the entities holding the step as data
    (blockers: {id, kind, state, waiting}) and whether the next action is the user's (your_turn);
    the reason is worded from the same blockers, so the two cannot disagree."""
    in_pending = open_refs(task)

    def blocker(ident, kind, state):
        waiting = waits(task, ident, in_pending) or (kind == "item" and item_waits(task, ident, in_pending))
        return {"id": ident, "kind": kind, "state": state, "waiting": waiting}

    def at(name, blockers, reason):
        turn = bool(task.failures) or name in ALWAYS_YOURS or any(not b["waiting"] for b in blockers)
        return {"step": name, "reason": reason, "read": STEP_FILES[name], "flow": FLOW_FILES.get(name),
                "blockers": blockers, "your_turn": turn}

    def each(blockers, template):
        """One phrase per blocker, template filled with its id and state, joined by commas."""
        return ", ".join(template % (b["id"], b["state"]) for b in blockers)

    if task.readme().get("abandoned"):
        worktrees = [blocker(str(r.get("name")), "repo", "worktree") for r in task.repos() if r.get("worktree")]
        if worktrees:
            return at("finish", worktrees, "abandoned; worktrees remain: %s" % ", ".join(b["id"] for b in worktrees))
        return at("close", [], "abandoned; no repo has a worktree")

    undecided = [blocker(d, "decision", dec.get("status")) for d, dec in task.decisions.items()
                 if dec.get("status") in ("open", "proposed") and not task.spikes_of(d) and d not in in_pending]
    if undecided:
        return at("decide", undecided, each(undecided, "%s is %s"))

    if not os.path.isfile(task.path("brief.md")):
        return at("consolidate", [blocker("brief.md", "brief", "missing")], "no brief.md")
    stamped = task.model.frontmatter(task.path("brief.md"))
    brief_date = stamped.get("date")
    if not brief_date or not re.match(r"\d{4}-\d{2}-\d{2}$", str(brief_date)):
        return at("consolidate", [blocker("brief.md", "brief", "no-date")], "brief.md has no date")
    sources = stamped.get("sources")
    if not isinstance(sources, dict) or not sources:
        return at("consolidate", [blocker("brief.md", "brief", "no-sources")], "brief.md has no sources")
    current = task_brief.sources_digest(task.model)
    changed = [blocker(g, "source", "changed") for g in task_brief.SOURCE_GROUPS if str(sources.get(g)) != current[g]]
    if changed:
        return at("consolidate", changed, "%s changed after brief.md" % ", ".join(b["id"] for b in changed))

    if not os.path.isfile(task.path(".specs", "roadmap.yaml")) and not task.features:  # an S feature has no roadmap
        return at("plan", [blocker("roadmap.yaml", "roadmap", "missing")], "no .specs/roadmap.yaml")

    feature_status = {rid: f.get("status") for rid, f in task.roadmap.items()}
    feature_status.update({name: f.get("status") for name, f in task.features.items()})
    spikes, blocked = [], []
    for v, val in task.blocking_spikes():
        feats = [f for f in task.blocked_features(val) if feature_status.get(f) != "done"]
        if feats:
            spikes.append(blocker(v, "spike", val.get("status")))
            blocked.append("%s blocks %s" % (v, ", ".join(feats)))
    if spikes:
        return at("spike", spikes, "; ".join(blocked))

    due = milestone_pr(task)
    if due:
        milestone, folders = due
        prs = [blocker(name, "feature", "no-pr") for name in folders]
        return at("pr", prs, "%s is done and has no PR: %s" % (milestone, ", ".join(b["id"] for b in prs)))

    linked = {str(f.get("roadmap")) for f in task.features.values() if f.get("roadmap") is not None}
    building = [blocker(name, "feature", f.get("status")) for name, f in task.features.items()
                if f.get("status") != "done"]
    building += [blocker(rid, "feature", f.get("status") or "planned") for rid, f in task.roadmap.items()
                 if rid not in linked and f.get("status") != "done"]
    if building:
        return at("build", building, each(building, "%s is %s"))

    held = [blocker(item.get("id"), "item", state) for item, state in unproven(task)]
    if held:
        return at("review", held, each(held, "%s is %s and has no pr_note"))

    repos = task.repos()
    worktrees = [blocker(str(r.get("name")), "repo", "worktree") for r in repos if r.get("worktree")]
    if repos and not worktrees:
        return at("close", [], "no repo has a worktree")

    if repos and all(r.get("merged") for r in repos):
        return at("finish", worktrees, "every repo is merged; worktrees remain: %s"
                  % ", ".join(b["id"] for b in worktrees))

    no_pr = [blocker(name, "feature", "no-pr") for name, f in task.features.items() if not f.get("pr")]
    if no_pr:
        return at("pr", no_pr, "%s has no PR" % ", ".join(b["id"] for b in no_pr))

    with_pr = {str(f.get("repo")) for f in task.features.values() if f.get("pr")}
    unmerged = []
    for r in repos:
        if not r.get("merged"):
            b = blocker(str(r.get("name")), "repo", "unmerged")
            b["waiting"] = b["waiting"] or b["id"] in with_pr  # an open PR waits on its reviewer
            unmerged.append(b)
    if unmerged:
        return at("merge", unmerged, "every feature has a PR; not merged: %s" % ", ".join(b["id"] for b in unmerged))
    return at("finish", worktrees, "every feature has a PR; worktrees remain: %s"
              % (", ".join(b["id"] for b in worktrees) or "none listed"))
