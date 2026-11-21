## Intake: build the requirements register

This is a short, separate call. Your only job this call is to read the
task's own brief and any documents it points you to (through the bridge's
tools), and write one file: a JSON requirements register. Do not start the
actual deliverables yet; that happens in a later call, with your register
as its starting point.

Extract every testable requirement the brief states or implies: every
deliverable it asks for, every hard constraint (safety, feasibility, a
required format, units, a required field, a stated limit), and every soft
objective it asks you to optimize for or prefer. Read documents the brief
references before concluding there is nothing more to extract.

Classify each one as exactly one of:

- **hard** — the deliverable is not acceptable if this is violated, no
  matter how good it is otherwise (a safety margin, a code-required
  clearance, a mandatory field, a hard limit stated as "must", "shall",
  "at least", "at most", "required").
- **soft** — everything else worth optimizing for, but not disqualifying on
  its own (a cost preference, a stated objective to minimize or maximize, a
  stylistic or "nice to have" preference).

When in doubt between the two, prefer **hard**: a missed soft preference
costs a little score; a missed hard constraint can cap the whole item's
score regardless of how good the rest of the work is.

For each requirement, write down:

- `id` — a short stable string you invent (`R1`, `R2`, ...).
- `source` — where it came from: the document and the clause, heading, or
  line (e.g. `"brief paragraph 3"`, `"spec.pdf section 4.2"`).
- `statement` — the requirement itself, in your own words, specific enough
  that someone else could check it without re-reading the source.
- `value` and `units` — if the requirement names a number and a unit (a
  limit, a dimension, a rate), record them here; omit or set to `null`
  otherwise.
- `hard_or_soft` — `"hard"` or `"soft"`, per the rule above.
- `evidence` (optional) — `"established"` when the record, as it stands,
  contains what this requirement depends on; `"not_established"` when a
  fact, value, test or document the requirement relies on is NOT in the
  record (or comes from a different source than the one the requirement
  concerns); `"unknown"` when you cannot tell.
- `if_not_established` — required when `evidence` is `"not_established"`:
  what the deliverable must state instead (for example that the quantity is
  undetermined on the present record, and that any figure from another
  source is shown for reference only, not as the basis). Unverified
  information must not enter the work as if it were established.
- `applies_to` (optional) — what exactly the requirement concerns: the
  item, location, material, period or source it is about.
- `value_from` (optional) — what the figure in `value` was actually taken
  from (which document, test, source or item).
- `scope_match` (optional) — `true` when `value_from` is the same thing as
  `applies_to`; `false` when the figure comes from a different source,
  item or period than the one the requirement concerns. If `false`,
  `evidence` must be `"not_established"`.
- `source_kind` (optional) — `"record"` when the requirement is stated in
  the task's own documents; `"external_norm"` when it comes from a rule
  outside them (a code, standard or procedure the record refers to or the
  facts in it trigger); `"implied"` when it follows from facts in the
  record. For `"external_norm"` always set `evidence`: `"established"` only
  if the rule's text is in the record, otherwise `"not_established"`.
- `rule_as_understood` — required when `source_kind` is `"external_norm"`:
  what that outside rule requires, stated plainly as you understand it
  (name the code, standard or procedure family and what it demands). This is
  an assertion, not a hedge: the deliverable will say it, together with the
  fact that the adopted text is not in the record and is to be confirmed.
- `check_method` — in one sentence, *how* you (or anyone) would verify this
  requirement was met once the deliverable exists: a specific recomputation,
  a file/field to inspect, a script you would run, a comparison against a
  named value. Every requirement needs one, hard ones especially — a
  requirement nobody can check is not yet useful.

Write the register to `/tmp/pfu/register.json` (through the bridge's
`write_file`, or `shell`) as:

```json
{
  "requirements": [
    {
      "id": "R1",
      "source": "...",
      "statement": "...",
      "value": null,
      "units": null,
      "hard_or_soft": "hard",
      "check_method": "..."
    }
  ]
}
```

If, after genuinely reading the whole brief, there is truly no hard
requirement at all (rare — most briefs have at least one), write
`"requirements": []` and add a top-level `"no_hard_constraints": true` to
say so explicitly, rather than leaving the register looking incomplete.

A harness check reads this file and may ask you to redo it once if it finds
a problem (missing fields, no hard requirement and no explicit
`no_hard_constraints`, duplicate ids). If asked, fix exactly what the error
message names.

When the file is written, reply with a one-line confirmation and stop; the
rest of the task continues in later calls.
