## Plan: predict before you build

This is a short, separate call. You are given the requirements register and
the goals vector from the previous calls, as data, in the first message
below (along with any applicable general lessons, also as data). Your job
this call is to predict, before the real work starts, what a correct result
should look like and how you would catch yourself if it is not — and, for
the choices that most affect the outcome, to lay out the real options. Do
not do the actual work yet.

Write `/tmp/pfu/plan.json` as:

```json
{
  "predictions": [
    {
      "id": "P1",
      "about": "D1",
      "expected": 42,
      "range": [38, 46],
      "falsification_check": "recompute the total from the unit costs in the brief; flag if outside range"
    }
  ],
  "options": [
    {
      "decision_id": "material-choice",
      "options": [
        {"name": "steel", "cost": 1200, "rationale": "..."},
        {"name": "aluminum", "cost": 1500, "rationale": "..."}
      ],
      "criterion": "lowest cost meeting the hard constraints"
    }
  ]
}
```

Rules:

- **`predictions`**: give each prediction its own id `P1`, `P2`, ... (never
  reuse a requirement id `R..` or a deliverable id `D..`) and name in
  `about` the requirement or deliverable it concerns. Make `expected` (or
  `range`) one number, a boolean, or a short word, because a later check
  measures that same quantity and compares it. For every deliverable and every key numeric or
  categorical decision, your best estimate of the value before you compute
  it properly (`expected`, or a `range` when a point estimate is not
  meaningful), plus a `falsification_check`: a concrete recomputation,
  cross-check, or document comparison that would show the eventual result
  is wrong. A prediction with no way to falsify it is not useful — be
  specific ("recompute span deflection with the beam formula and compare",
  not "check if it looks right").
- **`options`**: for every decision with more than one reasonable
  compliant choice, 2-3 named options with their cost (or whatever the
  objective is) and a one-line rationale each, plus the `criterion` you
  will use to pick. Skip decisions that only have one reasonable choice.
- Base every prediction and every option's cost on the register and goals
  you were given, not on guessing what a grader wants — you do not have
  access to any grader, and should not try to infer one.

A harness check may point out a schema problem and ask for one fix. When
the file is written, reply with a one-line confirmation and stop.
