"""The text report status.py prints, rendered from the task's collected state.

render() reads no task file and not the Task. The compact report needs only collect()'s plain data; the full
one also takes the two things collect() does not carry, the status of each decision and validation by id, and
every root each requirement names (collect() keeps the first). Loaded by status.py by its file path as
task_report."""
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

from lib import modules  # noqa: E402

task_route = modules.load(os.path.join(HERE, "route.py"), "task_route")
task_step = modules.load(os.path.join(HERE, "step.py"), "task_step")


def agenda_lines(agenda):
    """The agenda as one line per entry, by person: the Agenda of the report and the open-items block of the brief."""
    out = {}
    for who, entries in agenda.items():
        for e in entries:
            if e["kind"] == "pending":
                line = "%s (pending) %s" % (e["id"], e["title"])
            else:
                line = "%s (%s) %s" % (e["id"], e["status"], e["title"])
                if e["awaits"]:
                    line += " - awaiting spike %s" % ", ".join(e["awaits"])
            out.setdefault(who, []).append(" ".join(line.split()))
    return out


def render(state, statuses, roots, full=False):
    """The report: the compact one by default, every row with full.

    state is collect(); statuses is {decision or validation id: its status}, a missing id being unknown;
    roots lists, for each entry of state["requirements"] in order, the root decisions it names."""
    if full:
        return render_full(state, statuses, roots)
    return render_compact(state)


def render_compact(state):
    """Step, one summary line, the open requirements grouped by status and Missing, the open features,
    then spikes, agenda and follow-ups without blank lines."""
    out = [step_line(state["step"]), "", summary_line(state)]
    prs = ["%s (%s)" % (f["id"], f["status"]) for f in state["features"] if task_step.pr_feature(f)]
    if prs:
        out.append("PRs: " + ", ".join(prs))
    lines = open_lines(state)
    if lines:
        out += ["# Open"] + lines
    out += spike_block(state["spikes"], gap=False)
    out += agenda_block({who: [dict(e, title=short(e["title"])) for e in entries]
                         for who, entries in state["agenda"].items()}, gap=False)
    out += follow_up_block([dict(f, text=short(f.get("text"))) for f in state["follow_ups"]], gap=False)
    return "\n".join(out)


def step_line(step):
    """The step, its reason and the file it reads; build also names the /flow step file."""
    return "Step: %s - %s · %s" % (step["step"], step["reason"], task_route.follow(step))


def summary_line(state):
    """Items and requirements concluded, and features done, out of each total; no Features without features."""
    items = [i for i in state["items"] if i["status"] != "dropped"]
    reqs, feats = state["requirements"], [f for f in state["features"] if not task_step.pr_feature(f)]
    parts = ["Items %d/%d concluded" % (sum(i["status"] == "concluded" for i in items), len(items)),
             "Requirements %d/%d concluded" % (sum(r["status"] == "concluded" for r in reqs), len(reqs))]
    if feats:
        parts.append("Features %d/%d done" % (sum(f["status"] == "done" for f in feats), len(feats)))
    return " · ".join(parts)


def open_lines(state):
    """One line per group of open requirements sharing status and Missing, then one per feature not done."""
    groups = {}
    for req in state["requirements"]:
        if req["status"] != "concluded":
            missing = "; ".join(m["text"] for m in req["missing"])
            groups.setdefault((req["status"], missing), []).append(req["id"])
    lines = ["- %s (%s)%s" % (", ".join(ids), st, ": " + missing if missing else "")
             for (st, missing), ids in groups.items()]
    return lines + ["- %s (%s)" % (f["id"], f["status"]) for f in state["features"]
                    if f["status"] != "done" and not task_step.pr_feature(f)]


def warning_lines(warnings):
    """One line per warning text, the prefixes before its first ': ' joined in order of first appearance."""
    groups = {}
    for w in warnings:
        prefix, sep, text = w.partition(": ")
        groups.setdefault(text if sep else w, []).append(prefix if sep else None)
    return ["- %s: %s" % (", ".join(p), text) if p[0] else "- %s" % text for text, p in groups.items()]


def short(title, width=80):
    """The title on one line, cut to width characters plus an ellipsis; --find locates the entry."""
    text = " ".join(str(title or "").split())
    return text if len(text) <= width else text[:width] + "…"


def spike_block(spikes, gap):
    """The Spikes table; gap puts the full report's blank lines around its heading."""
    if not spikes:
        return []
    rows = ["| %s | %s | %s | %s | %s |" % (s["id"], s["status"], s["where"] or "-",
                                           ", ".join(s["decides"]), ", ".join(s["blocks"]) or "-") for s in spikes]
    heading = "\n# Spikes\n" if gap else "# Spikes"
    return [heading, "| Spike | Status | Where | Decides | Blocks features |", "|---|---|---|---|---|"] + rows


def agenda_block(agenda, gap):
    """The Agenda by person; gap puts the full report's blank lines around the heading and after each person."""
    lines = agenda_lines(agenda)
    if not lines:
        return []
    out = ["\n# Agenda\n" if gap else "# Agenda"]
    for who in sorted(lines):
        out.append("**%s**" % who)
        out += ["- %s" % line for line in lines[who]]
        if gap:
            out.append("")
    return out


def follow_up_block(follow_ups, gap):
    """The open follow-ups, apart from the Agenda since they hold nothing; gap as in the Agenda.
    One with no id or text still shows: the checks say what it lacks."""
    if not follow_ups:
        return []
    return ["\n# Follow-ups\n" if gap else "# Follow-ups"] + [
        "- %s %s" % (f.get("id") or "(no id)", " ".join(str(f.get("text") or "(no text)").split())) for f in follow_ups]


def render_full(state, statuses, roots):
    """Every item, requirement and feature, with the spikes, the agenda and the follow-ups."""
    out = [step_line(state["step"]) + "\n"]
    out.append("# Items\n")
    out.append("| Item | Status | Requirements | Decisions decided | Validations passed |")
    out.append("|---|---|---|---|---|")
    req_lines = []
    # collect() lists the requirements of each item not dropped, in item order
    queue = iter(zip(state["requirements"], roots))
    for item in state["items"]:
        if item["status"] == "dropped":
            continue
        ds, vs = set(), set()
        for req, mine in [next(queue) for _ in item["requirements"]]:
            tree = req["tree"]
            ds |= set(tree)
            vs |= {v["id"] for v in req["validations"]}
            waiting = ["%s (%s)" % (d, statuses.get(d)) for d in tree if statuses.get(d) != "decided"]
            children = [d for d in tree if d not in mine]
            vtxt = ", ".join("%s (%s)" % (v["id"], statuses.get(v["id"], "?")) for v in req["validations"])
            missing = "; ".join(m["text"] for m in req["missing"]) or "-"
            req_lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                req["id"], req["status"], ", ".join(mine) or "-",
                ", ".join(children) or "-", ", ".join(waiting) or "-", vtxt or "-", missing))
        n_dec = sum(1 for d in ds if statuses.get(d) == "decided")
        n_val = sum(1 for v in vs if statuses.get(v) == "passed")
        out.append("| %s | %s | %d | %d/%d | %d/%d |" % (
            item["id"], item["status"], len(item["requirements"]), n_dec, len(ds), n_val, len(vs)))
    out.append("\n# Requirements\n")
    out.append("| Requirement | Status | Root | Children | Not decided | Validations | Missing |")
    out.append("|---|---|---|---|---|---|---|")
    out += req_lines
    if state["features"]:
        out.append("\n# Features\n")
        out.append("| Feature | Status | Decisions | Validations |")
        out.append("|---|---|---|---|")
        for feat in state["features"]:
            out.append("| %s | %s | %s | %s |" % (feat["id"], feat["status"],
                                                 ", ".join(feat["decisions"]) or "-",
                                                 ", ".join(feat["validations"]) or "-"))
    out += spike_block(state["spikes"], gap=True)
    out += agenda_block(state["agenda"], gap=True)
    out += follow_up_block(state["follow_ups"], gap=True)
    return "\n".join(out)
