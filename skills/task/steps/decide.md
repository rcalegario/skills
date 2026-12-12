# decide

Work the decision tree in **rounds**. The **frontier** is every `open` or `proposed` decision whose `born_from` decisions are all `decided` and that waits on no spike. A round asks the whole frontier at once, in the **question** format, then waits. A question whose answer depends on another still open in this round waits for the next round.

After each answer, in the same turn:

- write it with `task.py decide D-nn` (`--proposed` when someone in `discuss_with` other than the user must confirm; `--pr-note` when the PR must mention it); then by hand set the `title` to the choice, add the chosen and dropped `options` (in the shape of `<skill-dir>/templates/decision.yaml`) and the `context` ids the question used, and run `status.py`;
- create the child decisions the answer opens with `task.py new decision --born-from`, and the facts it needed in `context/`. Every new decision takes `--discuss-with`: `me` when only the user decides, the person or team who must confirm otherwise;
- when the answer says how the request was read, write it in the item's `comment` of `acs.yaml`, or in a decision when there was a real alternative;
- add the actions with other people with `task.py new pending`;
- for an improvement the task does not need, propose a follow-up and, on a yes, record it with `task.py new follow-up`;
- `task.py journal`, commit.

When a question needs an experiment to answer (a combination nobody has tried, a behaviour only a real environment shows), propose a spike in the round instead of a choice (the spike answer of the **question** format). On a yes, set the decision `proposed` with the hypothesis in `decision`, and write the spike from `<skill-dir>/templates/validation.yaml` with `decides: [D-nn]`, the paths to compare in `how` and what to record. Its children wait until the spike settles it.

A new question raised at any step is a new decision: place it in the tree (requirement root, or `born_from`) and ask it in the next round. When a decision changes course, supersede it (`format.md`, Decisions).

Done when the frontier is empty, or every remaining decision waits on someone in `discuss_with` other than the user (each with a pending item) or on a spike.
