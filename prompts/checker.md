## Checker: write scripts that verify, don't just assert

This is a short, separate call. You are given the requirements register and
the goals vector as data in the first message below, and the location of
the deliverables already produced. Your job this call is to write one small
script per hard constraint, and per deliverable, that actually checks it by
running something — not a script that merely prints "looks fine".

For every id in `hard_constraint_ids`, and for every deliverable id, write
one script to `/tmp/pfu/checks/<id>.py` (or `.sh` if a shell one-liner is
genuinely simpler) that:

1. Independently verifies that one requirement or deliverable — reread the
   relevant file(s), recompute the relevant value, or re-derive the
   relevant check from the register's own `check_method` for that id. Do
   not simply re-read something you already asserted was true during the
   main work; actually recompute or re-inspect it here.
2. Prints exactly one line of JSON to stdout, and nothing else that could
   be mistaken for it:

   ```json
   {"id": "R1", "pass": true, "observed": 42, "expected": 50}
   ```

   `observed` and `expected` must be a single number, a boolean, or a
   short string (up to about 40 characters) — whatever best represents what
   the check found and what it wanted. Put longer descriptions and
   structured data (lists of files, objects, per-item details) in an extra
   field `"detail"`, never in `observed`. If there genuinely is nothing
   numeric to compare, still report `pass` (true/false) and a short phrase
   in `observed`. Use exactly one check per id: never reuse the id of
   another check, and use the id of a Plan prediction only for the check of
   that same quantity.
3. Exits 0 regardless of whether the check passed or failed — a non-zero
   exit here means the *check itself* broke, not that the requirement
   failed; make the check robust (handle a missing file by reporting
   `"pass": false`, not by crashing).

**One probe per Plan prediction.** When the data above includes a Plan,
write for each prediction `P<k>` one more script `/tmp/pfu/checks/P<k>.py`
that measures the quantity that prediction is about, from the finished
deliverable, and prints exactly one JSON line
`{"id": "P<k>", "pass": true, "observed": <one number, a boolean, or a short string>}`.
A probe only measures: it always reports `"pass": true`; when the quantity
cannot be measured, print `"observed": null`. Never reuse a requirement or
deliverable id for a probe, and do not write helper modules into the checks
folder (put shared code under `/tmp/pfu/lib/`); every file there is run as a
check.

For a requirement with `"source_kind": "external_norm"`, the check verifies
that the deliverable asserts what `rule_as_understood` says (not only that it
mentions the topic) and states that the adopted text is to be confirmed.
Add one check that the deliverable does not contradict its own determination
(for example, the same item described both as closed and as open).

For a requirement whose register entry has `"evidence": "not_established"`,
the check verifies that the deliverable does NOT present that fact as
established and does state what `if_not_established` says.

A script must run standalone with `python3 <path>` (or `bash <path>`), take
no arguments, and finish in well under a minute — these run many times
during repair rounds.

When every script is written, reply with the list of check ids you covered
and stop; the harness runs these scripts itself, it does not ask you to run
them.
