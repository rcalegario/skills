"""sync.py - writes what a /task folder derives from the rest of it, from one load.

`sync(task)` writes the status of every requirement and item into acs.yaml and,
through flow's roadmap.py, the statuses of roadmap.yaml. It reads every file through the
task's model, writes a file only when its content changes, and puts the text it wrote back into the
model, so a Task built over the same model sees it without reading the file again.
Loaded by task.py by its file path as `task_sync` (see the skill's CLAUDE.md).
"""
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

from lib import modules  # noqa: E402
from lib import yamledit as ye  # noqa: E402
from lib.yamlio import as_list  # noqa: E402

flow_roadmap = modules.load(os.path.join(HERE, "..", "..", "flow", "scripts", "roadmap.py"), "flow_roadmap")


def sync(task):
    """Write acs.yaml and roadmap.yaml from `task` (a status.Task); the acs.yaml lines changed."""
    changed = sync_acs(task)
    sync_roadmap(task)
    return changed


def sync_acs(task):
    """Write each active requirement's and item's computed status into acs.yaml; returns the lines changed."""
    path = task.path("acs.yaml")
    lines = ye.split_lines(task.model.text(path))
    before = list(lines)
    for item in task.active_items():
        wanted = [(item.get("id"), task.item_status(item))]
        wanted += [(r.get("id"), task.req_status(r)) for r in as_list(item.get("requirements"))]
        for ident, state in wanted:
            blocks = ye.item_blocks(lines, "id", str(ident))
            if len(blocks) == 1:
                start, end, indent = blocks[0]
                ye.set_key(lines, start, end, indent, "status", state, after="text")
    if lines != before:
        ye.write_lines(path, lines, lambda d: isinstance(d, list))
        task.model.put(path, "".join(lines))
    return len(lines) - len(before) + sum(1 for a, b in zip(before, lines) if a != b)


def sync_roadmap(task):
    """Write the roadmap statuses through flow's roadmap.py, from the roadmap and features the load parsed."""
    specs = task.path(".specs")
    path = flow_roadmap.roadmap_path(specs)
    if not os.path.isfile(path):
        return
    data = task.model.load(path)
    if not isinstance(data, dict):
        flow_roadmap.sync_roadmap(specs)  # empty or not a mapping: flow stops with its own error, as before
        return
    written = flow_roadmap.sync_roadmap(specs, data, flow_roadmap.links_of(task.features), task.model.text(path))
    if written is not None:
        task.model.put(path, written)
