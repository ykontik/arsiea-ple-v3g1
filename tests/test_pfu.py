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

"""Stdlib `unittest` tests for `pfu.py`.

No network, no Docker, no `claude`: every test here exercises a pure
function over plain dicts/lists. Run with:

    python3 -I -m unittest tests.test_pfu -v

(from this directory's parent, so `pfu` and `tests` are both importable) or
simply `python3 -I -m unittest discover -s tests` from the repository root.
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pfu  # noqa: E402  pylint: disable=g-import-not-at-top


def requirement(id_, hard_or_soft="hard", check_method="inspect", statement=None):
  return {
      "id": id_,
      "source": "spec.md#1",
      "statement": statement or f"requirement {id_}",
      "hard_or_soft": hard_or_soft,
      "check_method": check_method,
  }


class ValidateMiniSchemaTest(unittest.TestCase):
  """The generic `validate()` function itself."""

  def test_valid_object_has_no_errors(self):
    schema = {"type": "object", "required": ["a"], "properties": {"a": {"type": "string"}}}
    self.assertEqual(pfu.validate(schema, {"a": "x"}), [])

  def test_missing_required_field(self):
    schema = {"type": "object", "required": ["a"]}
    errors = pfu.validate(schema, {})
    self.assertEqual(len(errors), 1)
    self.assertIn("a", errors[0])

  def test_wrong_type(self):
    errors = pfu.validate({"type": "string"}, 5)
    self.assertTrue(errors)
    self.assertIn("expected string", errors[0])

  def test_integer_rejects_bool(self):
    # bool is a subclass of int in Python; a schema asking for an integer
    # should not silently accept True/False.
    errors = pfu.validate({"type": "integer"}, True)
    self.assertTrue(errors)

  def test_enum_violation(self):
    errors = pfu.validate({"type": "string", "enum": ["hard", "soft"]}, "medium")
    self.assertTrue(errors)

  def test_nullable_accepts_none(self):
    self.assertEqual(pfu.validate({"type": "string", "nullable": True}, None), [])

  def test_min_items(self):
    errors = pfu.validate({"type": "array", "minItems": 2}, [1])
    self.assertTrue(errors)

  def test_additional_properties_false(self):
    schema = {"type": "object", "properties": {"a": {"type": "string"}}, "additionalProperties": False}
    errors = pfu.validate(schema, {"a": "x", "b": "y"})
    self.assertTrue(errors)
    self.assertIn("b", errors[0])

  def test_nested_items_validated(self):
    schema = {"type": "array", "items": {"type": "object", "required": ["id"]}}
    errors = pfu.validate(schema, [{"id": "1"}, {}])
    self.assertEqual(len(errors), 1)
    self.assertIn("[1]", errors[0])


class ValidateRegisterTest(unittest.TestCase):
  """Intake register validator, including the hard-constraint gate."""

  def test_valid_register_with_hard_requirement(self):
    doc = {"requirements": [requirement("R1")]}
    self.assertEqual(pfu.validate_register(doc), [])

  def test_rejects_non_object(self):
    self.assertTrue(pfu.validate_register(["not", "a", "dict"]))
    self.assertTrue(pfu.validate_register(None))

  def test_empty_requirements_without_explicit_flag_is_rejected(self):
    doc = {"requirements": []}
    errors = pfu.validate_register(doc)
    self.assertTrue(errors)
    self.assertTrue(any("no_hard_constraints" in e for e in errors))

  def test_empty_requirements_with_explicit_flag_is_accepted(self):
    doc = {"requirements": [], "no_hard_constraints": True}
    self.assertEqual(pfu.validate_register(doc), [])

  def test_only_soft_requirements_without_flag_is_rejected(self):
    doc = {"requirements": [requirement("R1", hard_or_soft="soft")]}
    errors = pfu.validate_register(doc)
    self.assertTrue(any("no hard requirement" in e for e in errors))

  def test_duplicate_ids_rejected(self):
    doc = {"requirements": [requirement("R1"), requirement("R1", hard_or_soft="soft")]}
    errors = pfu.validate_register(doc)
    self.assertTrue(any("duplicate id" in e for e in errors))

  def test_missing_field_is_a_schema_error(self):
    bad = {"id": "R1", "source": "spec.md#1", "statement": "x", "hard_or_soft": "hard"}
    # missing check_method
    doc = {"requirements": [bad]}
    errors = pfu.validate_register(doc)
    self.assertTrue(any("check_method" in e for e in errors))

  def test_bad_hard_or_soft_value_is_a_schema_error(self):
    doc = {"requirements": [requirement("R1", hard_or_soft="medium")]}
    errors = pfu.validate_register(doc)
    self.assertTrue(errors)


class ValidateGoalsTest(unittest.TestCase):

  def test_valid_goals(self):
    doc = {
        "deliverables": [{"id": "D1", "path": "/app/out/report.md"}],
        "hard_constraint_ids": ["R1"],
        "priority_order": ["R1", "D1"],
    }
    self.assertEqual(pfu.validate_goals(doc), [])

  def test_missing_deliverables_is_rejected(self):
    doc = {"deliverables": [], "hard_constraint_ids": [], "priority_order": []}
    errors = pfu.validate_goals(doc)
    self.assertTrue(errors)  # minItems: 1 on deliverables

  def test_rejects_non_object(self):
    self.assertTrue(pfu.validate_goals(42))


class GoalsDefectsTest(unittest.TestCase):

  def _register(self, *reqs):
    return {"requirements": list(reqs)}

  def test_no_defects_on_clean_goals(self):
    register = self._register(requirement("R1"))
    goals = {
        "deliverables": [{"id": "D1", "path": "/app/out.md"}],
        "hard_constraint_ids": ["R1"],
        "priority_order": ["R1", "D1"],
    }
    self.assertEqual(pfu.goals_defects(register, goals), [])

  def test_duplicate_deliverable_ids(self):
    register = self._register(requirement("R1"))
    goals = {
        "deliverables": [{"id": "D1", "path": "/a"}, {"id": "D1", "path": "/b"}],
        "hard_constraint_ids": ["R1"],
        "priority_order": ["R1", "D1"],
    }
    defects = pfu.goals_defects(register, goals)
    self.assertTrue(any("duplicate id" in d and "D1" in d for d in defects))

  def test_deliverable_without_path(self):
    register = self._register(requirement("R1"))
    goals = {
        "deliverables": [{"id": "D1", "path": ""}],
        "hard_constraint_ids": ["R1"],
        "priority_order": ["R1", "D1"],
    }
    defects = pfu.goals_defects(register, goals)
    self.assertTrue(any("no path" in d for d in defects))

  def test_hard_constraint_without_check_method(self):
    register = self._register(requirement("R1", check_method=""))
    goals = {
        "deliverables": [{"id": "D1", "path": "/a"}],
        "hard_constraint_ids": ["R1"],
        "priority_order": ["R1", "D1"],
    }
    defects = pfu.goals_defects(register, goals)
    self.assertTrue(any("no check_method" in d for d in defects))

  def test_unknown_hard_constraint_id(self):
    register = self._register(requirement("R1"))
    goals = {
        "deliverables": [{"id": "D1", "path": "/a"}],
        "hard_constraint_ids": ["R_GHOST"],
        "priority_order": ["R_GHOST", "D1"],
    }
    defects = pfu.goals_defects(register, goals)
    self.assertTrue(any("unknown requirement id" in d for d in defects))

  def test_soft_requirement_promoted_to_hard_constraint_id_is_a_defect(self):
    register = self._register(requirement("R1", hard_or_soft="soft"))
    goals = {
        "deliverables": [{"id": "D1", "path": "/a"}],
        "hard_constraint_ids": ["R1"],
        "priority_order": ["R1", "D1"],
    }
    defects = pfu.goals_defects(register, goals)
    self.assertTrue(any("not hard" in d for d in defects))

  def test_priority_conflict_duplicate_entries(self):
    register = self._register(requirement("R1"))
    goals = {
        "deliverables": [{"id": "D1", "path": "/a"}],
        "hard_constraint_ids": ["R1"],
        "priority_order": ["R1", "R1", "D1"],
    }
    defects = pfu.goals_defects(register, goals)
    self.assertTrue(any("conflicting priority" in d for d in defects))

  def test_hard_constraint_missing_from_priority_order(self):
    register = self._register(requirement("R1"))
    goals = {
        "deliverables": [{"id": "D1", "path": "/a"}],
        "hard_constraint_ids": ["R1"],
        "priority_order": ["D1"],
    }
    defects = pfu.goals_defects(register, goals)
    self.assertTrue(any("no priority rank" in d for d in defects))


class ValidatePlanTest(unittest.TestCase):

  def test_valid_plan(self):
    doc = {
        "predictions": [
            {"id": "D1", "expected": 42, "falsification_check": "recompute with script.py"}
        ]
    }
    self.assertEqual(pfu.validate_plan(doc), [])

  def test_options_need_at_least_two(self):
    doc = {
        "predictions": [],
        "options": [
            {
                "decision_id": "material",
                "options": [{"name": "steel", "cost": 10}],
                "criterion": "lowest cost",
            }
        ],
    }
    errors = pfu.validate_plan(doc)
    self.assertTrue(errors)


class ErrorVectorOrderingTest(unittest.TestCase):

  def test_empty_vector_when_everything_passes(self):
    checks = [{"id": "R1", "pass": True, "kind": "hard"}]
    self.assertEqual(pfu.build_error_vector(checks), [])

  def test_hard_before_prediction_before_soft(self):
    checks = [
        {"id": "S1", "pass": False, "kind": "soft"},
        {"id": "P1", "pass": False, "kind": "prediction"},
        {"id": "H1", "pass": False, "kind": "hard"},
    ]
    vector = pfu.build_error_vector(checks, priority_order=["H1"])
    self.assertEqual([c["id"] for c in vector], ["H1", "P1", "S1"])

  def test_deliverable_failure_counts_as_hard(self):
    checks = [
        {"id": "S1", "pass": False, "kind": "soft"},
        {"id": "D1", "pass": False, "kind": "deliverable"},
    ]
    vector = pfu.build_error_vector(checks, priority_order=["D1"])
    self.assertEqual([c["id"] for c in vector], ["D1", "S1"])

  def test_priority_order_breaks_ties_among_hard_failures(self):
    checks = [
        {"id": "H2", "pass": False, "kind": "hard"},
        {"id": "H1", "pass": False, "kind": "hard"},
    ]
    vector = pfu.build_error_vector(checks, priority_order=["H1", "H2"])
    self.assertEqual([c["id"] for c in vector], ["H1", "H2"])

  def test_unranked_hard_id_sorts_after_ranked_ones_but_keeps_original_order(self):
    checks = [
        {"id": "H_UNRANKED", "pass": False, "kind": "hard"},
        {"id": "H1", "pass": False, "kind": "hard"},
    ]
    vector = pfu.build_error_vector(checks, priority_order=["H1"])
    self.assertEqual([c["id"] for c in vector], ["H1", "H_UNRANKED"])

  def test_missing_kind_defaults_to_soft_not_dropped(self):
    checks = [{"id": "X1", "pass": False}]
    vector = pfu.build_error_vector(checks)
    self.assertEqual(len(vector), 1)
    self.assertEqual(vector[0]["id"], "X1")

  def test_passing_checks_excluded(self):
    checks = [
        {"id": "H1", "pass": False, "kind": "hard"},
        {"id": "H2", "pass": True, "kind": "hard"},
    ]
    vector = pfu.build_error_vector(checks)
    self.assertEqual([c["id"] for c in vector], ["H1"])

  def test_error_vector_text_all_passed(self):
    self.assertIn("All checks passed", pfu.error_vector_text([]))

  def test_error_vector_text_lists_failures(self):
    vector = [{"id": "H1", "kind": "hard", "observed": 3, "expected": 5}]
    text = pfu.error_vector_text(vector)
    self.assertIn("H1", text)
    self.assertIn("3", text)
    self.assertIn("5", text)


class RenderStageDataTest(unittest.TestCase):

  def test_empty_when_nothing_given(self):
    self.assertEqual(pfu.render_stage_data(None, None, None), "")

  def test_renders_present_sections_only(self):
    text = pfu.render_stage_data({"requirements": []}, None, None)
    self.assertIn("Requirements register", text)
    self.assertNotIn("## Goals", text)
    self.assertNotIn("## Plan", text)

  def test_renders_all_sections_in_order(self):
    text = pfu.render_stage_data(
        {"requirements": []}, {"deliverables": []}, {"predictions": []}, lessons=["x"]
    )
    self.assertLess(
        text.index("Requirements register"), text.index("## Goals")
    )
    self.assertLess(text.index("## Goals"), text.index("## Plan"))
    self.assertLess(text.index("## Plan"), text.index("lessons"))

  def test_clips_large_sections(self):
    huge_register = {"requirements": [requirement(f"R{i}") for i in range(2000)]}
    text = pfu.render_stage_data(huge_register, None, None, max_chars=2000)
    self.assertLessEqual(len(text), 2500)  # headers/fences add a little overhead
    self.assertIn("characters cut", text)


class ComparePredictionTest(unittest.TestCase):

  def test_no_observation_passes(self):
    result = pfu.compare_prediction({"id": "D1", "expected": 42}, None)
    self.assertTrue(result["pass"])
    self.assertEqual(result["kind"], "prediction")

  def test_numeric_within_range_passes(self):
    result = pfu.compare_prediction({"id": "D1", "range": [10, 20]}, 15)
    self.assertTrue(result["pass"])

  def test_numeric_outside_range_fails(self):
    result = pfu.compare_prediction({"id": "D1", "range": [10, 20]}, 25)
    self.assertFalse(result["pass"])

  def test_numeric_expected_within_tolerance_passes(self):
    result = pfu.compare_prediction({"id": "D1", "expected": 100.0}, 100.5)
    self.assertTrue(result["pass"])

  def test_numeric_expected_outside_tolerance_fails(self):
    result = pfu.compare_prediction({"id": "D1", "expected": 100.0}, 150.0)
    self.assertFalse(result["pass"])

  def test_zero_expected_handles_division_safely(self):
    result = pfu.compare_prediction({"id": "D1", "expected": 0.0}, 0.0)
    self.assertTrue(result["pass"])
    result2 = pfu.compare_prediction({"id": "D1", "expected": 0.0}, 5.0)
    self.assertFalse(result2["pass"])

  def test_string_expected_stripped_equality(self):
    result = pfu.compare_prediction({"id": "D1", "expected": " steel "}, "steel")
    self.assertTrue(result["pass"])

  def test_string_mismatch_fails(self):
    result = pfu.compare_prediction({"id": "D1", "expected": "steel"}, "aluminum")
    self.assertFalse(result["pass"])

  def test_fallback_equality_for_other_types(self):
    result = pfu.compare_prediction({"id": "D1", "expected": True}, True)
    self.assertTrue(result["pass"])


class RouterMatchingTest(unittest.TestCase):

  def _register(self, *statements, hard=True):
    reqs = [
        requirement(f"R{i}", hard_or_soft="hard" if hard else "soft", statement=s)
        for i, s in enumerate(statements)
    ]
    return {"requirements": reqs}

  def test_empty_lessons_match_nothing(self):
    register = self._register("beam deflection under load")
    self.assertEqual(pfu.match_lessons([], register), [])

  def test_lesson_with_no_conditions_always_matches(self):
    register = self._register("anything at all")
    lessons = [{"id": "L1", "applicability": {}, "data": "generic lesson"}]
    self.assertEqual(pfu.match_lessons(lessons, register), ["generic lesson"])

  def test_keyword_condition_matches(self):
    register = self._register("maximum cable ampacity must not be exceeded")
    lessons = [
        {
            "id": "L1",
            "applicability": {"any_keyword": ["ampacity", "voltage"]},
            "data": "cable sizing lesson",
        },
        {
            "id": "L2",
            "applicability": {"any_keyword": ["concrete", "rebar"]},
            "data": "concrete lesson",
        },
    ]
    self.assertEqual(pfu.match_lessons(lessons, register), ["cable sizing lesson"])

  def test_requires_hard_constraints_condition(self):
    register = self._register("a soft preference only", hard=False)
    lessons = [{"id": "L1", "applicability": {"requires_hard_constraints": True}, "data": "x"}]
    self.assertEqual(pfu.match_lessons(lessons, register), [])

  def test_min_requirement_count_condition(self):
    register = self._register("one", "two", "three")
    lessons = [{"id": "L1", "applicability": {"min_requirement_count": 5}, "data": "x"}]
    self.assertEqual(pfu.match_lessons(lessons, register), [])
    lessons2 = [{"id": "L2", "applicability": {"min_requirement_count": 2}, "data": "y"}]
    self.assertEqual(pfu.match_lessons(lessons2, register), ["y"])

  def test_any_check_method_condition_case_insensitive(self):
    register = {"requirements": [requirement("R1", check_method="Recompute With FEM")]}
    lessons = [{"id": "L1", "applicability": {"any_check_method": ["recompute with fem"]}, "data": "x"}]
    self.assertEqual(pfu.match_lessons(lessons, register), ["x"])

  def test_lesson_without_data_field_falls_back_to_whole_entry(self):
    register = self._register("anything")
    lessons = [{"id": "L1", "applicability": {}}]
    matched = pfu.match_lessons(lessons, register)
    self.assertEqual(matched, [{"id": "L1", "applicability": {}}])

  def test_non_dict_lesson_entries_are_skipped(self):
    register = self._register("anything")
    self.assertEqual(pfu.match_lessons(["not a dict", 5, None], register), [])

  def test_shipped_lessons_json_is_an_empty_list(self):
    # Guards against someone accidentally shipping task-specific lessons:
    # DOTU_STRUCTURAL_HARNESS.md section 5 requires lessons.json to ship
    # empty, since matched lessons reach every task's Plan stage as data.
    import json

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "lessons.json"), encoding="utf-8") as f:
      self.assertEqual(json.load(f), [])


class TimeBudgetMathTest(unittest.TestCase):

  def test_stage_cap_is_fraction_of_total(self):
    self.assertAlmostEqual(pfu.stage_cap_sec(6000, 0.10), 600)

  def test_stage_cap_floors_at_min(self):
    self.assertEqual(pfu.stage_cap_sec(100, 0.10, min_sec=60), 60)

  def test_stage_cap_ceils_at_max(self):
    self.assertEqual(pfu.stage_cap_sec(100000, 0.10, max_sec=1800), 1800)

  def test_stage_cap_handles_zero_or_negative_total(self):
    self.assertEqual(pfu.stage_cap_sec(0, 0.10, min_sec=60), 60)
    self.assertEqual(pfu.stage_cap_sec(-5, 0.10, min_sec=60), 60)

  def test_final_window_default_is_ten_percent_floored_at_300(self):
    self.assertAlmostEqual(pfu.final_window_sec(21600), 2160)
    self.assertEqual(pfu.final_window_sec(600), 300)  # 10% would be 60s, floored

  def test_final_window_honors_override(self):
    self.assertEqual(pfu.final_window_sec(21600, override_sec=600), 600)

  def test_final_window_override_still_floored_at_300(self):
    self.assertEqual(pfu.final_window_sec(21600, override_sec=10), 300)

  def test_emergency_mode_triggers_when_time_is_short(self):
    final = 300
    self.assertTrue(pfu.emergency_mode(time_left_sec=500, final_sec=final))
    self.assertFalse(pfu.emergency_mode(time_left_sec=5000, final_sec=final))

  def test_time_shares_worker_is_remainder_and_nonnegative(self):
    shares = pfu.time_shares(21600)
    total_overhead = shares["intake"] + shares["goals"] + shares["plan"] + shares["final"]
    self.assertAlmostEqual(shares["worker"], 21600 - total_overhead)
    self.assertGreaterEqual(shares["worker"], 0)

  def test_time_shares_worker_never_negative_on_tiny_budget(self):
    shares = pfu.time_shares(100)
    self.assertGreaterEqual(shares["worker"], 0)

  def test_time_shares_respects_override_final(self):
    shares = pfu.time_shares(21600, final_override_sec=900)
    self.assertEqual(shares["final"], 900)


class ModeSwitchTest(unittest.TestCase):

  def test_default_is_struct(self):
    mode = pfu.resolve_mode({})
    self.assertEqual(mode.name, "struct")
    self.assertFalse(mode.disable_plan)
    self.assertFalse(mode.disable_checker)

  def test_text_mode(self):
    self.assertEqual(pfu.resolve_mode({"PFU_MODE": "text"}).name, "text")

  def test_off_mode(self):
    self.assertEqual(pfu.resolve_mode({"PFU_MODE": "off"}).name, "off")

  def test_unknown_mode_falls_back_to_struct(self):
    self.assertEqual(pfu.resolve_mode({"PFU_MODE": "bogus"}).name, "struct")

  def test_case_insensitive(self):
    self.assertEqual(pfu.resolve_mode({"PFU_MODE": "TEXT"}).name, "text")

  def test_ablation_flags(self):
    mode = pfu.resolve_mode({"PFU_DISABLE_PLAN": "1", "PFU_DISABLE_CHECKER": "true"})
    self.assertTrue(mode.disable_plan)
    self.assertTrue(mode.disable_checker)

  def test_ablation_flags_false_by_default(self):
    mode = pfu.resolve_mode({"PFU_DISABLE_PLAN": "0", "PFU_DISABLE_CHECKER": "no"})
    self.assertFalse(mode.disable_plan)
    self.assertFalse(mode.disable_checker)


if __name__ == "__main__":
  unittest.main()
