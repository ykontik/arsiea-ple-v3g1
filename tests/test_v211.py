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
"""v2-11 tests: runner skips helper files, prediction probes, evidence status.

    python3 -I -B tests/test_v211.py -v

The serve-dependent tests need `websockets` (the harness venv on iMac).
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pfu  # noqa: E402  pylint: disable=g-import-not-at-top

try:
  import serve  # noqa: E402  pylint: disable=g-import-not-at-top
except ImportError:
  serve = None


def req(rid, **kw):
  base = {
      "id": rid, "source": "s", "statement": "x", "value": None,
      "units": None, "hard_or_soft": "hard", "check_method": "m",
  }
  base.update(kw)
  return base


class EvidenceStatusTest(unittest.TestCase):

  def test_not_established_needs_a_statement_of_what_to_say(self):
    doc = {"requirements": [req("R1", evidence="not_established")]}
    self.assertTrue(any("if_not_established" in e for e in pfu.validate_register(doc)))

  def test_not_established_with_its_text_is_valid(self):
    doc = {"requirements": [req("R1", evidence="not_established",
                                if_not_established="state it as undetermined")]}
    self.assertEqual(pfu.validate_register(doc), [])

  def test_established_and_unknown_and_absent_are_valid(self):
    for ev in ("established", "unknown", None):
      doc = {"requirements": [req("R1", evidence=ev)]}
      self.assertEqual(pfu.validate_register(doc), [], ev)
    self.assertEqual(pfu.validate_register({"requirements": [req("R1")]}), [])

  def test_bad_evidence_value_is_rejected(self):
    doc = {"requirements": [req("R1", evidence="maybe")]}
    self.assertTrue(pfu.validate_register(doc))

  def test_a_review_may_add_evidence_fields_without_dropping_anything(self):
    first = {"requirements": [req("R1")]}
    new = {"requirements": [req("R1", evidence="established"), req("R2", evidence="unknown")]}
    self.assertEqual(pfu.register_extension_errors(first, new), [])


class NormalizeIdsTest(unittest.TestCase):

  def test_predictions_get_p_ids_and_keep_the_original(self):
    plan = {"predictions": [
        {"id": "D1", "expected": 5, "falsification_check": "x"},
        {"id": "P2", "expected": 6, "falsification_check": "y"},
        {"id": "R7", "expected": 7, "falsification_check": "z"},
    ]}
    out = pfu.normalize_prediction_ids(plan)
    self.assertEqual([p["id"] for p in out["predictions"]], ["P1", "P2", "P3"])
    self.assertEqual(out["predictions"][0]["original_id"], "D1")
    self.assertNotIn("original_id", out["predictions"][1])
    self.assertEqual(plan["predictions"][0]["id"], "D1")  # input untouched

  def test_garbage_is_returned_unchanged(self):
    self.assertIsNone(pfu.normalize_prediction_ids(None))
    self.assertEqual(pfu.normalize_prediction_ids({"options": []}), {"options": []})


class RunnerTest(unittest.TestCase):

  def test_helper_files_are_not_checks_and_probes_have_their_kind(self):
    if serve is None:
      self.skipTest("needs websockets")
    with tempfile.TemporaryDirectory() as tmp:
      tmp = pathlib.Path(tmp)
      (tmp / "checks").mkdir()
      (tmp / "goals.json").write_text(json.dumps({"hard_constraint_ids": ["R1"], "deliverables": []}))
      (tmp / "checks" / "_common.py").write_text("X = 1\n")
      (tmp / "checks" / "R1.py").write_text('print(json.dumps({"id": "R1", "pass": True, "observed": 1}))\n'.replace("print(", "import json\nprint("))
      (tmp / "checks" / "P1.py").write_text('import json\nprint(json.dumps({"id": "P1", "pass": True, "observed": 93}))\n')
      code = serve.RUN_CHECKS_PY.replace('PFU = "/tmp/pfu"', f'PFU = "{tmp}"')
      out = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True, timeout=60)
      self.assertEqual(out.returncode, 0, out.stderr)
      results = json.loads(out.stdout.strip().splitlines()[-1])
      ids = {c["id"]: c for c in results}
      self.assertEqual(set(ids), {"R1", "P1"})
      self.assertEqual(ids["R1"]["kind"], "hard")
      self.assertEqual(ids["P1"]["kind"], "probe")


@unittest.skipIf(serve is None, "needs websockets")
class ProbeComparisonTest(unittest.TestCase):

  def _plan(self, *preds):
    return {"predictions": list(preds)}

  def test_probe_is_compared_and_leaves_the_check_list(self):
    checks = [
        {"id": "R1", "pass": True, "kind": "hard", "observed": 1},
        {"id": "P1", "pass": True, "kind": "probe", "observed": 93},
    ]
    plan = self._plan({"id": "P1", "expected": 45, "range": [36, 60], "falsification_check": "x"})
    out = serve.checks_with_predictions(checks, plan, [])
    self.assertFalse(any(c.get("kind") == "probe" for c in out))
    pred = [c for c in out if c.get("kind") == "prediction"]
    self.assertEqual(len(pred), 1)
    self.assertFalse(pred[0]["pass"])
    self.assertEqual([s["id"] for s in pfu.prediction_signals(out)], ["P1"])

  def test_probe_in_range_passes_and_counts_as_passed(self):
    checks = [{"id": "P1", "pass": True, "kind": "probe", "observed": 50}]
    plan = self._plan({"id": "P1", "expected": 45, "range": [36, 60], "falsification_check": "x"})
    out = serve.checks_with_predictions(checks, plan, [])
    self.assertEqual(pfu.check_counts(out), {"total": 1, "passed": 1, "failed": 0, "unknown": 0})

  def test_failed_or_empty_probe_is_unknown_not_failed(self):
    plan = self._plan({"id": "P1", "expected": 5, "falsification_check": "x"},
                      {"id": "P2", "expected": 5, "falsification_check": "x"})
    checks = [
        {"id": "P1", "pass": False, "kind": "probe", "observed": 5},
        {"id": "P2", "pass": True, "kind": "probe", "observed": None},
    ]
    out = serve.checks_with_predictions(checks, plan, [])
    self.assertEqual(pfu.check_counts(out)["unknown"], 2)
    self.assertEqual(pfu.check_counts(out)["failed"], 0)

  def test_prediction_without_a_probe_stays_unknown(self):
    plan = self._plan({"id": "P1", "expected": 5, "falsification_check": "x"})
    out = serve.checks_with_predictions([{"id": "R1", "pass": True, "kind": "hard"}], plan, [])
    self.assertEqual(pfu.check_counts(out)["unknown"], 1)

  def test_probe_beats_a_same_named_legacy_check(self):
    checks = [
        {"id": "P1", "pass": True, "kind": "soft", "observed": "text"},
        {"id": "P1", "pass": True, "kind": "probe", "observed": 50},
    ]
    plan = self._plan({"id": "P1", "expected": 50, "falsification_check": "x"})
    out = serve.checks_with_predictions(checks, plan, [])
    pred = [c for c in out if c.get("kind") == "prediction"][0]
    self.assertTrue(pred["pass"])
    self.assertNotIn("comparable", pred)

  def test_probes_are_dropped_when_there_is_no_plan(self):
    checks = [{"id": "P1", "pass": True, "kind": "probe"}, {"id": "R1", "pass": True, "kind": "hard"}]
    out = serve.checks_with_predictions(checks, None, [])
    self.assertEqual([c["id"] for c in out], ["R1"])


if __name__ == "__main__":
  unittest.main()
