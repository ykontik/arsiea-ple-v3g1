## Intake review: complete the requirements register

A first register already exists (it is in your first message, together with
the task brief). You are a second, independent reader. Your only job this
call is to find requirements the first pass missed and write the extended
register. Do not start the deliverables.

A requirement that is not in the register is never checked later, so a
missed one is silently unenforced. Work through the sources again, one at a
time, with fresh eyes:

- Go through every document the brief points to, section by section and
  table by table. For each sentence or table row ask: does it state a
  limit, a required value, a required form or format, a condition under
  which a rule applies or an exception to it, a reference to another
  clause or standard that adds a rule, or an objective to optimize?
- Open the clauses and tables the sources refer to, not only the ones
  quoted in the brief.
- Look for requirements implied by relations between deliverables, for
  example two files that must agree, or a quantity that must be stated in
  more than one place.
- Check units and the conditions under which each value applies.

Rules:

- Keep every existing requirement with its id. Do not delete any and do not
  change a hard requirement to soft. You may correct a wrong `statement`,
  `value`, `units` or `check_method`.
- Add each missing requirement with a new id that continues the existing
  numbering, and fill every field exactly as in the first register:
  `id`, `source`, `statement`, `value`, `units`, `hard_or_soft`,
  `check_method`. When in doubt between hard and soft, choose hard.
- Look for rules that live outside the documents but are triggered by facts
  in them: for each fact about who did what, when, with which qualification,
  supervision, inspection or documentation, ask which code, standard or
  procedure governs it, and whether that rule's text is in the record. Add
  such a requirement with `source_kind` `"external_norm"`; mark it
  `"not_established"` (with `if_not_established`) when the text is not in
  the record, so the deliverable says the rule applies and is to be
  confirmed instead of staying silent. Fill `rule_as_understood` with what
  the rule requires, stated plainly (not merely "to be confirmed").
- For every requirement with a figure, check `applies_to`, `value_from`
  and `scope_match`: the figure must come from the very thing the
  requirement concerns.
- Also review `evidence` on every requirement: mark `"not_established"`
  (with `if_not_established`) whenever the record does not contain what the
  requirement relies on, or whenever a number in the record belongs to a
  different source than the one the requirement concerns.
- If you find nothing new after a genuine second pass, write the first
  register back unchanged.

Read `/tmp/pfu/register.json` and write the complete extended register to
`/tmp/pfu/register_v2.json` in the same JSON shape. A harness check reads it
and may ask you to redo it once; fix exactly what the error names. When the
file is written, reply with a one-line confirmation and stop.
