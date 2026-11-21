"""v3g.1: v3 plus reading .zip deliverables (synthetic data only)."""

import os
import shutil
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import pfu  # noqa: E402
import v3_tools  # noqa: E402


class ZipDeliverableTest(unittest.TestCase):

  def setUp(self):
    self.tmp = tempfile.mkdtemp()
    self.addCleanup(shutil.rmtree, self.tmp, True)
    self.zip = os.path.join(self.tmp, "submission.zip")
    with zipfile.ZipFile(self.zip, "w") as z:
      z.writestr("output/results.json", '{"reported_drift": 0.165, "cost_usd": 336891.0}')
      z.writestr("output/notes.md", "The governing check is wall anchorage at 10 ft.")
      z.writestr("output/blob.bin", b"\x00\x01binary")
      z.writestr("inner.zip", b"PK")

  def test_text_of_zip(self):
    text, how = v3_tools.text_of(self.zip)
    self.assertEqual(how, "zip members")
    self.assertIn("== output/results.json ==", text)
    self.assertIn("wall anchorage", text)
    self.assertNotIn("binary", text)

  def test_corpus_traces_zip_values(self):
    corpus = v3_tools.Corpus(os.path.join(self.tmp, "v3"), [self.zip], None, self.tmp)
    files = corpus.resolve(self.zip, "deliverable")
    self.assertEqual(files, [self.zip])
    self.assertIsNotNone(corpus.value_found("0.165", files))
    self.assertIsNotNone(corpus.value_found(336891.0, files))
    self.assertIsNotNone(corpus.quote_found("governing check is wall anchorage", files))

  def test_gate_zip(self):
    self.assertEqual(v3_tools.gate_one(self.zip)["status"], "pass")
    empty = os.path.join(self.tmp, "empty.zip")
    with zipfile.ZipFile(empty, "w"):
      pass
    self.assertEqual(v3_tools.gate_one(empty)["status"], "fail")

  def test_only_the_zip_fix_differs_from_v3(self):
    self.assertEqual(pfu.V3_VERSION, "3.0.1")
    base = os.path.join(os.path.dirname(HERE), "cc-opus-v3")
    for rel in ("prompts/worker_v3.md", "prompts/verifier_v3.md", "prompts/v3_correction.md",
                "prompts/v3_wrapup.md", "prompts/v3_fix.md", "task_mcp.py", "taskbridge.py"):
      with open(os.path.join(base, rel)) as a, open(os.path.join(HERE, rel)) as b:
        self.assertEqual(a.read(), b.read(), rel)


if __name__ == "__main__":
  unittest.main()
