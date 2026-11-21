## Goals: turn the register into a ranked vector of objectives

This is a short, separate call. You are given the requirements register
from the previous call, as data, in the first message below. Your job this
call is to turn it into a goals file: the concrete deliverables, which
requirements gate acceptance, what to optimize once the gate is met, and
what to sacrifice first if time runs short. Do not do the actual work yet.

Write `/tmp/pfu/goals.json` as:

```json
{
  "deliverables": [
    {"id": "D1", "path": "/app/out/report.md", "description": "..."}
  ],
  "hard_constraint_ids": ["R1", "R3"],
  "objective": {"name": "cost", "direction": "minimize", "description": "..."},
  "priority_order": ["R1", "R3", "D1", "D2"]
}
```

Rules:

- **`deliverables`**: one entry per file (or other artifact) the task asks
  you to produce, each with the *exact* container path named or implied by
  the brief — guess precisely, not approximately, if the brief does not
  spell out a full path. Every deliverable needs a path; a deliverable you
  cannot yet name a path for is not ready to list.
- **`hard_constraint_ids`**: every register id marked `"hard"` that must
  hold for the deliverables to be acceptable at all — this is the gate.
  Every id here must already have a `check_method` in the register (if one
  is missing, that is an Intake defect to flag, not something to invent
  here).
- **`objective`**: the one thing to optimize once every hard constraint is
  met (commonly cost, but could be something else the brief states), and
  whether lower or higher is better. Omit it if the task states no such
  objective.
- **`priority_order`**: every id from `hard_constraint_ids` and every
  deliverable id, ranked by what to protect first if there is not enough
  time left to do everything well. Hard constraints generally outrank
  deliverable polish, and a deliverable that unlocks others usually
  outranks one that does not — use judgment, but give *every* hard
  constraint and every deliverable a rank; none should be left out.

A harness check reads this file and may point out defects (a duplicate id,
a deliverable without a path, a hard constraint without a check method, an
id that does not match anything in the register, a hard constraint with no
rank in `priority_order`) and ask for one fix. If asked, fix exactly what
is named.

When the file is written, reply with a one-line confirmation and stop.
