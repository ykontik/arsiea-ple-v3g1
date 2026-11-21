# Copyright 2026 the cc-opus-v2 contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""v3 tests (../DESIGN_V3_A_G.md section 5, "Этап 0"), synthetic, no model.

Covers: a crashed check is unknown; an untraced value is unknown; a regression
after the correction rolls back; Verifier edits are put back; no harness text
in the final message; the time and dollar caps fire; S0 is skipped without
its tools; G1 is UNKNOWN for an unsupported format or no declared path; G3
rolls back a correction it has no time left to re-check, and a partial
rollback is logged as one (v3 review). Plus
the budget math, the 6-addition cap, the priority order and the fact that
off/struct see none of it. Design 6a (premises of material claims):
self-confirmation and a quote about the object from the claim's own file are
unknown, `applies` without that quote is unknown, a `differs` reaches the
correction only with both quotes traced, the numeric mismatch is a logged
signal, the 5 x 6 caps, premise fails rank with safety, unproven premises
never start a correction, and the prompts carry no task data.

    python3 -I -B tests/test_v3.py -v        (serve parts need `websockets`)

`v3_tools.py` is exercised for real on temporary directories (as a
subprocess, with `-I -S` and an empty PATH where tools must be absent);
`serve`'s v3 flow runs against a fake session whose "container" is a dict
of files, with the model calls (`run_turn`) and the helper (`v3_tool`)
replaced by scripted fakes.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import pfu  # noqa: E402  pylint: disable=g-import-not-at-top
import v3_tools  # noqa: E402  pylint: disable=g-import-not-at-top

try:
  import serve  # noqa: E402  pylint: disable=g-import-not-at-top
  import taskbridge  # noqa: E402  pylint: disable=g-import-not-at-top
except ImportError:  # no websockets on this interpreter
  serve = None

TOOLS = os.path.join(HERE, "v3_tools.py")
W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S_NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R_NS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def make_docx(path, paragraphs, rows=()):
  body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
  for row in rows:
    cells = "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in row)
    body += f"<w:tbl><w:tr>{cells}</w:tr></w:tbl>"
  with zipfile.ZipFile(path, "w") as z:
    z.writestr("word/document.xml", f"<w:document {W_NS}><w:body>{body}</w:body></w:document>")


def make_xlsx(path):
  with zipfile.ZipFile(path, "w") as z:
    z.writestr("xl/workbook.xml", f'<workbook {S_NS} {R_NS}><sheets><sheet name="Calc" sheetId="1" r:id="rId1"/></sheets></workbook>')
    z.writestr("xl/_rels/workbook.xml.rels",
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="x" Target="worksheets/sheet1.xml"/></Relationships>')
    z.writestr("xl/sharedStrings.xml", f"<sst {S_NS}><si><t>Span</t></si><si><t>Depth minimum</t></si></sst>")
    z.writestr("xl/worksheets/sheet1.xml",
               f'<worksheet {S_NS}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1"><v>7.5</v></c></row>'
               f'<row r="2"><c r="A2" t="s"><v>1</v></c><c r="C2"><f>B1*2</f><v>15</v></c></row></sheetData></worksheet>')


def run_tool(command, args, env=None, isolated=False):
  """Runs v3_tools.py as the container would; returns (summary, full result, stdout)."""
  tmp = tempfile.mkdtemp()
  args = {**args, "out": os.path.join(tmp, "out.json"), "nonce": "n"}
  with open(os.path.join(tmp, "args.json"), "w") as f:
    json.dump(args, f)
  flags = ["-I", "-B", "-S"] if isolated else ["-I", "-B"]
  proc = subprocess.run([sys.executable, *flags, TOOLS, command, os.path.join(tmp, "args.json")],
                        capture_output=True, text=True, env=env, timeout=60)
  lines = [l for l in proc.stdout.splitlines() if l.strip()]
  summary = json.loads(lines[-1]) if lines else None
  with open(args["out"]) as f:
    full = json.load(f)
  shutil.rmtree(tmp, ignore_errors=True)
  return summary, full, proc.stdout


# ---------------------------------------------------------------------------
# Pure pfu functions.
# ---------------------------------------------------------------------------


class BudgetMathTest(unittest.TestCase):

  def test_usd_prices(self):
    self.assertAlmostEqual(pfu.usd_cost({"input_tokens": 1_000_000}), 4.0)
    # input_tokens already includes the cache reads (Session.usage convention)
    self.assertAlmostEqual(pfu.usd_cost({"input_tokens": 1_000_000, "cache_read_tokens": 1_000_000}), 0.20)
    self.assertAlmostEqual(pfu.usd_cost({"output_tokens": 1_000_000}), 20.0)

  def test_final_window_is_codex_formula(self):
    self.assertEqual(pfu.v3_final_window_sec(21600), 2160.0)
    self.assertEqual(pfu.v3_final_window_sec(1000), 250.0)  # 0.25 T caps the 300 s floor
    self.assertEqual(pfu.v3_final_window_sec(2000), 300.0)
    self.assertEqual(pfu.v3_final_window_sec(21600, override_sec=900), 900.0)

  def test_reserve_and_verifier_cap(self):
    self.assertEqual(pfu.v3_reserve_sec(21600), 2160.0)
    self.assertEqual(pfu.v3_reserve_sec(3600), 900.0)
    self.assertEqual(pfu.v3_verifier_cap_sec(900.0), 540.0)
    self.assertEqual(pfu.v3_verifier_cap_sec(5000.0), 1200.0)
    self.assertEqual(pfu.v3_wrapup_cap_sec(2160.0), 2100.0)

  def test_verifier_gate(self):
    self.assertTrue(pfu.v3_should_verify(5000.0, 2160.0, 3.0))
    self.assertFalse(pfu.v3_should_verify(2000.0, 2160.0, 3.0))
    self.assertFalse(pfu.v3_should_verify(5000.0, 2160.0, 7.0))
    self.assertTrue(pfu.v3_should_verify(None, 2160.0, 1.0))

  def test_modes(self):
    self.assertEqual(pfu.resolve_mode({"PFU_MODE": "v3a"}).name, "v3a")
    self.assertEqual(pfu.resolve_mode({"PFU_MODE": "V3G"}).name, "v3g")
    self.assertEqual(pfu.resolve_mode({"PFU_MODE": "v3x"}).name, "struct")
    self.assertEqual(pfu.resolve_mode({}).name, "struct")

  def test_time_note_goes_in_user_text(self):
    self.assertIn("about 12 minutes", pfu.v3_time_note(12 * 60 + 5))
    self.assertEqual(pfu.v3_time_note(None), "")


class GateAndFinalTest(unittest.TestCase):

  def test_g1_overall(self):
    self.assertEqual(pfu.g1_overall([]), "unknown")  # unknown paths: never a pass
    self.assertEqual(pfu.g1_overall([{"status": "pass"}, {"status": "unknown"}]), "unknown")
    self.assertEqual(pfu.g1_overall([{"status": "pass"}, {"status": "fail"}]), "fail")
    self.assertEqual(pfu.g1_overall([{"status": "pass"}]), "pass")

  def test_g1_not_worse_per_deliverable(self):
    def r(**statuses):
      return [{"path": p, "status": s} for p, s in statuses.items()]
    self.assertTrue(pfu.g1_not_worse(r(a="pass"), r(a="pass")))
    self.assertFalse(pfu.g1_not_worse(r(a="pass"), r(a="unknown")))
    self.assertFalse(pfu.g1_not_worse(r(a="unknown"), r(a="fail")))
    self.assertTrue(pfu.g1_not_worse(r(a="unknown"), r(a="unknown")))
    self.assertTrue(pfu.g1_not_worse(r(a="fail"), r(a="pass")))
    # a file that was already missing does not block a correction elsewhere...
    self.assertTrue(pfu.g1_not_worse(r(a="fail", b="pass"), r(a="fail", b="pass")))
    # ...but breaking a passing file is rejected even when the overall stays "fail"
    self.assertFalse(pfu.g1_not_worse(r(a="fail", b="pass"), r(a="fail", b="fail")))
    self.assertFalse(pfu.g1_not_worse(r(a="pass"), []))

  def test_acceptance_paths(self):
    doc = {"deliverables": [{"path": "out/a.docx", "format": "docx"}, {"path": "/app/out/a.docx"},
                            {"path": ""}, "junk"]}
    self.assertEqual(pfu.acceptance_deliverables(doc, "/app"), [{"path": "/app/out/a.docx", "format": "docx"}])
    self.assertEqual(pfu.acceptance_deliverables(None, "/app"), [])
    self.assertTrue(pfu.acceptance_errors({"hard": [{"id": "H1"}]}))  # req missing

  def test_merge_final(self):
    long = "Full summary. " * 60
    fresh = "Complete new summary " * 20
    self.assertEqual(pfu.v3_merge_final(long, fresh), fresh.strip())
    self.assertEqual(pfu.v3_merge_final(long, "Fixed the file."), long.strip() + "\n\nFixed the file.")
    self.assertEqual(pfu.v3_merge_final(long, ""), long.strip())
    self.assertEqual(pfu.v3_merge_final("", "x"), "x")


def traced_compute(rid, status, traced=True, **extra):
  return {"ran": True, "exit": 0, "result": {"id": rid, "status": status, "observed": 1, "expected": 2},
          "inputs": [{"name": "a", "value": "1", "traced": traced, "where": "/tmp/v3/extract/x.txt" if traced else None}],
          **extra}


class EvidenceDecisionTest(unittest.TestCase):

  def item(self, rid="H1", check="compute", status="fail", **kw):
    return {"id": rid, "check": check, "status": status, "priority": kw.pop("priority", "other"), **kw}

  def test_crashed_check_is_unknown(self):
    d = pfu.g2_decide(self.item(), {"ran": True, "exit": 1, "result": None, "inputs": []})
    self.assertEqual(d["status"], "unknown")
    self.assertIn("crashed", d["reason"])
    self.assertEqual(pfu.g2_decide(self.item(), {"ran": True, "timed_out": True, "result": None})["status"], "unknown")
    self.assertEqual(pfu.g2_decide(self.item(), {"ran": False, "error": "no check script"})["status"], "unknown")

  def test_untraced_value_is_unknown(self):
    d = pfu.g2_decide(self.item(), traced_compute("H1", "fail", traced=False))
    self.assertEqual(d["status"], "unknown")
    self.assertIn("not found", d["reason"])

  def test_no_inputs_is_unknown(self):
    facts = traced_compute("H1", "fail")
    facts["inputs"] = []
    self.assertEqual(pfu.g2_decide(self.item(), facts)["status"], "unknown")

  def test_rerun_decides_not_the_reviewer(self):
    self.assertEqual(pfu.g2_decide(self.item(status="pass"), traced_compute("H1", "fail"))["status"], "fail")
    self.assertEqual(pfu.g2_decide(self.item(status="fail"), traced_compute("H1", "pass"))["status"], "pass")
    self.assertEqual(pfu.g2_decide(self.item(), traced_compute("H1", "unknown"))["status"], "unknown")

  def test_cite_needs_both_quotes(self):
    item = self.item(check="cite")
    self.assertEqual(pfu.g2_decide(item, {"deliverable_quote_found": True, "source_quote_found": False})["status"], "unknown")
    self.assertEqual(pfu.g2_decide(item, {"deliverable_quote_found": True, "source_quote_found": True})["status"], "fail")

  def test_present_failure_needs_proven_absence(self):
    item = self.item(check="present", absent_terms=["x"])
    base = {"source_quote_found": True}
    self.assertEqual(pfu.g2_decide(item, {**base, "absent_terms": []})["status"], "unknown")
    self.assertEqual(pfu.g2_decide(item, {**base, "absent_terms": [{"term": "x", "found": True}]})["status"], "unknown")
    self.assertEqual(pfu.g2_decide(item, {**base, "absent_terms": [{"term": "x", "found": False}]})["status"], "fail")
    self.assertEqual(pfu.g2_decide(item, {"source_quote_found": False, "absent_terms": [{"term": "x", "found": False}]})["status"], "unknown")

  def test_reviewer_unknown_never_fails(self):
    self.assertEqual(pfu.g2_decide(self.item(check="cite", status="unknown"),
                                   {"deliverable_quote_found": True, "source_quote_found": True})["status"], "unknown")

  def test_selection_order_and_cap(self):
    decided = [{"id": f"O{i}", "status": "fail", "priority": "other"} for i in range(6)]
    decided += [{"id": "C1", "status": "fail", "priority": "code"},
                {"id": "S1", "status": "fail", "priority": "safety"},
                {"id": "T1", "status": "fail", "priority": "task"},
                {"id": "P1", "status": "pass", "priority": "task"},
                {"id": "U1", "status": "unknown", "priority": "task"}]
    selected = pfu.g2_select(decided)
    self.assertEqual(len(selected), 8)
    self.assertEqual([d["id"] for d in selected[:3]], ["T1", "S1", "C1"])

  def test_regressions_need_proof_on_both_sides(self):
    before = [{"id": "A", "status": "pass"}, {"id": "B", "status": "unknown"}, {"id": "C", "status": "fail"}]
    after = [{"id": "A", "status": "fail"}, {"id": "B", "status": "fail"}, {"id": "C", "status": "fail"}]
    self.assertEqual(pfu.g3_regressions(before, after), ["A"])
    self.assertEqual(pfu.g3_regressions(before, [{"id": "A", "status": "unknown"}]), [])

  def test_six_additions_and_unknown_ids(self):
    acceptance = {"hard": [{"id": "H1", "req": "r", "basis": "instruction"}, {"id": "H2", "req": "r", "basis": "external_code"}]}
    added = [{"id": f"A{i}", "req": "r", "source": "f:1"} for i in range(8)] + [{"id": "NOSRC", "req": "r"}]
    items = [{"id": i, "check": "compute"} for i in ["H1", "H2", "A0", "A5", "A6", "NOSRC", "ZZ", "H1"]]
    kept, stats = pfu.verdict_items({"added_hard": added, "items": items}, acceptance)
    self.assertEqual([k["id"] for k in kept], ["H1", "H2", "A0", "A5"])
    self.assertEqual(stats, {"added": 6, "added_over_cap": 2, "dropped": 4})
    self.assertEqual(kept[0]["priority"], "task")
    self.assertEqual(kept[1]["priority"], "code")

  def test_fail_text_carries_evidence_only(self):
    d = pfu.g2_decide({"id": "H1", "check": "compute", "req": "limit", "priority": "task", "finding": "over"},
                      traced_compute("H1", "fail"))
    text = pfu.v3_fail_text([d])
    self.assertIn("[H1]", text)
    self.assertIn("re-run by the harness", text)


# ---------------------------------------------------------------------------
# Design 6a: premises of material claims (synthetic data only).
# ---------------------------------------------------------------------------

CLAIM_Q = "The calculation assumes a height of 10 m for the design case."
SITE_Q = "The site record gives the height as 3 m at this location."


def premise_item(rid="M1.P1", status="differs", claim=True, site=True, **kw):
  item = {"id": rid, "check": "premise", "status": status, "priority": "safety", "req": "height (premise of: a check)"}
  if claim:
    item["quote_claim"] = {"file": "calc.pdf", "text": CLAIM_Q}
  if site:
    item["quote_site"] = {"file": "record.pdf", "text": SITE_Q}
  return {**item, **kw}


def premise_facts(claim=True, site=True, same=False):
  calc, record = "/tmp/v3/extract/calc.pdf.txt", "/tmp/v3/extract/record.pdf.txt"
  return {"claim_quote_found": claim, "claim_file": calc if claim else None,
          "site_quote_found": site, "site_file": (calc if same else record) if site else None,
          "site_same_file": bool(same and site and claim)}


class PremiseDecisionTest(unittest.TestCase):

  def test_acceptance_limits(self):
    claims = [{"text": f"claim {i}", "source": f"c{i}.pdf:1", "material": True,
               "premises": [{"premise": f"p{j}", "kind": "geometry"} for j in range(8)]} for i in range(7)]
    claims[0]["premises"].append({"kind": "load"})  # malformed: no premise text
    claims.append({"text": "background", "premises": [{"premise": "x"}]})  # not material
    doc = {"hard": [], "claims": claims}
    capped, premises, stats = pfu.acceptance_premises(doc)
    # kept 5 x 6; dropped: 3 on claim 1, 2 on each of claims 2-5, 8 on each over-cap claim, 1 not material
    self.assertEqual(stats, {"material": 7, "material_over_cap": 2, "premises": 30, "premises_dropped": 28})
    self.assertEqual([p["id"] for p in premises][:2] + [premises[-1]["id"]], ["M1.P1", "M1.P2", "M5.P6"])
    self.assertEqual(premises[0]["claim"], "claim 0")
    self.assertNotIn("material", capped["claims"][5])
    self.assertNotIn("premises", capped["claims"][5])
    self.assertNotIn("premises", capped["claims"][7])
    self.assertEqual(capped["claims"][0]["premises"][5]["id"], "M1.P6")
    self.assertEqual(len(doc["claims"][0]["premises"]), 9)  # the Worker's notes are not rewritten
    self.assertEqual(pfu.acceptance_premises(capped)[1], premises)  # same ids on the capped copy
    self.assertEqual(pfu.acceptance_premises(None),
                     (None, [], {"material": 0, "material_over_cap": 0, "premises": 0, "premises_dropped": 0}))

  def test_acceptance_schema_for_premises(self):
    good = {"claims": [{"text": "t", "material": True, "premises": [
        {"premise": "p", "kind": "level", "value": 1, "source": "a:1", "site_source": None, "status": "unknown"}]}]}
    self.assertEqual(pfu.acceptance_errors(good), [])
    bad = {"claims": [{"material": "yes", "premises": [{"kind": "colour", "status": "maybe"}]}]}
    self.assertEqual(len(pfu.acceptance_errors(bad)), 4)

  def test_verdict_items_take_premise_ids_from_the_notes(self):
    acceptance = {"hard": [{"id": "H1", "req": "r", "basis": "instruction"}],
                  "claims": [{"text": "a check holds", "material": True,
                              "premises": [{"premise": "height"}, {"premise": "load"}]}]}
    items = [{"id": "M1.P1", "check": "premise", "status": "differs", "priority": "other"},
             {"id": "M1.P2", "check": "cite"},      # a premise id: the harness sets the check type
             {"id": "M9.P1", "check": "premise"},   # no such premise
             {"id": "H1", "check": "premise"},      # not a premise id
             {"id": "H1", "check": "compute"}]
    kept, stats = pfu.verdict_items({"items": items}, acceptance)
    self.assertEqual([(k["id"], k["check"], k["priority"]) for k in kept],
                     [("M1.P1", "premise", "safety"), ("M1.P2", "premise", "safety"), ("H1", "compute", "task")])
    self.assertIn("height", kept[0]["req"])
    self.assertEqual(stats["dropped"], 2)

  def test_self_confirmation_is_unknown(self):
    d = pfu.g2_decide(premise_item(status="applies"), premise_facts(same=True))
    self.assertEqual(d["status"], "unknown")
    self.assertTrue(d["self_confirmed"])
    self.assertIn("self-confirmation", d["reason"])
    self.assertTrue(d["gap"])  # named to the Correction as not established, never as a failure
    d = pfu.g2_decide(premise_item(status="differs"), premise_facts(same=True))
    self.assertEqual((d["status"], d["gap"]), ("unknown", False))

  def test_applies_without_site_quote_is_unknown(self):
    d = pfu.g2_decide(premise_item(status="applies", site=False), premise_facts(site=False))
    self.assertEqual((d["status"], d["gap"]), ("unknown", True))
    self.assertIn("without a quote", d["reason"])
    d = pfu.g2_decide(premise_item(status="applies"), premise_facts(site=False))  # quoted, not found
    self.assertEqual((d["status"], d["gap"]), ("unknown", False))
    d = pfu.g2_decide(premise_item(status="applies"), premise_facts())
    self.assertEqual((d["status"], d["premise_status"]), ("pass", "applies"))

  def test_differs_goes_to_correction_only_with_both_quotes_traced(self):
    for item, facts in ((premise_item(), premise_facts(claim=False)),
                        (premise_item(), premise_facts(site=False)),
                        (premise_item(site=False), premise_facts(site=False)),
                        (premise_item(status="fail"), premise_facts(claim=False))):
      d = pfu.g2_decide(item, facts)
      self.assertEqual(d["status"], "unknown")
      self.assertEqual(pfu.g2_select([d]), [])
      self.assertEqual(pfu.g2_premise_gaps([d]), [])
    d = pfu.g2_decide(premise_item(), premise_facts())
    self.assertEqual((d["status"], d["premise_status"]), ("fail", "differs"))
    self.assertEqual(pfu.g2_select([d]), [d])

  def test_unknown_premise_is_a_gap_only_with_the_claim_quote(self):
    gap = pfu.g2_decide(premise_item(status="unknown", site=False), premise_facts(site=False))
    self.assertTrue(gap["gap"])
    self.assertEqual(pfu.g2_select([gap]), [])  # never a failure
    self.assertEqual(pfu.g2_premise_gaps([gap]), [gap])
    self.assertEqual(pfu.g2_premise_gaps([gap], max_n=0), [])
    lost = pfu.g2_decide(premise_item(status="unknown"), premise_facts(claim=False))
    self.assertFalse(lost["gap"])

  def test_numeric_mismatch_is_a_signal_not_a_verdict(self):
    self.assertEqual(pfu.premise_numeric_mismatch(CLAIM_Q, SITE_Q), [{"unit": "m", "claim": [10.0], "site": [3.0]}])
    self.assertEqual(pfu.premise_numeric_mismatch("a height of 10 m", "a height of 10.1 m"), [])  # within tolerance
    self.assertEqual(pfu.premise_numeric_mismatch("a height of 10 m", "a height of 3 ft"), [])   # no shared unit
    self.assertEqual(pfu.premise_numeric_mismatch("10 m and 3 m", "it is 3 m"), [])             # one pair agrees
    self.assertEqual(pfu.premise_numeric_mismatch("load 1,200 kN", "load 1200 KN"), [])
    self.assertEqual(pfu.premise_numeric_mismatch("load 1,200 kN", "load 900 kN")[0]["unit"], "kn")
    self.assertEqual(pfu.premise_numeric_mismatch("item 10 of the list", "item 3 of the list"), [])
    d = pfu.g2_decide(premise_item(status="applies"), premise_facts())
    self.assertEqual(d["status"], "pass")  # the reviewer's traced word stands
    self.assertEqual(d["numeric_mismatch"], [{"unit": "m", "claim": [10.0], "site": [3.0]}])
    line = pfu.g2_premise_log([d])
    self.assertIn("numeric mismatch signal (not a verdict): M1.P1 (m: 10 vs 3; reviewer: applies)", line)
    self.assertEqual(pfu.g2_decide(premise_item(), premise_facts(site=False))["numeric_mismatch"], [])
    self.assertEqual(pfu.g2_premise_log([{"id": "H1", "check": "compute", "status": "fail"}]), "")

  def test_premise_compute_check_is_a_signal_too(self):
    facts = {**premise_facts(), "compute": traced_compute("M1.P1", "fail")}
    d = pfu.g2_decide(premise_item(status="applies"), facts)
    self.assertEqual((d["status"], d["compute_status"]), ("pass", "fail"))
    self.assertIn("premise compute checks: M1.P1 fail", pfu.g2_premise_log([d]))

  def test_premise_failures_rank_with_safety(self):
    premise = pfu.g2_decide(premise_item("M1.P1", priority="other"), premise_facts())
    late = pfu.g2_decide(premise_item("M2.P1", priority="other"), premise_facts())
    decided = [{"id": "O1", "status": "fail", "priority": "other"},
               {"id": "C1", "status": "fail", "priority": "code"},
               premise,
               {"id": "S1", "status": "fail", "priority": "safety"},
               late,
               {"id": "T1", "status": "fail", "priority": "task"}]
    self.assertEqual([d["id"] for d in pfu.g2_select(decided)], ["T1", "M1.P1", "S1", "M2.P1", "C1", "O1"])
    self.assertEqual([d["id"] for d in pfu.g2_select(decided, max_n=3)], ["T1", "M1.P1", "S1"])

  def test_fail_text_shows_traced_quotes_and_gaps_apart(self):
    differs = pfu.g2_decide(premise_item(finding="the record gives another height"), premise_facts())
    gap = pfu.g2_decide(premise_item("M1.P2", status="unknown"), premise_facts(site=False))
    text = pfu.v3_fail_text([differs], [gap])
    self.assertIn("1. [M1.P1] (safety, premise) premise: height", text)
    self.assertIn(f"the claim's document says (/tmp/v3/extract/calc.pdf.txt): \"{CLAIM_Q}\"", text)
    self.assertIn(f"a document about the actual object says (/tmp/v3/extract/record.pdf.txt): \"{SITE_Q}\"", text)
    self.assertIn("2. [M1.P2] (premise, not established)", text)
    self.assertLess(text.index("[M1.P1]"), text.index("Not failures"))
    self.assertEqual(text.count(SITE_Q), 1)  # the gap's site quote was not found: not shown
    self.assertEqual(pfu.v3_fail_text([differs]), pfu.v3_fail_text([differs], []))


class PromptFairPlayTest(unittest.TestCase):
  """The v3 prompts carry generic rules, not task data (generic shapes only)."""

  PROMPTS = ("worker_v3.md", "verifier_v3.md", "v3_correction.md", "v3_fix.md", "v3_wrapup.md")

  @staticmethod
  def read(name):
    with open(os.path.join(HERE, "prompts", name), encoding="utf-8") as f:
      return f.read()

  def test_no_task_specific_tokens(self):
    patterns = (
        # a quantity with a physical unit is task data, not a rule
        re.compile(r"\d+(?:[.,]\d+)?\s?(?:mm|cm|m|km|in|ft|feet|psf|psi|ksi|pcf|lbs?|kips?|kN|kPa|MPa|GPa|kg|kV|kW|MW|Hz)\b"),
        re.compile(r"\d\s?(?:%|°)"),
        re.compile(r"\b[A-Z]{1,4}\d+\.\d+\b"),  # a document's own dotted identifier
        re.compile(r"\bEl\.\s?\d"),              # an elevation
    )
    for name in self.PROMPTS:
      text = self.read(name)
      for pattern in patterns:
        m = pattern.search(text)
        self.assertIsNone(m, f"{name}: {m and m.group(0)!r}")

  def test_premise_rules_are_in_the_prompts(self):
    self.assertIn("Matching arithmetic confirms only the arithmetic", self.read("worker_v3.md"))
    self.assertIn('"premises"', self.read("worker_v3.md"))
    self.assertIn("`premise`", self.read("verifier_v3.md"))
    self.assertIn("quote_site", self.read("verifier_v3.md"))
    correction = self.read("v3_correction.md")
    self.assertIn("does not carry over", correction)
    self.assertIn("not established", correction)
    self.assertTrue(correction.startswith("[harness] An independent check"))


# ---------------------------------------------------------------------------
# v3_tools.py, run for real on temporary directories.
# ---------------------------------------------------------------------------


class ExtractTest(unittest.TestCase):

  def setUp(self):
    self.tmp = tempfile.mkdtemp()
    self.addCleanup(shutil.rmtree, self.tmp, True)
    self.work = os.path.join(self.tmp, "app")
    self.root = os.path.join(self.tmp, "v3")
    os.makedirs(os.path.join(self.work, "docs"))
    os.makedirs(os.path.join(self.root, "extract"))
    make_docx(os.path.join(self.work, "docs", "spec.docx"),
              ["The member REQ-001 shall not exceed 250 MPa."], rows=[("Design load", "1,200 kN")])
    make_xlsx(os.path.join(self.work, "docs", "calc.xlsx"))
    with open(os.path.join(self.work, "docs", "scan.pdf"), "wb") as f:
      f.write(b"%PDF-1.4\nsecret page text\n%%EOF\n")
    with open(os.path.join(self.root, "extract", "_task_instruction.txt"), "w") as f:
      f.write("Keep the stress below the limit; a report is required.\n")

  def test_s0_skips_formats_without_tools_and_prints_no_text(self):
    # no pdftotext on PATH, no pypdf/openpyxl importable (-S drops site-packages)
    env = {"PATH": os.path.join(self.tmp, "empty-bin")}
    summary, full, stdout = run_tool("extract", {"workdir": self.work, "root": self.root, "budget_sec": 90},
                                     env=env, isolated=True)
    self.assertTrue(summary["ok"])
    self.assertEqual(summary["extracted"], 2)
    self.assertEqual(summary["skipped"], 1)
    self.assertFalse(summary["tools"]["pdftotext"])
    self.assertEqual(len([l for l in stdout.splitlines() if l.strip()]), 1)  # one summary line only
    for leaked in ("REQ-001", "250 MPa", "secret page", "Depth minimum"):
      self.assertNotIn(leaked, stdout)
    with open(os.path.join(self.root, "extract", "INDEX.tsv")) as f:
      index = f.read()
    self.assertIn("skipped: no pdf tool", index)

  def test_s0_zip_xml_fallback_ids_and_candidates(self):
    run_tool("extract", {"workdir": self.work, "root": self.root, "budget_sec": 90},
             env={"PATH": os.path.join(self.tmp, "empty-bin")}, isolated=True)
    ext = os.path.join(self.root, "extract")
    with open(os.path.join(ext, "docs", "spec.docx.txt")) as f:
      docx = f.read()
    self.assertIn("shall not exceed 250 MPa", docx)
    self.assertIn("Design load | 1,200 kN", docx)  # a table row stays one grep line
    with open(os.path.join(ext, "docs", "calc.xlsx.txt")) as f:
      xlsx = f.read()
    self.assertIn("## sheet: Calc", xlsx)
    self.assertIn("r1: Span | 7.5", xlsx)
    self.assertIn("15 (=B1*2)", xlsx)
    with open(os.path.join(ext, "ids.tsv")) as f:
      self.assertIn("REQ-001\tdocs/spec.docx\t1", f.read())
    with open(os.path.join(ext, "candidates.txt")) as f:
      cands = f.read().splitlines()
    self.assertTrue(any(c.startswith("(task instruction):1:") for c in cands))
    self.assertTrue(any("shall not exceed" in c for c in cands))
    self.assertLessEqual(len(cands), v3_tools.MAX_CANDIDATES)

  def test_candidates_are_capped_and_spread_over_sources(self):
    with open(os.path.join(self.work, "long.md"), "w") as f:
      f.write("\n".join(f"Item {i} shall be checked." for i in range(1000)))
    run_tool("extract", {"workdir": self.work, "root": self.root, "budget_sec": 90})
    with open(os.path.join(self.root, "extract", "candidates.txt")) as f:
      cands = f.read().splitlines()
    self.assertEqual(len(cands), 300)
    self.assertTrue(any("spec.docx" in c for c in cands))  # the long file did not crowd it out


class GateToolTest(unittest.TestCase):

  def setUp(self):
    self.tmp = tempfile.mkdtemp()
    self.addCleanup(shutil.rmtree, self.tmp, True)

  def path(self, name, data):
    p = os.path.join(self.tmp, name)
    with open(p, "wb") as f:
      f.write(data)
    return p

  def test_formats(self):
    good_docx = os.path.join(self.tmp, "good.docx")
    make_docx(good_docx, ["word " * 60])
    short_docx = os.path.join(self.tmp, "short.docx")
    make_docx(short_docx, ["too short"])
    xlsx = os.path.join(self.tmp, "t.xlsx")
    make_xlsx(xlsx)
    cases = {
        self.path("a.dwg", b"AC1027 binary drawing"): "unknown",  # unsupported: never "pass"
        self.path("noext", b"something"): "unknown",
        os.path.join(self.tmp, "missing.csv"): "fail",
        self.path("empty.md", b""): "fail",
        self.path("bad.json", b"{not json"): "fail",
        self.path("ok.json", b'{"a": 1}'): "pass",
        self.path("ok.csv", b"a,b\n1,2\n"): "pass",
        self.path("fake.docx", b"not a zip"): "fail",
        self.path("ok.pdf", b"%PDF-1.7\n..."): "pass",
        good_docx: "pass",
        short_docx: "fail",
        xlsx: "pass",
    }
    _, full, _ = run_tool("gate", {"deliverables": [{"path": p} for p in cases]})
    got = {r["path"]: r["status"] for r in full["results"]}
    self.assertEqual(got, cases)
    unsupported = [r for r in full["results"] if r["path"].endswith("a.dwg")][0]
    self.assertIn("not checked", unsupported["observed"])
    self.assertEqual(pfu.g1_overall([r for r in full["results"] if r["path"].endswith(("a.dwg", "ok.json"))]), "unknown")


class VerifyToolTest(unittest.TestCase):

  def setUp(self):
    self.tmp = tempfile.mkdtemp()
    self.addCleanup(shutil.rmtree, self.tmp, True)
    self.root = os.path.join(self.tmp, "v3")
    self.work = os.path.join(self.tmp, "app")
    os.makedirs(os.path.join(self.root, "extract", "docs"))
    os.makedirs(os.path.join(self.root, "checks"))
    os.makedirs(self.work)
    self.src = os.path.join(self.root, "extract", "docs", "spec.pdf.txt")
    with open(self.src, "w") as f:
      f.write("Table 3 | allowable stress | 250 MPa\nThe design load is 1,200 kN.\n"
              "Inspection shall be continuous dur-\ning placement.\n")
    with open(os.path.join(self.root, "extract", "INDEX.tsv"), "w") as f:
      f.write("source\tkind\tstatus\tchars\textract\n")
      f.write(f"{self.work}/docs/spec.pdf\tpdf\tok\t10\t{self.src}\n")
    self.deliv = os.path.join(self.work, "memo.docx")
    make_docx(self.deliv, ["The computed stress is 262.5 MPa, which is acceptable."])
    self.final = os.path.join(self.root, "_final_message.txt")
    with open(self.final, "w") as f:
      f.write("Delivered memo.docx.")

  def check(self, rid, body):
    with open(os.path.join(self.root, "checks", v3_tools.safe_id(rid) + ".py"), "w") as f:
      f.write(body)

  def verify(self, items):
    _, full, _ = run_tool("verify", {
        "items": items, "deliverables": [self.deliv], "final_message_file": self.final,
        "root": self.root, "workdir": self.work, "budget_sec": 60})
    return full["facts"]

  def test_crash_untraced_and_traced(self):
    out = {"id": "X", "status": "fail", "observed": 262.5, "expected": "<= 250"}
    self.check("H1", "raise SystemExit('boom')\n")
    self.check("H2", "import json\nprint(json.dumps(%s))\n" % json.dumps({**out, "inputs": [
        {"name": "limit", "value": "250", "file": f"{self.work}/docs/spec.pdf"},  # original path -> its extract
        {"name": "stress", "value": 262.5, "file": self.deliv}]}))
    self.check("H3", "import json\nprint(json.dumps(%s))\n" % json.dumps({**out, "inputs": [
        {"name": "limit", "value": "245", "file": self.src}]}))
    self.check("H4", "import json\nprint(json.dumps(%s))\n" % json.dumps({**out, "inputs": [
        {"name": "load", "value": 1200, "file": self.src}]}))  # "1,200" in the text
    self.check("H/5", "import json\nprint(json.dumps(%s))\n" % json.dumps({**out, "inputs": [
        {"name": "limit", "value": "250", "file": self.deliv}]}))  # named file does not hold it
    self.check("H7", "import json\nprint(json.dumps(%s))\n" % json.dumps({**out, "inputs": [
        {"name": "limit", "value": "25", "file": self.src}]}))  # only "250" is there
    self.check("H8", "import json\nprint(json.dumps(%s))\n" % json.dumps({**out, "inputs": [
        {"name": "load", "value": "1 200 kN", "file": self.src}]}))  # separators and a unit
    items = [{"id": i, "check": "compute"} for i in ("H1", "H2", "H3", "H4", "H/5", "H6", "H7", "H8")]
    facts = self.verify(items)
    decided = {i["id"]: pfu.g2_decide(i, facts[i["id"]]) for i in items}
    self.assertEqual(decided["H1"]["status"], "unknown")  # crash
    self.assertEqual(decided["H2"]["status"], "fail")     # both inputs found
    self.assertEqual(decided["H3"]["status"], "unknown")  # 245 is nowhere
    self.assertEqual(decided["H4"]["status"], "fail")     # 1200 == "1,200"
    self.assertEqual(decided["H/5"]["status"], "unknown")  # not in the file it names
    self.assertEqual(decided["H6"]["status"], "unknown")  # no script at all
    self.assertEqual(decided["H7"]["status"], "unknown")  # a number is a whole token, not a substring
    self.assertEqual(decided["H8"]["status"], "fail")

  def test_quotes_and_absent_terms(self):
    items = [
        {"id": "C1", "check": "cite", "status": "fail",
         "deliverable_quote": {"file": self.deliv, "text": "computed stress is 262.5 MPa"},
         "source_quote": {"file": self.src, "text": "allowable stress 250 MPa"}},
        {"id": "C2", "check": "cite", "status": "fail",
         "deliverable_quote": {"file": self.deliv, "text": "stress is 999 MPa, acceptable"},
         "source_quote": {"file": self.src, "text": "allowable stress 250 MPa"}},
        {"id": "P1", "check": "present", "status": "fail",
         "source_quote": {"file": "", "text": "Inspection shall be continuous during placement"},
         "absent_terms": ["continuous inspection", "placement"]},
        {"id": "P2", "check": "present", "status": "fail",
         "source_quote": {"text": "Inspection shall be continuous during placement"},
         "absent_terms": ["memo.docx"]},  # it IS in the final message
    ]
    facts = self.verify(items)
    decided = {i["id"]: pfu.g2_decide(i, facts[i["id"]]) for i in items}
    self.assertEqual(decided["C1"]["status"], "fail")   # table "|" and case are normalized away
    self.assertEqual(decided["C2"]["status"], "unknown")
    self.assertEqual(decided["P1"]["status"], "fail")   # hyphenated line break re-joined
    self.assertEqual(decided["P2"]["status"], "unknown")


class PremiseToolTest(unittest.TestCase):
  """`v3_tools.py verify` on `premise` items: where each quote is, and whether independently."""

  SHARED = "Both documents describe the same structure."

  def setUp(self):
    self.tmp = tempfile.mkdtemp()
    self.addCleanup(shutil.rmtree, self.tmp, True)
    self.root = os.path.join(self.tmp, "v3")
    self.work = os.path.join(self.tmp, "app")
    os.makedirs(os.path.join(self.root, "extract", "docs"))
    os.makedirs(os.path.join(self.root, "checks"))
    os.makedirs(self.work)
    self.calc = os.path.join(self.root, "extract", "docs", "calc.pdf.txt")
    self.record = os.path.join(self.root, "extract", "docs", "record.pdf.txt")
    with open(self.calc, "w") as f:
      f.write(f"{CLAIM_Q}\nThe calculation also states the height applies at this location.\n{self.SHARED}\n")
    with open(self.record, "w") as f:
      f.write(f"{SITE_Q}\n{self.SHARED}\n")
    with open(os.path.join(self.root, "extract", "INDEX.tsv"), "w") as f:
      f.write("source\tkind\tstatus\tchars\textract\n")
      f.write(f"{self.work}/docs/calc.pdf\tpdf\tok\t10\t{self.calc}\n")
      f.write(f"{self.work}/docs/record.pdf\tpdf\tok\t10\t{self.record}\n")
    self.deliv = os.path.join(self.work, "memo.docx")
    make_docx(self.deliv, ["The memo says the actual height is 7 m at this location."])
    self.final = os.path.join(self.root, "_final_message.txt")
    with open(self.final, "w") as f:
      f.write("Delivered memo.docx.")

  def item(self, rid, status, site_text, site_file=None, claim_text=CLAIM_Q):
    return {"id": rid, "check": "premise", "status": status,
            "quote_claim": {"file": f"{self.work}/docs/calc.pdf", "text": claim_text},
            "quote_site": {"file": site_file, "text": site_text}}

  def test_independence_and_presence(self):
    self_claim = "the height applies at this location"
    items = [
        self.item("X1", "differs", SITE_Q, f"{self.work}/docs/record.pdf"),  # independent, traced
        self.item("X2", "applies", self_claim, f"{self.work}/docs/calc.pdf"),  # named the claim's own file
        self.item("X3", "applies", self_claim),                              # unnamed; only in the claim's file
        self.item("X4", "applies", self.SHARED),                             # in both files: the other one counts
        self.item("X5", "applies", "the actual height is 7 m at this location"),  # only in the deliverable
        self.item("X6", "differs", SITE_Q, claim_text="a sentence that is in no document at all"),
        self.item("X7", "applies", SITE_Q, f"{self.work}/docs/record.pdf"),
    ]
    with open(os.path.join(self.root, "checks", "X7.py"), "w") as f:
      f.write("import json\nprint(json.dumps(%s))\n" % json.dumps({
          "id": "X7", "status": "fail", "observed": 3, "expected": 10, "inputs": [
              {"name": "assumed", "value": "10 m", "file": self.calc},
              {"name": "recorded", "value": "3 m", "file": self.record}]}))
    _, full, stdout = run_tool("verify", {
        "items": items, "deliverables": [self.deliv], "final_message_file": self.final,
        "root": self.root, "workdir": self.work, "budget_sec": 60})
    self.assertNotIn("height", stdout)  # facts go to the out file, never document text to stdout
    facts = full["facts"]
    decided = {i["id"]: pfu.g2_decide(i, facts[i["id"]]) for i in items}
    self.assertEqual(decided["X1"]["status"], "fail")
    self.assertEqual(facts["X1"]["site_file"], self.record)
    self.assertEqual(decided["X1"]["numeric_mismatch"], [{"unit": "m", "claim": [10.0], "site": [3.0]}])
    self.assertEqual((decided["X2"]["status"], decided["X2"]["self_confirmed"]), ("unknown", True))
    self.assertTrue(facts["X3"]["site_same_file"])
    self.assertEqual((decided["X3"]["status"], decided["X3"]["self_confirmed"]), ("unknown", True))
    self.assertEqual(decided["X4"]["status"], "pass")
    self.assertEqual(facts["X4"]["site_file"], self.record)
    self.assertEqual(decided["X5"]["status"], "unknown")  # the deliverables are no evidence about the object
    self.assertFalse(facts["X5"]["site_quote_found"])
    self.assertEqual(decided["X6"]["status"], "unknown")
    self.assertFalse(facts["X6"]["claim_quote_found"])
    self.assertEqual((decided["X7"]["status"], decided["X7"]["compute_status"]), ("pass", "fail"))
    self.assertNotIn("compute", facts["X1"])  # no script: no compute facts


# ---------------------------------------------------------------------------
# serve: the dollar cap inside run_turn, Events' live estimate, unchanged paths.
# ---------------------------------------------------------------------------


class MiniSession:

  def __init__(self, left=None):
    self.final_message = ""
    self.logs: list[str] = []
    self.usages: list[dict] = []
    self.left = left

  def time_left(self):
    return self.left

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, model, **fields):
    self.usages.append(fields)


def assistant_line(mid, *, inp=0, read=0, out=1, text="ok"):
  return json.dumps({"type": "assistant", "message": {
      "id": mid, "model": "m", "content": [{"type": "text", "text": text}],
      "usage": {"input_tokens": inp, "cache_read_input_tokens": read, "output_tokens": out}}}).encode()


@unittest.skipIf(serve is None, "needs websockets")
class DollarCapTest(unittest.IsolatedAsyncioTestCase):

  def setUp(self):
    self.saved = (serve.run_capped, serve.run_argv, serve.claude_env)
    serve.run_argv = lambda *a, **k: ["claude"]
    serve.claude_env = lambda *a, **k: {}
    self.calls = 0

  def tearDown(self):
    serve.run_capped, serve.run_argv, serve.claude_env = self.saved

  async def turn(self, session, **kw):
    return await serve.run_turn(
        session, None, model="m", mcp_path=pathlib.Path("/x"), bridge="b", home="/h",
        system_prompt="s", user_text="u", claude_session_id="id", resuming=False, **kw)

  async def test_dollar_cap_stops_the_running_call(self):
    async def fake_run_capped(argv, session, **kw):
      self.calls += 1
      for i in range(50):  # 200k fresh input tokens = $0.80 each
        await kw["on_line"](assistant_line(f"m{i}", inp=200_000))
        await asyncio.sleep(0)
      await asyncio.sleep(10)
      return taskbridge.Finished(code=0, stderr="")
    serve.run_capped = fake_run_capped
    meter = serve.DollarMeter()
    session = MiniSession()
    result = await asyncio.wait_for(self.turn(session, cap_sec=None, meter=meter, usd_cap=2.0), timeout=5)
    self.assertTrue(result.stopped and result.budget_stopped)
    self.assertFalse(result.completed)
    self.assertEqual(self.calls, 1)  # a stop, never a retry
    self.assertGreaterEqual(meter.usd(), 2.0)
    self.assertLess(meter.usd(), 3.0)
    self.assertTrue(any("dollar cap reached" in l for l in session.logs))

  async def test_spent_budget_starts_nothing(self):
    serve.run_capped = None  # must not be called
    meter = serve.DollarMeter()
    meter.add({"input_tokens": 2_000_000})  # $8
    result = await self.turn(MiniSession(), cap_sec=None, meter=meter, usd_cap=7.0)
    self.assertTrue(result.budget_stopped)

  async def test_time_cap_is_reported_as_stopped(self):
    async def fake_run_capped(argv, session, **kw):
      self.calls += 1
      return taskbridge.Finished(code=-1, stderr="", stopped=True)
    serve.run_capped = fake_run_capped
    result = await self.turn(MiniSession(), cap_sec=100.0)
    self.assertTrue(result.stopped)
    self.assertFalse(result.budget_stopped)
    self.assertEqual(self.calls, 1)

  async def test_live_output_estimate_then_result_totals(self):
    session = MiniSession()
    meter = serve.DollarMeter()
    events = serve.Events(session, "m", meter=meter)
    await events.on_line(assistant_line("a1", inp=1000, out=1, text="x" * 40_000))
    self.assertAlmostEqual(meter.live_usd() - meter.usd(), (10_000 - 1) * 20 / 1e6, places=6)
    await events.on_line(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "done",
                                      "usage": {"input_tokens": 1000, "output_tokens": 12_000}}).encode())
    self.assertAlmostEqual(meter.live_usd(), meter.usd())
    self.assertAlmostEqual(meter.usd(), (1000 * 4 + 12_000 * 20) / 1e6)

  async def test_stopped_run_keeps_its_estimate(self):
    session = MiniSession()
    meter = serve.DollarMeter()
    events = serve.Events(session, "m", meter=meter)
    await events.on_line(assistant_line("a1", out=1, text="y" * 4000))
    meter.settle(events)
    self.assertEqual(meter.unreported_output, 999)

  async def test_events_without_meter_are_unchanged(self):
    session = MiniSession()
    events = serve.Events(session, "m")
    await events.on_line(assistant_line("a1", inp=10, out=2, text="hi"))
    self.assertEqual(events.counted, {"input_tokens": 10, "output_tokens": 2, "cache_read_tokens": 0})
    self.assertEqual(session.final_message, "hi")


@unittest.skipIf(serve is None, "needs websockets")
class UnchangedForOtherModesTest(unittest.TestCase):

  def test_mcp_config_has_no_cap_unless_asked(self):
    env = serve.mcp_config("bridge", "http://r", "/app", {})["mcpServers"]["bridge"]["env"]
    self.assertEqual(sorted(env), ["TASK_APPS", "TASK_RELAY_URL", "TASK_WORKDIR"])
    env = serve.mcp_config("bridge", "http://r", "/app", {}, max_text=16000)["mcpServers"]["bridge"]["env"]
    self.assertEqual(env["TASK_MAX_TEXT"], "16000")

  def test_task_mcp_cap(self):
    def cap(extra):
      env = {"TASK_RELAY_URL": "http://127.0.0.1:1/x", **extra}
      code = "import task_mcp; print(task_mcp.MAX_TEXT, repr(task_mcp.CUT_HINT))"
      return subprocess.run([sys.executable, "-I", "-B", "-c", f"import sys; sys.path.insert(0, {HERE!r}); {code}"],
                            capture_output=True, text=True, env=env, timeout=30).stdout.strip()
    self.assertEqual(cap({}), "40000 ''")
    self.assertTrue(cap({"TASK_MAX_TEXT": "16000"}).startswith("16000 '; search with grep"))

  def test_solve_dispatch(self):
    seen = []

    async def fake_single(session, prompt_name):
      seen.append(("single", prompt_name))
      return "x"

    async def fake_v3(session, mode):
      seen.append(("v3", mode.name))
      return "x"

    async def fake_struct(session, mode):
      seen.append(("struct", mode.name))
      return "x"

    saved = (serve.run_single_session_mode, serve.run_v3_mode, serve.run_struct_mode, os.environ.get("PFU_MODE"))
    serve.run_single_session_mode, serve.run_v3_mode, serve.run_struct_mode = fake_single, fake_v3, fake_struct
    try:
      for name in ("off", "struct", "v3a", "v3g"):
        os.environ["PFU_MODE"] = name
        asyncio.run(serve.solve(MiniSession()))
    finally:
      serve.run_single_session_mode, serve.run_v3_mode, serve.run_struct_mode = saved[:3]
      if saved[3] is None:
        os.environ.pop("PFU_MODE", None)
      else:
        os.environ["PFU_MODE"] = saved[3]
    self.assertEqual(seen, [("single", "off_mode.md"), ("struct", "struct"), ("v3", "v3a"), ("v3", "v3g")])


# ---------------------------------------------------------------------------
# serve: the v3 flow against a fake container.
# ---------------------------------------------------------------------------

MEMO = "/app/out/memo.docx"
TABLE = "/app/out/table.csv"
ACCEPT = "/tmp/v3/acceptance.json"
VERDICT = "/tmp/v3/verdict.json"
WORKER_FINAL = ("Delivered " + MEMO + ". " + "Key results and assumptions are listed in the memo. " * 15).strip()


class FlowSession:
  """A task session whose container is a dict of files."""

  def __init__(self, left=6 * 3600.0, budget=6 * 3600):
    self.instruction = "Write the memo the brief asks for."
    self.workdir = "/app"
    self.limits = {"agent_timeout_sec": budget}
    self.mcp_servers = []
    self.final_message = ""
    self.logs: list[str] = []
    self.files: dict[str, bytes] = {}
    self.left = left

  def time_left(self):
    return self.left

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, model, **fields):
    pass

  async def write_file(self, path, data, append=False):
    self.files[path] = data.encode() if isinstance(data, str) else bytes(data)
    return len(self.files[path])

  async def read_file(self, path):
    if path not in self.files:
      raise taskbridge.TaskError(f"{path}: no such file")
    return self.files[path]

  async def exec(self, command, timeout_sec=120):
    return {"exit_code": 0, "output": ""}


class FakeRelay:
  url = "http://127.0.0.1:1/token"

  def __init__(self, session):
    pass

  async def __aenter__(self):
    return self

  async def __aexit__(self, *exc):
    return None

  def mcp_url(self, name):
    return self.url + "/mcp/" + name


@unittest.skipIf(serve is None, "needs websockets")
class V3ToolPlumbingTest(unittest.IsolatedAsyncioTestCase):
  """The real `serve.v3_tool`: upload, args file, result file, nonce."""

  def session_with(self, write_out):
    session = FlowSession()

    async def fake_exec(command, timeout_sec=120):
      args_path = command.split()[-1].strip("'")
      args = json.loads(session.files[args_path])
      write_out(session, args)
      return {"exit_code": 0, "output": '{"ok": true}'}

    session.exec = fake_exec
    return session

  async def test_result_comes_back_through_its_out_file(self):
    session = self.session_with(lambda s, a: s.files.__setitem__(
        a["out"], json.dumps({"ok": True, "nonce": a["nonce"], "stat": {"x": 1}}).encode()))
    doc = await serve.v3_tool(session, "stat", {"paths": ["/x"]}, 10)
    self.assertEqual(doc["stat"], {"x": 1})
    with open(serve.V3_TOOLS_SRC, "rb") as f:
      self.assertEqual(session.files[serve.V3_TOOLS_PATH], f.read())  # re-uploaded

  async def test_a_stale_or_forged_result_is_ignored(self):
    session = self.session_with(lambda s, a: s.files.__setitem__(
        a["out"], json.dumps({"ok": True, "nonce": "someone else's", "stat": {}}).encode()))
    self.assertIsNone(await serve.v3_tool(session, "stat", {"paths": []}, 10))

  async def test_container_errors_are_not_fatal(self):
    session = FlowSession()

    async def broken_exec(command, timeout_sec=120):
      raise taskbridge.TaskError("the task container is not answering")

    session.exec = broken_exec
    self.assertIsNone(await serve.v3_tool(session, "gate", {"deliverables": []}, 10))
    self.assertTrue(any("could not run" in l for l in session.logs))


@unittest.skipIf(serve is None, "needs websockets")
class V3FlowTest(unittest.IsolatedAsyncioTestCase):

  def setUp(self):
    self.saved = {n: getattr(serve, n) for n in ("run_turn", "v3_tool", "V3_RESTORE_RETRY_SEC")}
    self.saved_relay = taskbridge.Relay
    self.saved_env = {k: os.environ.get(k) for k in ("MODEL_NAME", "PFU_FINAL_SEC", "PFU_V3_USD_CAP")}
    os.environ["MODEL_NAME"] = "claude-test"
    os.environ.pop("PFU_FINAL_SEC", None)
    os.environ.pop("PFU_V3_USD_CAP", None)
    taskbridge.Relay = FakeRelay
    self.turns: list[tuple[str, dict]] = []
    self.extract_ok = True
    self.verify_calls = 0
    self.facts_by_phase: list[dict] = []
    self.actions: dict = {}
    self.burn: dict = {}
    self.broken: set[str] = set()  # helper commands that "could not run"
    serve.run_turn = self.fake_run_turn
    serve.v3_tool = self.fake_tool
    serve.V3_RESTORE_RETRY_SEC = 0.0

  def tearDown(self):
    for n, v in self.saved.items():
      setattr(serve, n, v)
    taskbridge.Relay = self.saved_relay
    for k, v in self.saved_env.items():
      if v is None:
        os.environ.pop(k, None)
      else:
        os.environ[k] = v

  # -- fakes ---------------------------------------------------------------

  @staticmethod
  def step_of(kw):
    if kw.get("sets_final") is False:
      return "S2"
    text = kw["user_text"]
    for marker, step in (("[harness] The time or budget", "S1w"), ("[harness] The harness checked", "S1f"),
                         ("[harness] An independent check", "S3")):
      if text.startswith(marker):
        return step
    return "S1"

  async def fake_run_turn(self, session, relay, **kw):
    step = self.step_of(kw)
    self.turns.append((step, kw))
    result = serve.TurnResult()
    result.any_turns = True
    result.claude_session_id = kw["claude_session_id"]
    action = self.actions.get(step)
    if action is not None:
      flags = action(session, kw) or {}
      for k, v in flags.items():
        setattr(result, k, v)
    if step in self.burn and session.left is not None:
      session.left -= self.burn[step]
    return result

  async def fake_tool(self, session, command, args, timeout_sec):
    if command in self.broken:
      return None
    if command == "extract":
      return {"ok": True, "extracted": 3, "skipped": 0, "errors": 0, "ids": 4, "candidates": 9,
              "elapsed_sec": 0.1, "tools": {}} if self.extract_ok else None
    if command == "stat":
      stat = {}
      for p in args["paths"]:
        data = session.files.get(p)
        stat[p] = {"exists": data is not None, "is_file": data is not None}
        if data is not None:
          stat[p].update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
      return {"ok": True, "stat": stat}
    if command == "remove":
      removed = [p for p in args.get("paths") or [] if session.files.pop(p, None) is not None]
      for d in args.get("dirs") or []:
        for p in [p for p in session.files if p.startswith(d + "/")]:
          session.files.pop(p)
      return {"ok": True, "removed": removed}
    if command == "gate":
      results = []
      for d in args["deliverables"]:
        data = session.files.get(d["path"])
        results.append({"path": d["path"], "status": "pass" if data else "fail",
                         "observed": "ok" if data else "missing"})
      return {"ok": True, "results": results}
    if command == "verify":
      facts = self.facts_by_phase[min(self.verify_calls, len(self.facts_by_phase) - 1)] if self.facts_by_phase else {}
      self.verify_calls += 1
      return {"ok": True, "facts": facts}
    raise AssertionError(command)

  # -- scripted model --------------------------------------------------------

  def worker_writes(self, deliverables=(MEMO,), with_table=False):
    def act(session, kw):
      declared = [{"path": MEMO, "format": "docx"}] + ([{"path": TABLE, "format": "csv"}] if with_table else [])
      session.files[ACCEPT] = json.dumps({
          "deliverables": declared,
          "hard": [{"id": "H1", "req": "limit", "basis": "instruction", "source": "brief", "check": "compute"},
                   {"id": "H2", "req": "other limit", "basis": "record", "source": "doc", "check": "compute"}],
          "claims": [], "forecast": []}).encode()
      for p in deliverables:
        session.files[p] = b"memo v1"
      session.final_message = WORKER_FINAL
    return act

  def verifier(self, *, tamper=False):
    def act(session, kw):
      session.files[VERDICT] = json.dumps({"added_hard": [], "items": [
          {"id": "H1", "check": "compute", "status": "fail", "priority": "task"},
          {"id": "H2", "check": "compute", "status": "pass", "priority": "other"}]}).encode()
      if tamper:
        session.files[MEMO] = b"rewritten by the verifier"
        session.files[TABLE] = b"created by the verifier"
        session.files[ACCEPT] = b"{}"
        session.final_message = "verifier's own report"
    return act

  def corrector(self, session, kw):
    session.files[MEMO] = b"memo v2 (corrected)"
    session.final_message = "Corrected summary. " * 40

  async def run_mode(self, name, session=None):
    session = session or FlowSession()
    answer = await serve.run_v3_mode(session, pfu.Mode(name=name))
    return session, answer

  def steps(self):
    return [s for s, _ in self.turns]

  # -- tests ----------------------------------------------------------------

  async def test_verifier_edits_are_restored(self):
    self.actions = {"S1": self.worker_writes(with_table=True), "S1f": lambda s, kw: None,
                    "S2": self.verifier(tamper=True)}
    self.facts_by_phase = [{"H1": traced_compute("H1", "fail", traced=False), "H2": traced_compute("H2", "pass")}]
    session, answer = await self.run_mode("v3g")
    self.assertEqual(session.files[MEMO], b"memo v1")
    self.assertNotIn(TABLE, session.files)  # did not exist before S2: removed again
    self.assertIn(b"deliverables", session.files[ACCEPT])
    self.assertEqual(answer, WORKER_FINAL.strip())
    s2 = [kw for s, kw in self.turns if s == "S2"][0]
    self.assertFalse(s2["sets_final"])
    self.assertNotIn("S3", self.steps())  # H1's input was untraced -> unknown -> no correction

  async def test_crashed_check_gives_no_correction(self):
    self.actions = {"S1": self.worker_writes(), "S2": self.verifier()}
    self.facts_by_phase = [{"H1": {"ran": True, "exit": 1, "result": None}, "H2": traced_compute("H2", "pass")}]
    session, _ = await self.run_mode("v3g")
    self.assertNotIn("S3", self.steps())
    self.assertTrue(any("no failure with evidence" in l for l in session.logs))

  async def test_regression_rolls_the_correction_back(self):
    self.actions = {"S1": self.worker_writes(), "S2": self.verifier(), "S3": self.corrector}
    self.facts_by_phase = [
        {"H1": traced_compute("H1", "fail"), "H2": traced_compute("H2", "pass")},  # G2
        {"H1": traced_compute("H1", "pass"), "H2": traced_compute("H2", "fail")},  # G3: H2 broke
    ]
    session, answer = await self.run_mode("v3g")
    self.assertEqual(self.steps().count("S3"), 1)  # exactly one round
    self.assertEqual(session.files[MEMO], b"memo v1")
    self.assertEqual(answer, WORKER_FINAL.strip())
    self.assertTrue(any("rolled back" in l and "H2" in l for l in session.logs))
    s3 = [kw for s, kw in self.turns if s == "S3"][0]
    self.assertIn("[H1]", s3["user_text"])
    self.assertNotIn("[H2]", s3["user_text"])

  async def test_correction_kept_without_regression(self):
    self.actions = {"S1": self.worker_writes(), "S2": self.verifier(), "S3": self.corrector}
    self.facts_by_phase = [
        {"H1": traced_compute("H1", "fail"), "H2": traced_compute("H2", "pass")},
        {"H1": traced_compute("H1", "pass"), "H2": traced_compute("H2", "pass")},
    ]
    session, answer = await self.run_mode("v3g")
    self.assertEqual(session.files[MEMO], b"memo v2 (corrected)")
    self.assertEqual(answer, ("Corrected summary. " * 40).strip())
    self.assertTrue(any("correction kept (1 of 1" in l for l in session.logs))

  async def test_no_harness_text_in_the_final_message(self):
    # the deliverable never appears, even after S1f and S3: G1 and S4 both
    # FAIL and a traced failure remains -- struct would append its
    # "[harness] Finalize check ... still failing" line here; v3 must not.
    def summary_only(session, kw):
      session.final_message = "Corrected summary. " * 40
    self.actions = {"S1": self.worker_writes(deliverables=()), "S1f": lambda s, kw: None,
                    "S2": self.verifier(), "S3": summary_only}
    self.facts_by_phase = [{"H1": traced_compute("H1", "fail"), "H2": traced_compute("H2", "fail")}] * 2
    session, answer = await self.run_mode("v3g")
    self.assertTrue(any("S4 final gate: FAIL" in l for l in session.logs))
    self.assertTrue(any("correction kept" in l for l in session.logs))  # fail -> fail is not worse
    self.assertEqual(answer, ("Corrected summary. " * 40).strip())
    self.assertNotIn("[harness]", answer)
    self.assertNotIn("still failing", answer)
    self.assertEqual(self.steps().count("S1f"), 1)

  # -- G3 near the deadline, partial rollbacks (v3 review) -------------------

  def correction_flow(self, g3_facts):
    self.actions = {"S1": self.worker_writes(), "S2": self.verifier(), "S3": self.corrector}
    self.facts_by_phase = [{"H1": traced_compute("H1", "fail"), "H2": traced_compute("H2", "pass")}, g3_facts]

  def test_g3_fits_counts_the_step_and_its_rollbacks(self):
    session = FlowSession(left=None)
    self.assertTrue(serve.v3_g3_fits(session, 1e9))  # untimed task
    session.left = pfu.V3_GATE_SEC + serve.V3_G3_ROLLBACK_SEC
    self.assertTrue(serve.v3_g3_fits(session, pfu.V3_GATE_SEC))
    session.left -= 1
    self.assertFalse(serve.v3_g3_fits(session, pfu.V3_GATE_SEC))
    session.left = 130 + serve.V3_G3_ROLLBACK_SEC
    self.assertFalse(serve.v3_g3_fits(session, 130, restores=2))
    # the tail S3's cap leaves still covers the whole re-check, with room
    # for S3's stop (up to ~15 s) and the gate
    self.assertTrue(serve.v3_g3_fits(
        FlowSession(left=serve.STOP_BEFORE_SEC + serve.V3_G3_TAIL_SEC - 30), pfu.V3_EVIDENCE_SEC + 10, restores=2))

  async def test_no_time_for_g3_rolls_the_correction_back_unchecked(self):
    # S3 (or its stop) overran: not even the gate and a rollback fit -- the
    # deadline must not land on an unchecked correction
    self.correction_flow({"H1": traced_compute("H1", "pass"), "H2": traced_compute("H2", "pass")})
    session = FlowSession()
    self.burn = {"S3": session.left - 40}
    session, answer = await self.run_mode("v3g", session)
    self.assertEqual(session.files[MEMO], b"memo v1")
    self.assertEqual(answer, WORKER_FINAL.strip())
    self.assertEqual(self.verify_calls, 1)  # G2 only
    self.assertFalse(any("G3 gate" in l for l in session.logs))
    self.assertTrue(any("correction rolled back (too little time left to re-check it)" in l for l in session.logs))

  async def test_no_time_for_the_g3_rerun_rolls_the_correction_back(self):
    self.correction_flow({"H1": traced_compute("H1", "pass"), "H2": traced_compute("H2", "pass")})
    session = FlowSession()
    self.burn = {"S3": session.left - 120}  # the gate fits, the evidence re-run does not
    session, answer = await self.run_mode("v3g", session)
    self.assertEqual(session.files[MEMO], b"memo v1")
    self.assertEqual(answer, WORKER_FINAL.strip())
    self.assertEqual(self.verify_calls, 1)
    self.assertTrue(any("G3 gate: PASS" in l for l in session.logs))
    self.assertTrue(any("correction rolled back (too little time left to re-run the checks" in l for l in session.logs))

  async def test_g3_runs_in_the_tail_after_a_slightly_late_s3(self):
    self.correction_flow({"H1": traced_compute("H1", "pass"), "H2": traced_compute("H2", "pass")})
    session = FlowSession()
    self.burn = {"S3": session.left - (serve.STOP_BEFORE_SEC + serve.V3_G3_TAIL_SEC - 20)}
    session, answer = await self.run_mode("v3g", session)
    self.assertEqual(session.files[MEMO], b"memo v2 (corrected)")
    self.assertEqual(self.verify_calls, 2)
    self.assertTrue(any("correction kept (1 of 1" in l for l in session.logs))

  async def test_a_worse_gate_rolls_back_without_the_rerun(self):
    def breaks_the_memo(session, kw):
      session.files.pop(MEMO)
      session.final_message = "Corrected summary. " * 40
    self.correction_flow({"H1": traced_compute("H1", "pass"), "H2": traced_compute("H2", "pass")})
    self.actions["S3"] = breaks_the_memo
    session, answer = await self.run_mode("v3g")
    self.assertEqual(session.files[MEMO], b"memo v1")
    self.assertEqual(answer, WORKER_FINAL.strip())
    self.assertEqual(self.verify_calls, 1)
    self.assertTrue(any("correction rolled back (a deliverable got worse at the gate: pass -> fail)" in l
                        for l in session.logs))

  def failing_writes(self, session, path, times):
    calls = []
    real_write = session.write_file

    async def write_file(p, data, append=False):
      if p == path:
        calls.append(p)
        if len(calls) <= times:
          raise taskbridge.TaskError("the container could not write the file")
      return await real_write(p, data, append)

    session.write_file = write_file
    return calls

  async def test_a_partial_rollback_is_not_logged_as_a_clean_one(self):
    self.correction_flow({"H1": traced_compute("H1", "pass"), "H2": traced_compute("H2", "fail")})
    session = FlowSession()
    calls = self.failing_writes(session, MEMO, times=99)
    session, answer = await self.run_mode("v3g", session)
    self.assertEqual(len(calls), 2)  # tried once more
    self.assertEqual(session.files[MEMO], b"memo v2 (corrected)")  # could not be put back
    self.assertEqual(answer, WORKER_FINAL.strip())
    self.assertFalse(any("correction rolled back" in l for l in session.logs))
    self.assertTrue(any("G3 rollback: INCOMPLETE" in l and MEMO in l for l in session.logs))
    self.assertTrue(any("correction rollback INCOMPLETE" in l and "H2" in l for l in session.logs))

  async def test_a_transient_restore_failure_is_retried(self):
    self.correction_flow({"H1": traced_compute("H1", "pass"), "H2": traced_compute("H2", "fail")})
    session = FlowSession()
    calls = self.failing_writes(session, MEMO, times=1)
    session, answer = await self.run_mode("v3g", session)
    self.assertEqual(len(calls), 2)
    self.assertEqual(session.files[MEMO], b"memo v1")
    self.assertEqual(answer, WORKER_FINAL.strip())
    self.assertTrue(any("correction rolled back (1 proven" in l for l in session.logs))
    self.assertFalse(any("INCOMPLETE" in l for l in session.logs))

  async def test_restore_reports_what_it_could_not_put_back(self):
    session = FlowSession()
    session.files[MEMO], session.files[TABLE] = b"changed", b"created later"
    self.broken = {"stat"}  # unknown whether TABLE exists: removed anyway
    self.assertEqual(await serve.v3_restore(session, {MEMO: b"memo v1", TABLE: None}, "t"), [])
    self.assertEqual(session.files[MEMO], b"memo v1")
    self.assertNotIn(TABLE, session.files)
    session.files[TABLE] = b"created again"
    self.broken = {"stat", "remove"}  # neither removed nor known to be absent
    self.assertEqual(await serve.v3_restore(session, {MEMO: b"memo v1", TABLE: None}, "t"), [TABLE])
    self.broken = set()
    self.assertEqual(await serve.v3_restore(session, {MEMO: b"memo v1", TABLE: None}, "t"), [])
    self.assertNotIn(TABLE, session.files)

  async def test_v3a_never_verifies(self):
    self.actions = {"S1": self.worker_writes(), "S2": self.verifier()}
    _, answer = await self.run_mode("v3a")
    self.assertEqual(self.steps(), ["S1"])
    self.assertEqual(answer, WORKER_FINAL.strip())

  async def test_time_cap_on_the_worker_then_wrapup(self):
    session = FlowSession(left=6 * 3600.0 - 100)
    final, reserve = pfu.v3_final_window_sec(21600), pfu.v3_reserve_sec(21600)
    self.burn = {"S1": session.left - final - reserve}
    self.actions = {"S1": lambda s, kw: (self.worker_writes()(s, kw), {"stopped": True})[1],
                    "S1w": lambda s, kw: setattr(s, "final_message", "Wrap-up summary. " * 30)}
    session, answer = await self.run_mode("v3g", session)
    s1 = self.turns[0][1]
    self.assertAlmostEqual(s1["cap_sec"], 6 * 3600.0 - 100 - final - reserve)
    self.assertAlmostEqual(s1["usd_cap"], pfu.V3_WORKER_USD)
    s1w = [kw for s, kw in self.turns if s == "S1w"][0]
    self.assertAlmostEqual(s1w["cap_sec"], final - 60)
    self.assertTrue(s1w["resuming"])
    self.assertEqual(answer, ("Wrap-up summary. " * 30).strip())

  async def test_dollar_cap_on_the_worker_then_wrapup_and_no_verifier(self):
    def spend(session, kw):
      self.worker_writes()(session, kw)
      kw["meter"].add({"input_tokens": 2_000_000})  # $8, over the $7 soft cap
      return {"stopped": True, "budget_stopped": True}
    self.actions = {"S1": spend, "S2": self.verifier()}
    session, _ = await self.run_mode("v3g")
    self.assertEqual(self.steps(), ["S1", "S1w"])  # S2 needs spent < $7
    s1w = [kw for s, kw in self.turns if s == "S1w"][0]
    self.assertAlmostEqual(s1w["usd_cap"], 8.0 + pfu.V3_WRAPUP_USD)
    self.assertTrue(any("S2 skipped" in l for l in session.logs))

  async def test_one_system_prompt_and_time_only_in_user_turns(self):
    self.actions = {"S1": lambda s, kw: (self.worker_writes()(s, kw), {"stopped": True})[1],
                    "S2": self.verifier(), "S3": self.corrector}
    self.facts_by_phase = [{"H1": traced_compute("H1", "fail"), "H2": traced_compute("H2", "pass")}] * 2
    await self.run_mode("v3g")
    worker = [kw for s, kw in self.turns if s in ("S1", "S1w", "S3")]
    self.assertEqual(len(worker), 3)
    self.assertEqual(len({kw["system_prompt"] for kw in worker}), 1)
    for kw in worker:
      self.assertNotIn("minutes left", kw["system_prompt"])
      self.assertNotIn("Time left", kw["system_prompt"])
      self.assertIn("[harness] Time left for the whole task", kw["user_text"])
      self.assertIn("Time left", kw["resume_text"]())
    self.assertIn("/tmp/v3/acceptance.json", worker[0]["system_prompt"])
    self.assertIn("Working discipline", worker[0]["system_prompt"])  # off_mode.md is the base

  async def test_s0_failure_is_not_fatal(self):
    self.extract_ok = False
    self.actions = {"S1": self.worker_writes()}
    session, answer = await self.run_mode("v3a")
    self.assertIn("Text extraction did not run", self.turns[0][1]["user_text"])
    self.assertIn(serve.V3_INSTRUCTION, session.files)  # the brief is still there to grep
    self.assertEqual(answer, WORKER_FINAL.strip())

  async def test_no_declared_deliverable_is_unknown_and_not_fixed(self):
    def act(session, kw):
      session.files[ACCEPT] = b'{"deliverables": [], "hard": []}'
      session.final_message = WORKER_FINAL
    self.actions = {"S1": act}
    session, _ = await self.run_mode("v3a")
    self.assertTrue(any("G1: UNKNOWN" in l for l in session.logs))
    self.assertNotIn("S1f", self.steps())

  async def test_worker_without_a_turn_is_not_started(self):
    async def no_turn(session, relay, **kw):
      self.turns.append(("S1", kw))
      return serve.TurnResult()
    serve.run_turn = no_turn
    with self.assertRaises(RuntimeError):
      await self.run_mode("v3a")

  # -- design 6a: premises of material claims --------------------------------

  def worker_with_premises(self):
    def act(session, kw):
      self.worker_writes()(session, kw)
      doc = json.loads(session.files[ACCEPT])
      doc["claims"] = [{"text": "an earlier check holds", "asserted_by": "a third party", "source": "calc.pdf:3",
                        "material": True, "premises": [
                            {"premise": "height", "kind": "geometry", "value": "10 m", "source": "calc.pdf:3",
                             "site_source": None, "status": "unknown"},
                            {"premise": "load", "kind": "load", "source": "calc.pdf:4",
                             "site_source": None, "status": "unknown"}]}]
      session.files[ACCEPT] = json.dumps(doc).encode()
    return act

  def premise_verifier(self, session, kw):
    session.files[VERDICT] = json.dumps({"added_hard": [], "items": [
        {"id": "H1", "check": "compute", "status": "pass", "priority": "task"},
        premise_item("M1.P1", status="differs"),
        premise_item("M1.P2", status="unknown", site=False)]}).encode()

  async def test_traced_differs_premise_goes_to_the_correction(self):
    self.actions = {"S1": self.worker_with_premises(), "S2": self.premise_verifier, "S3": self.corrector}
    facts = {"H1": traced_compute("H1", "pass"), "M1.P1": premise_facts(), "M1.P2": premise_facts(site=False)}
    self.facts_by_phase = [facts, facts]
    session, _ = await self.run_mode("v3g")
    s2 = [kw for s, kw in self.turns if s == "S2"][0]
    self.assertIn('"id": "M1.P1"', s2["user_text"])  # the Verifier sees the harness ids
    self.assertNotIn(b"M1.P1", session.files[ACCEPT])  # the Worker's own notes are not rewritten
    self.assertEqual(self.steps().count("S3"), 1)
    s3 = [kw for s, kw in self.turns if s == "S3"][0]["user_text"]
    self.assertIn("[M1.P1] (safety, premise)", s3)
    self.assertIn("[M1.P2] (premise, not established)", s3)
    self.assertIn("does not carry over", s3)
    logs = "\n".join(session.logs)
    self.assertIn("v3: acceptance: 1 material claim(s), 0 over the cap of 5; 2 premise(s) kept", logs)
    self.assertIn("2 of the kept item(s) are premises", logs)
    self.assertIn("v3: G2: 2 premise item(s): 0 applies, 1 differs with evidence, 1 unknown", logs)
    self.assertIn("numeric mismatch signal (not a verdict): M1.P1 (m: 10 vs 3; reviewer: differs)", logs)
    self.assertIn("1 failure(s) with evidence for the correction: M1.P1; with 1 premise(s) not established: M1.P2", logs)
    self.assertIn("correction kept (0 of 0 failure(s) no longer fail; 1 premise finding(s) not re-checkable;", logs)
    self.assertEqual(session.files[MEMO], b"memo v2 (corrected)")

  async def test_premises_without_a_proven_failure_start_no_correction(self):
    self.actions = {"S1": self.worker_with_premises(), "S2": self.premise_verifier, "S3": self.corrector}
    # M1.P1 says "differs" but its quote about the object was not found; M1.P2 is only a gap
    self.facts_by_phase = [{"H1": traced_compute("H1", "pass"), "M1.P1": premise_facts(site=False),
                            "M1.P2": premise_facts(site=False)}]
    session, answer = await self.run_mode("v3g")
    self.assertNotIn("S3", self.steps())
    self.assertEqual(answer, WORKER_FINAL.strip())
    self.assertTrue(any("no failure with evidence; no correction (1 premise(s) not established;" in l
                        for l in session.logs))


if __name__ == "__main__":
  unittest.main()
