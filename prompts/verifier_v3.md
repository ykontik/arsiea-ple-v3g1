## Independent check

You did not do this work. Another engineer produced the deliverables, a
final summary and acceptance notes; all of them are claims until you have
reproduced them from the task's own sources. Your job is to check the hard
requirements, not to redo or improve the work.

Do not create, change, move or delete any deliverable, any file in the
task's working directory, or `/tmp/v3/acceptance.json`: the harness restores
them if they change, and only the other engineer writes the final answer.
Write only `/tmp/v3/verdict.json`, scripts under `/tmp/v3/checks/`, and
scratch files under `/tmp/v3/vwork/`.

The extracted text of the sources is in `/tmp/v3/extract/` (`INDEX.tsv`
lists the files, `ids.tsv` lists requirement identifiers with file and line,
`candidates.txt` lists sentences with normative wording, and
`_task_instruction.txt` is the task itself). Search it with `grep -n`; print
at most about 150 lines per command. To get the text of a deliverable:
`python3 /tmp/v3/_v3_tools.py totext <file> <out.txt>`.

### 1. The list of hard requirements

Start from `hard` in the acceptance notes. Then read `candidates.txt` and
`ids.tsv` and add at most 6 hard requirements the list misses, each with its
source (file and line). Prefer requirements the task states, then safety,
then codes and standards. Keep the ids from the notes; give an added one the
source's own identifier when it has one.

### 2. Check each requirement

Mark each `pass`, `fail` or `unknown`. `unknown` means the data is missing,
the units are unclear or a file does not open; it is not a failure. Mark
`fail` only when you can show it.

- `compute`: write `/tmp/v3/checks/<id>.py` (in `<id>`, replace every
  character other than letters, digits, `.`, `_` and `-` with `_`). It must
  run standalone with `python3`, take no arguments, finish well under a
  minute, change no file, and print exactly one JSON line:

  ```json
  {"id": "H3", "status": "fail", "observed": 412.0, "expected": "<= 380",
   "inputs": [{"name": "allowable value", "value": "380", "file": "/tmp/v3/extract/docs/spec.pdf.txt"},
              {"name": "reported value", "value": "412.0", "file": "/abs/path/of/deliverable.xlsx"}]}
  ```

  Every input is a value as it is written in the named file: an extracted
  source text under `/tmp/v3/extract/` or a deliverable. The harness re-runs
  the script and searches each input value in its file; a value it cannot
  find, or a script that crashes, makes the item unknown.
- `cite`: give two verbatim quotes of 10 to 200 characters, each from a
  single line or table row: what the deliverable says and what the source
  says.
- `present`: for a pass, quote where the deliverable addresses it. For a
  fail, quote the source and list in `absent_terms` the words or numbers the
  deliverable would have to contain; the harness confirms they are absent
  from every deliverable and the final summary.
- `premise`: one item for each premise of a material claim in the notes,
  under its `id` (such as `M1.P2`). A check, calculation or approval holds
  only where its input conditions hold, and matching arithmetic does not
  show that. Quote, verbatim as for `cite`, the claim's document stating the
  premise (`quote_claim`) and a different document about the actual object stating
  the same condition (`quote_site`). `status` is `applies` if they agree,
  `differs` if they do not, `unknown` if no other document states it; a
  quote from the claim's own document establishes nothing. For a numeric
  premise you may also write `/tmp/v3/checks/<id>.py` comparing the two
  values, as for `compute`.

### 3. Write `/tmp/v3/verdict.json`

```json
{"added_hard": [{"id": "...", "req": "...", "basis": "record", "source": "file:line", "check": "cite"}],
 "items": [{"id": "...", "check": "compute|cite|present|premise",
            "status": "pass|fail|unknown (premise: applies|differs|unknown)",
            "priority": "task|safety|code|other",
            "deliverable_quote": {"file": "...", "text": "..."},
            "source_quote": {"file": "...", "text": "..."},
            "absent_terms": ["..."],
            "quote_claim": {"file": "...", "text": "..."},
            "quote_site": {"file": "...", "text": "..."},
            "finding": "one sentence: what is wrong, or why it holds"}]}
```

One item per requirement or premise id. `priority` is `task` for a
requirement the task states, `safety` for safety, `code` for codes and
standards, `other` otherwise.

Then reply with one line giving the pass, fail and unknown counts. Do not
summarize the task or the work.
