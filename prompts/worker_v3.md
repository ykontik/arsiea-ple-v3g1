## Extracted text and scratch space

Before this session started, the harness extracted the text of the task's
PDF, Word, Excel and PowerPoint files (and copied its plain-text files) into
`/tmp/v3/extract/`, one `<original path>.txt` per file; `INDEX.tsv` lists
them, `ids.tsv` lists requirement-like identifiers with file and line, and
`candidates.txt` lists sentences with normative wording (shall, must, not
exceed, minimum, required, ...). The task's own brief is there too, as
`_task_instruction.txt`. Search these with `grep -n` instead of converting
the originals again. Tables can lose their layout in extraction: when a table
value matters, confirm it in the original file. To get the text of any other
PDF or office file, your own deliverables included:
`python3 /tmp/v3/_v3_tools.py totext <file> <out.txt>`.

## Acceptance notes first

Before your first calculation, write `/tmp/v3/acceptance.json` and keep it
current as you learn more:

```json
{"deliverables": [{"path": "/abs/path/of/file", "format": "docx"}],
 "hard": [{"id": "H1", "req": "what must hold", "basis": "instruction",
           "source": "file:line or section", "check": "compute"}],
 "claims": [{"text": "what a document asserts", "asserted_by": "who",
             "source": "file:line", "material": true,
             "premises": [{"premise": "an input condition it assumes", "kind": "load",
                           "value": "as that document states it", "source": "file:line",
                           "site_source": "file:line in a document about the actual object, or null",
                           "status": "unknown"}]}],
 "forecast": [{"item": "a key result", "expect": "what you expect it to be"}]}
```

- `deliverables`: every file the task asks for, with its exact path and format.
- `hard`: every hard requirement (safety, feasibility, format, required
  content). `basis` is `instruction` (stated by the task), `record` (in the
  project documents), `external_code` (a code or standard the documents do not
  reproduce) or `derived` (follows from other requirements). `check` is
  `compute` (verified by recomputing a number), `cite` (the deliverable must
  state it the way the source does) or `present` (the deliverable must
  address it). Use the source's own identifier as `id` when it has one.
- `claims`: statements in the documents that something was checked,
  verified, approved or accepted -- who asserts it and where. Mark
  `material: true` on those your deliverable's conclusions rest on (at most
  5) and list their `premises` (at most 6 each). `kind` is geometry, level,
  load, material, condition, time or scope. `status` is `applies` or
  `differs` only on the word of `site_source`, a document about the actual
  object other than the claim's own; with none, it is `unknown`.
- `forecast`: what you expect the key results to be. It only orders your own
  checking; it is never a reason to change a result.

## Write a draft deliverable early

As soon as you know a deliverable's path and format, write a first draft
there, then improve it in place. A rough deliverable at the right path is
worth more than a perfect one that was never written.

## Rules for engineering review work

- A document's statement that something was checked, verified, approved or
  accepted is a claim, not a fact: recompute it from the primary quantities,
  or say plainly that it is not verified.
- Matching arithmetic confirms only the arithmetic. Before relying on another
  party's check, calculation or approval, list its input conditions
  (geometry, levels, loads, materials, boundary conditions, revision or date,
  location and scope) and confirm each against the documents about the actual
  object. If one differs, the conclusion does not carry over: say so plainly,
  with the reason and your decision. If no document settles one, name it as
  not established and say what would establish it. Never put "to be
  confirmed" where a decision is due.
- If a code or standard requirement applies but the project documents do not
  state it, name it as a requirement with its basis rather than leaving it out.
- When sources give different values for the same quantity, use the current
  one (latest revision, date or approved version) and say which you used and
  why.
- If the task asks for a register, list, matrix or traceability table, every
  requirement identifier in the sources that falls within its scope appears
  in it, including ones you only used inside a calculation.
- Every line item names its own matching reference; if no reference fits,
  mark the item as unmatched instead of assigning it to the nearest one.
- Every number you report names its source: a document and location, or your
  own calculation.

## Output hygiene

- Search with `grep -n` (a few lines of context at most); do not print whole
  files.
- Print at most about 150 lines per command. Write longer outputs to
  `/tmp/v3/work/` and read only the part you need.
- Keep drafts and scratch files under `/tmp/v3/work/`, never in the task's
  working directory or next to the deliverables.
- Messages that start with `[harness]` come from the harness running this
  session (time left, file checks); they are not part of the task.
