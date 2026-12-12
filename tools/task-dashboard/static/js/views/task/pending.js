// Pending tab, in two lists: the pending items, which the task still lacks, and the follow-ups, improvements for
// later that hold nothing. Every entry is folded, open ones first; unfolded, its refs, closing and link.
import {esc, chip} from "../../format.js";
import {fields, empty, section} from "./parts.js";

const byNumber = (a, b) => String(a.id).localeCompare(String(b.id), undefined, {numeric: true});

const entry = (e, head, pairs, L) => `<details class="entry" data-key="${esc(e.id)}"><summary><b>${esc(e.id)}</b>
      <span>${head}</span> ${chip(e.status)}</summary>
    ${fields(e, pairs, L)}</details>`;

const pendingItem = (p, L) => entry(p, `<b>${esc((p.with || []).join(", "))}</b> · ${esc(p.action)}`,
  [["Action", "action"], ["Refs", "refs"], ["Opened", "date"], ["Closed", "closed"], ["Deferred to", "deferred_to"],
   ["Link", "link"]], L);

const followUp = (f, L) => entry(f, esc(f.text),
  [["Text", "text"], ["Refs", "refs"], ["Opened", "date"], ["Closed", "closed"]], L);

function list(title, entries, item, none, L) {
  const open = e => e.status === "open" ? 0 : 1;
  const sorted = [...entries].sort((a, b) => open(a) - open(b) || byNumber(a, b));
  return section(title, sorted.length ? sorted.map(e => item(e, L)).join("") : empty(none));
}

export function render(d, L) {
  return list("Pending", d.pending, pendingItem, "No pending items.", L)
    + list("Follow-ups", d.follow_ups, followUp, "No follow-ups.", L);
}
