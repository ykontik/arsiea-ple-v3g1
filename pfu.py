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

"""PFU stage logic: schemas, defect/error checks, the lesson router, and
time-budget math -- everything DOTU_STRUCTURAL_HARNESS.md says must be
enforced by harness *code*, not by prompt text.

This module has no dependency on `taskbridge`, `claude`, Docker, or the
network: every function here is a pure transform over plain dicts/lists, so
it is exercised directly by `tests/test_pfu.py` without a live session.
`serve.py` is the only file that calls `claude` and reads/writes files in the
task container; it calls into this module to decide what is valid, what
order things happen in, and what to send back to the model next.

## PFU stage -> function map

| PFU stage | Function here |
|---|---|
| 1-2. Intake register | `validate_register`, `REGISTER_SCHEMA` |
| 3. Goals (VC) | `validate_goals`, `goals_defects`, `GOALS_SCHEMA` |
| 4. Plan (predictor) | `validate_plan`, `PLAN_SCHEMA` |
| Router (Type-3 memory) | `match_lessons`, `extract_features` |
| 6. Checker / error vector | `build_error_vector`, `compare_prediction` |
| Time budget / emergency mode | `stage_cap_sec`, `final_window_sec`,
  `emergency_mode`, `time_shares` |
| Mode switch | `resolve_mode`, `Mode` |
| v3 (../DESIGN_V3_A_G.md) | `usd_cost`, `v3_final_window_sec`,
  `v3_reserve_sec`, `v3_should_verify`, `acceptance_*`, `g1_overall`,
  `g1_not_worse`, `verdict_items`, `g2_decide`, `g2_select`,
  `g3_regressions`, `v3_merge_final`, `v3_fail_text` |
"""

from __future__ import annotations

import dataclasses
import json
import os
import posixpath
import re
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# 0. A minimal, stdlib-only "JSON schema" checker.
#
# Not a general JSON Schema implementation -- just enough of one (type,
# required, properties, items, enum, minItems, minLength) to describe
# register.json/goals.json/plan.json and catch a model that wrote nonsense,
# without adding a third-party dependency to the model-facing part of the
# harness (taskbridge.py already needs `websockets`; this does not need
# anything).
# ---------------------------------------------------------------------------

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
}


def validate(schema: dict[str, Any], instance: Any, path: str = "$") -> list[str]:
  """Checks `instance` against a small subset of JSON Schema.

  Supported keywords: `type`, `required`, `properties`,
  `additionalProperties` (bool only), `items`, `enum`, `minItems`,
  `minLength`, `nullable` (custom: when `True`, `None` is accepted in
  addition to `type`).

  Args:
    schema: Schema dict, built from the keywords above.
    instance: The value to check.
    path: JSON-pointer-ish path used in error messages, for nested calls.

  Returns:
    A list of human-readable error strings; empty if `instance` is valid.
  """
  errors: list[str] = []
  if instance is None and schema.get("nullable"):
    return errors
  want = schema.get("type")
  if want is not None:
    py_type = _TYPES.get(want)
    if py_type is None:
      errors.append(f"{path}: unknown schema type {want!r}")
    elif want == "integer" and isinstance(instance, bool):
      errors.append(f"{path}: expected integer, got boolean")
    elif want == "boolean" and not isinstance(instance, bool):
      errors.append(f"{path}: expected boolean, got {type(instance).__name__}")
    elif want != "boolean" and not isinstance(instance, py_type):
      errors.append(f"{path}: expected {want}, got {type(instance).__name__}")
      return errors  # further checks would just be noise
  enum = schema.get("enum")
  if enum is not None and instance not in enum:
    errors.append(f"{path}: {instance!r} is not one of {enum!r}")
  if schema.get("type") == "string" and "minLength" in schema:
    if len(instance) < schema["minLength"]:
      errors.append(f"{path}: string shorter than {schema['minLength']}")
  if schema.get("type") == "array":
    if "minItems" in schema and len(instance) < schema["minItems"]:
      errors.append(f"{path}: array has fewer than {schema['minItems']} item(s)")
    item_schema = schema.get("items")
    if item_schema is not None:
      for i, item in enumerate(instance):
        errors += validate(item_schema, item, f"{path}[{i}]")
  if schema.get("type") == "object":
    required = schema.get("required") or []
    for key in required:
      if key not in instance:
        errors.append(f"{path}: missing required field {key!r}")
    props = schema.get("properties") or {}
    for key, sub in props.items():
      if key in instance:
        errors += validate(sub, instance[key], f"{path}.{key}")
    if schema.get("additionalProperties") is False:
      extra = set(instance) - set(props)
      if extra:
        errors.append(f"{path}: unexpected field(s) {sorted(extra)!r}")
  return errors


# ---------------------------------------------------------------------------
# 1-2. Intake: the requirements register.
# ---------------------------------------------------------------------------

REQUIREMENT_SCHEMA = {
    "type": "object",
    "required": ["id", "source", "statement", "hard_or_soft", "check_method"],
    "properties": {
        "id": {"type": "string", "minLength": 1},
        "source": {"type": "string", "minLength": 1},
        "statement": {"type": "string", "minLength": 1},
        "value": {"nullable": True},
        "units": {"type": "string", "nullable": True},
        "hard_or_soft": {"type": "string", "enum": ["hard", "soft"]},
        "check_method": {"type": "string", "minLength": 1},
        # v2-11 (DOTU type-3 algorithm: protected memory). Whether the record
        # establishes the facts this requirement depends on, and what the
        # deliverable must say when it does not.
        "evidence": {"type": "string", "enum": ["established", "not_established", "unknown"], "nullable": True},
        "if_not_established": {"type": "string", "nullable": True},
        # v2-12: scope binding. What the requirement concerns, where its value
        # comes from, and whether the two are the same thing.
        "applies_to": {"type": "string", "nullable": True},
        "value_from": {"type": "string", "nullable": True},
        "scope_match": {"type": "boolean", "nullable": True},
        # where the requirement comes from: the record itself, a rule outside
        # the record (code, standard, procedure), or implied by facts in it
        "source_kind": {"type": "string", "enum": ["record", "external_norm", "implied"], "nullable": True},
        # v2-14: for a rule that lives outside the record, the rule as the
        # model understands it (an assertion, not just "to be confirmed")
        "rule_as_understood": {"type": "string", "nullable": True},
    },
}

REGISTER_SCHEMA = {
    "type": "object",
    "required": ["requirements"],
    "properties": {
        "requirements": {"type": "array", "items": REQUIREMENT_SCHEMA},
        # Explicit "I looked and there genuinely are none" flag -- see
        # `validate_register`'s own docstring for why this matters.
        "no_hard_constraints": {"type": "boolean", "nullable": True},
    },
}


def validate_register(doc: Any) -> list[str]:
  """Validates an Intake register against `REGISTER_SCHEMA` plus the gate rule.

  DOTU_STRUCTURAL_HARNESS.md section 3, Intake row: "Without the register and
  without at least one hard requirement (or an explicit 'no hard
  requirements') -- repeat Intake, dont let it through." This function is
  that gate: schema errors from `validate` plus one extra rule the schema
  language above cannot express (a cross-field constraint between
  `requirements` and `no_hard_constraints`).

  Args:
    doc: Parsed JSON content of `register.json`, or anything (a schema
      mismatch is reported the same way a type error would be).

  Returns:
    A list of error strings; empty means the register is valid and the
    harness may proceed to Goals.
  """
  if not isinstance(doc, dict):
    return [f"$: expected object, got {type(doc).__name__}"]
  errors = validate(REGISTER_SCHEMA, doc)
  if errors:
    return errors
  requirements = doc.get("requirements") or []
  ids = [r["id"] for r in requirements if isinstance(r, dict) and "id" in r]
  dupes = sorted({i for i in ids if ids.count(i) > 1})
  if dupes:
    errors.append(f"$.requirements: duplicate id(s) {dupes!r}")
  for r in requirements:
    if not isinstance(r, dict):
      continue
    # v2-12: a value taken from a different source or scope than the one the
    # requirement concerns is not established, whatever the model says later
    if r.get("scope_match") is False and r.get("evidence") != "not_established":
      errors.append(
          f"$.requirements[{r.get('id')!r}]: scope_match is false (the value comes from"
          " a different source or scope), so evidence must be not_established"
      )
    # an external rule must be stated as understood, not only flagged for confirmation
    if r.get("source_kind") == "external_norm" and not (
        isinstance(r.get("rule_as_understood"), str) and r["rule_as_understood"].strip()
    ):
      errors.append(
          f"$.requirements[{r.get('id')!r}]: an external_norm requirement needs"
          " rule_as_understood (what the rule requires, as you understand it)"
      )
    # a rule that lives outside the record must say whether the record holds its text
    if r.get("source_kind") == "external_norm" and r.get("evidence") is None:
      errors.append(
          f"$.requirements[{r.get('id')!r}]: an external_norm requirement needs an"
          " evidence status (is the rule's text in the record?)"
      )
    if (
        r.get("evidence") == "not_established"
        and not (isinstance(r.get("if_not_established"), str) and r["if_not_established"].strip())
    ):
      errors.append(
          f"$.requirements[{r.get('id')!r}]: evidence is not_established, so"
          " if_not_established must say what the deliverable states instead"
      )
  has_hard = any(
      isinstance(r, dict) and r.get("hard_or_soft") == "hard"
      for r in requirements
  )
  if not has_hard and not doc.get("no_hard_constraints"):
    errors.append(
        "$: no hard requirement found and no_hard_constraints is not true;"
        " either extract at least one hard requirement or say explicitly"
        " there are none"
    )
  return errors


# ---------------------------------------------------------------------------
# 3. Goals (VC): deliverables, the hard-constraint gate, the objective, and
#    the forced-sacrifice priority order.
# ---------------------------------------------------------------------------

DELIVERABLE_SCHEMA = {
    "type": "object",
    "required": ["id", "path"],
    "properties": {
        "id": {"type": "string", "minLength": 1},
        "path": {"type": "string", "minLength": 1},
        "description": {"type": "string", "nullable": True},
    },
}

OBJECTIVE_SCHEMA = {
    "type": "object",
    "required": ["name", "direction"],
    "properties": {
        "name": {"type": "string", "minLength": 1},
        "direction": {"type": "string", "enum": ["minimize", "maximize"]},
        "description": {"type": "string", "nullable": True},
    },
}

GOALS_SCHEMA = {
    "type": "object",
    "required": ["deliverables", "hard_constraint_ids", "priority_order"],
    "properties": {
        "deliverables": {
            "type": "array",
            "items": DELIVERABLE_SCHEMA,
            "minItems": 1,
        },
        "hard_constraint_ids": {"type": "array", "items": {"type": "string"}},
        "objective": {**OBJECTIVE_SCHEMA, "nullable": True},
        "priority_order": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1,
        },
    },
}


def validate_goals(doc: Any) -> list[str]:
  """Schema-validates a Goals artifact (`goals.json`).

  Args:
    doc: Parsed JSON content of `goals.json`.

  Returns:
    A list of schema error strings (empty if well-formed). Semantic defects
    that need the register for context are `goals_defects`'s job, not this
    function's -- a goals.json can be well-formed JSON and still reference
    an id the register never defined.
  """
  if not isinstance(doc, dict):
    return [f"$: expected object, got {type(doc).__name__}"]
  return validate(GOALS_SCHEMA, doc)


def goals_defects(register: dict[str, Any], goals: dict[str, Any]) -> list[str]:
  """Finds the Goals-stage defects DOTU_STRUCTURAL_HARNESS.md names.

  "Ищет дефекты ВЦ: дубли, конфликт приоритетов, сдача без пути, жёсткое
  требование без метода проверки" -- duplicates, a priority conflict,
  a deliverable without a path, a hard constraint without a check method --
  plus unknown ids in either direction, which the design implies by saying
  the router "matches against register.json" (ids have to resolve).

  Args:
    register: The validated Intake register (`validate_register` already
      passed), as `{"requirements": [...], ...}`.
    goals: The Goals artifact, already schema-valid (`validate_goals`
      already passed).

  Returns:
    A list of defect strings; empty means Goals may be handed to Plan (or,
    with `PFU_DISABLE_PLAN`, straight to the Worker).
  """
  defects: list[str] = []
  deliverables = goals.get("deliverables") or []
  d_ids = [d["id"] for d in deliverables if isinstance(d, dict) and "id" in d]
  dupes = sorted({i for i in d_ids if d_ids.count(i) > 1})
  if dupes:
    defects.append(f"deliverables: duplicate id(s) {dupes!r}")
  for d in deliverables:
    if isinstance(d, dict) and not (d.get("path") or "").strip():
      defects.append(f"deliverable {d.get('id')!r} has no path")

  requirements = {
      r["id"]: r
      for r in (register.get("requirements") or [])
      if isinstance(r, dict) and "id" in r
  }
  hard_ids = list(goals.get("hard_constraint_ids") or [])
  hard_dupes = sorted({i for i in hard_ids if hard_ids.count(i) > 1})
  if hard_dupes:
    defects.append(f"hard_constraint_ids: duplicate id(s) {hard_dupes!r}")
  for hid in hard_ids:
    req = requirements.get(hid)
    if req is None:
      defects.append(f"hard_constraint_ids: unknown requirement id {hid!r}")
      continue
    if req.get("hard_or_soft") != "hard":
      defects.append(
          f"hard_constraint_ids: {hid!r} is marked"
          f" {req.get('hard_or_soft')!r} in the register, not hard"
      )
    if not (req.get("check_method") or "").strip():
      defects.append(f"hard constraint {hid!r} has no check_method")

  priority = list(goals.get("priority_order") or [])
  known = set(d_ids) | set(hard_ids)
  unknown_priority = [p for p in priority if p not in known]
  if unknown_priority:
    defects.append(f"priority_order: unknown id(s) {unknown_priority!r}")
  priority_dupes = sorted({p for p in priority if priority.count(p) > 1})
  if priority_dupes:
    defects.append(f"priority_order: duplicate id(s) {priority_dupes!r}; a conflicting priority")
  missing_from_priority = sorted(set(hard_ids) - set(priority))
  if missing_from_priority:
    defects.append(
        "priority_order: hard constraint(s)"
        f" {missing_from_priority!r} have no priority rank, so a forced"
        " sacrifice under time pressure has no way to decide to protect them"
        " first"
    )
  return defects


# ---------------------------------------------------------------------------
# 4. Plan (predictor): per-deliverable/decision predictions and the 2-3-way
#    cost comparisons for key choices.
# ---------------------------------------------------------------------------

PREDICTION_SCHEMA = {
    "type": "object",
    "required": ["id", "expected", "falsification_check"],
    "properties": {
        "id": {"type": "string", "minLength": 1},
        "about": {"type": "string", "nullable": True},
        "expected": {"nullable": True},
        "range": {"nullable": True},
        "falsification_check": {"type": "string", "minLength": 1},
    },
}

OPTION_SCHEMA = {
    "type": "object",
    "required": ["decision_id", "options", "criterion"],
    "properties": {
        "decision_id": {"type": "string", "minLength": 1},
        "options": {
            "type": "array",
            "minItems": 2,
            "items": {
                "type": "object",
                "required": ["name", "cost"],
                "properties": {
                    "name": {"type": "string", "minLength": 1},
                    "cost": {"nullable": True},
                    "rationale": {"type": "string", "nullable": True},
                },
            },
        },
        "criterion": {"type": "string", "minLength": 1},
    },
}

PLAN_SCHEMA = {
    "type": "object",
    "required": ["predictions"],
    "properties": {
        "predictions": {"type": "array", "items": PREDICTION_SCHEMA},
        "options": {"type": "array", "items": OPTION_SCHEMA, "nullable": True},
    },
}


def validate_plan(doc: Any) -> list[str]:
  """Schema-validates a Plan artifact (`plan.json`).

  Args:
    doc: Parsed JSON content of `plan.json`.

  Returns:
    A list of schema error strings (empty if well-formed).
  """
  if not isinstance(doc, dict):
    return [f"$: expected object, got {type(doc).__name__}"]
  return validate(PLAN_SCHEMA, doc)


# ---------------------------------------------------------------------------
# 6. Checker: the error vector.
#
# A "check" is one JSON object a checker script prints, in the shape
# `{"id": ..., "pass": bool, "observed": ..., "expected": ...}` -- the shape
# DOTU_STRUCTURAL_HARNESS.md's Checker row specifies. `kind` is this
# harness's own addition (not something the model is asked to print): the
# caller (`serve.py`) stamps it on after running a check, from where the
# check came from (a register hard constraint, a register soft one, a
# deliverable-existence check, or a Plan prediction's falsification check),
# since that is what decides error-vector order, and the model's check
# scripts have no reason to know this harness's own ordering scheme.
# ---------------------------------------------------------------------------

Kind = str  # "hard" | "soft" | "deliverable" | "prediction"


def build_error_vector(
    checks: Iterable[dict[str, Any]], priority_order: Iterable[str] = ()
) -> list[dict[str, Any]]:
  """Orders failed checks into the vector Repair receives.

  DOTU_STRUCTURAL_HARNESS.md section 3, Checker/Repair rows: the vector puts
  "failed hard constraints first, then prediction mismatches, then soft",
  and Repair's own priority for forced sacrifice follows Goals'
  `priority_order`. Deliverable-existence failures (a missing or unparsable
  file) are folded into the "hard" group: a deliverable that was never
  written fails every hard constraint that depends on it, and is at least as
  urgent as a hard constraint that was merely computed wrong.

  Args:
    checks: An iterable of check-result dicts, each with at least `id`,
      `pass`, and `kind` (`"hard"`, `"soft"`, `"deliverable"`, or
      `"prediction"`); dicts missing `kind` are treated as `"soft"` (fail
      safe: under-prioritized, never silently dropped).
    priority_order: Goals' `priority_order` list, used to rank failed hard
      constraints (and deliverable failures, matched by `id`) relative to
      each other. An id not in `priority_order` sorts after every id that
      is, in the original order among themselves.

  Returns:
    The failed checks only, re-ordered: hard and deliverable failures (by
    `priority_order`, ties broken by original order), then prediction
    mismatches (original order), then soft failures (original order).
  """
  order = {pid: i for i, pid in enumerate(priority_order)}
  failed = [c for c in checks if not c.get("pass")]

  def rank(check: dict[str, Any]) -> tuple[int, int]:
    return (order.get(check.get("id"), len(order)), failed.index(check))

  hard = sorted(
      (c for c in failed if c.get("kind") in ("hard", "deliverable")),
      key=rank,
  )
  prediction = [c for c in failed if c.get("kind") == "prediction"]
  soft = [c for c in failed if c.get("kind") not in ("hard", "deliverable", "prediction")]
  return hard + prediction + soft


_NUMBER = (int, float)
_RELATIVE_TOLERANCE = 0.01  # 1%: predictions are estimates, not exact values
_MAX_CATEGORICAL = 40  # longer strings are free text, not comparable


def compare_prediction(prediction: dict[str, Any], observed: Any) -> dict[str, Any]:
  """Checks one Plan prediction against what the Checker stage actually found.

  This is the "prediction mismatch" half of the error vector
  (`build_error_vector`'s `kind="prediction"` group): a hard/soft check can
  pass (the deliverable meets the constraint) while the *value* the Worker
  landed on is far from what Plan predicted, which is itself worth surfacing
  to Repair as a signal that the Plan's model of the task was off, per
  DOTU_STRUCTURAL_HARNESS.md's predictor-corrector framing (section 1,
  "Текущие данные периодически обнуляют накопленную ошибку прогноза").

  Args:
    prediction: One entry of `plan.json`'s `predictions` (already
      schema-valid per `validate_plan`): `{"id", "expected", "range",
      "falsification_check"}`.
    observed: The value the Checker stage's own check script reported for
      this same `id` (its `observed` field), or `None` if nothing checked
      this id.

  Returns:
    A check dict `{"id", "pass", "observed", "expected", "kind":
    "prediction"}`. `pass` is `True` when `observed` is `None` (nothing to
    compare against is not a mismatch); when a `range` of `[low, high]` is
    given and `observed` is numeric, `pass` is whether it falls inside;
    otherwise `pass` compares `observed` to `expected` (numeric values
    within `_RELATIVE_TOLERANCE`, strings by stripped equality, anything
    else by `==`).
  """
  pid = prediction.get("id")
  expected = prediction.get("expected")
  rng = prediction.get("range")
  if observed is None:
    # nothing was observed for this id: UNKNOWN, not a confirmed match
    return {"id": pid, "pass": True, "comparable": False, "observed": None, "expected": expected, "kind": "prediction"}
  if (
      isinstance(rng, (list, tuple))
      and len(rng) == 2
      and isinstance(observed, _NUMBER)
      and not isinstance(observed, bool)
  ):
    low, high = rng
    ok = isinstance(low, _NUMBER) and isinstance(high, _NUMBER) and low <= observed <= high
    return {"id": pid, "pass": ok, "observed": observed, "expected": rng, "kind": "prediction"}
  if isinstance(expected, _NUMBER) and not isinstance(expected, bool) and isinstance(observed, _NUMBER) and not isinstance(observed, bool):
    denom = abs(expected) if expected else 1.0
    ok = abs(observed - expected) / denom <= _RELATIVE_TOLERANCE
    return {"id": pid, "pass": ok, "observed": observed, "expected": expected, "kind": "prediction"}
  if (
      isinstance(expected, str)
      and isinstance(observed, str)
      and len(expected) <= _MAX_CATEGORICAL
      and len(observed) <= _MAX_CATEGORICAL
  ):
    # short categorical values only; free text can never be "equal"
    return {
        "id": pid,
        "pass": expected.strip() == observed.strip(),
        "observed": observed,
        "expected": expected,
        "kind": "prediction",
    }
  if isinstance(expected, bool) and isinstance(observed, bool):
    return {"id": pid, "pass": observed == expected, "observed": observed, "expected": expected, "kind": "prediction"}
  # v2-7: anything else (free text, an object or list against a number or a
  # string, a number against text) cannot be compared, so it is UNKNOWN:
  # not a failure, and not a pass either. trial3's six "failing" checks were
  # all this case (a text prediction against a structured observation).
  return {
      "id": pid,
      "pass": True,
      "comparable": False,
      "observed": observed,
      "expected": expected,
      "kind": "prediction",
  }


def render_stage_data(
    register: dict[str, Any] | None,
    goals: dict[str, Any] | None,
    plan: dict[str, Any] | None,
    lessons: list[Any] | None = None,
    max_chars: int = 20_000,
) -> str:
  """Renders register/goals/plan/lessons as DATA for the Worker's first turn.

  DOTU_STRUCTURAL_HARNESS.md section 3, Worker row: "given register/goals/
  plan as DATA (a compact rendered summary injected in the first user
  turn), not as rules text." This is that render: a labelled dump of
  whatever stages actually produced something (a stage the harness fell
  back on after Intake/Goals/Plan never validated still renders its
  fallback content the same way -- the Worker needs to see it either way).

  Args:
    register: The Intake register (validated or fallback), or `None` if
      Intake produced nothing at all.
    goals: The Goals artifact, or `None`.
    plan: The Plan artifact, or `None` (also `None` in emergency mode or
      with `PFU_DISABLE_PLAN`, where Plan is skipped outright).
    lessons: Router-matched lesson data (`match_lessons`'s output), or
      `None`/empty if none matched.
    max_chars: Clips the whole block to this many characters (middle-cut,
      per-section) so a very large register cannot dominate the first turn.

  Returns:
    A `"## ..."`-sectioned Markdown string; an empty register/goals/plan is
    rendered as present-but-empty, not omitted, so the Worker knows Intake
    ran rather than wondering if this harness forgot to pass anything.
  """
  sections = []
  if register is not None:
    sections.append(("Requirements register (from Intake)", json.dumps(register, indent=2)))
  if goals is not None:
    sections.append(("Goals", json.dumps(goals, indent=2)))
  if plan is not None:
    sections.append(("Plan (predictions and options)", json.dumps(plan, indent=2)))
  if lessons:
    sections.append(("Applicable general lessons", json.dumps(lessons, indent=2)))
  if not sections:
    return ""
  per_section = max(500, max_chars // len(sections))
  parts = []
  for title, body in sections:
    if len(body) > per_section:
      cut = len(body) - per_section
      body = body[: per_section // 2] + f"\n...[{cut} characters cut]...\n" + body[-per_section // 2 :]
    parts.append(f"## {title}\n\n```json\n{body}\n```")
  return "\n\n".join(parts)


def normalize_prediction_ids(plan: Any) -> Any:
  """Renames Plan predictions to `P1..Pn` so they never collide with `R*`/`D*` ids.

  The probe scripts the Checker writes for each prediction are named after
  these ids, and `kind="probe"` is recognized by the `P<digits>` pattern.

  Args:
    plan: A validated plan, or anything else (returned unchanged).

  Returns:
    A copy of the plan with predictions renamed in order; the old id is kept
    as `original_id` when it differed.
  """
  if not isinstance(plan, dict) or not isinstance(plan.get("predictions"), list):
    return plan
  out = []
  for i, pred in enumerate(plan["predictions"], start=1):
    if not isinstance(pred, dict):
      out.append(pred)
      continue
    new = dict(pred)
    if pred.get("id") != f"P{i}":
      new["original_id"] = pred.get("id")
    new["id"] = f"P{i}"
    out.append(new)
  return {**plan, "predictions": out}


def check_counts(checks: Iterable[dict[str, Any]]) -> dict[str, int]:
  """Counts checks so that UNKNOWN is never reported as a confirmed pass.

  Args:
    checks: Check-result dicts. A check with `comparable: false` is UNKNOWN
      (its `pass` is `True` only so that it never blocks a run).

  Returns:
    `{"total", "passed", "failed", "unknown"}`; `passed` excludes unknown.
  """
  total = passed = failed = unknown = 0
  for c in checks:
    total += 1
    if not c.get("pass"):
      failed += 1
    elif c.get("comparable") is False:
      unknown += 1
    else:
      passed += 1
  return {"total": total, "passed": passed, "failed": failed, "unknown": unknown}


def prediction_signals(checks: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
  """Returns the real (comparable) prediction mismatches of one check list.

  A real mismatch is the predictor's error signal: the plan's estimate was
  off. It is not by itself a defect of the deliverable.

  Args:
    checks: Check-result dicts, as `checks_with_predictions` returns them.

  Returns:
    The failed `kind="prediction"` checks, as `{"id", "observed", "expected"}`.
  """
  return [
      {"id": c.get("id"), "observed": c.get("observed"), "expected": c.get("expected")}
      for c in checks
      if c.get("kind") == "prediction" and not c.get("pass") and c.get("comparable") is not False
  ]


def register_extension_errors(first: Any, new: Any) -> list[str]:
  """Checks that `new` only extends the `first` Intake register.

  Args:
    first: The register from the first Intake call.
    new: The register from the completeness pass.

  Returns:
    Error strings; empty when `new` keeps every id of `first` and downgrades
    no hard requirement to soft.
  """
  def by_id(doc: Any) -> dict[str, Any]:
    reqs = doc.get("requirements") if isinstance(doc, dict) else None
    return {
        str(r.get("id")): r
        for r in (reqs if isinstance(reqs, list) else [])
        if isinstance(r, dict) and r.get("id") is not None
    }

  old_ids, new_ids = by_id(first), by_id(new)
  errors = []
  for rid, req in old_ids.items():
    if rid not in new_ids:
      errors.append(f"requirement {rid} of the first register is missing; keep every existing id")
    elif req.get("hard_or_soft") == "hard" and new_ids[rid].get("hard_or_soft") != "hard":
      errors.append(f"requirement {rid} was hard; do not downgrade it")
  return errors


def stalled_note(stalled_rounds: int) -> str:
  """Extra Repair text when the failing set has not changed for some rounds.

  Args:
    stalled_rounds: Consecutive rounds with an unchanged failing set.

  Returns:
    Empty for 0, otherwise a short note asking for a different approach.
  """
  if stalled_rounds <= 0:
    return ""
  return (
      f"\n\nThe same checks failed after the previous {stalled_rounds} repair"
      " round(s). Do not repeat the same fix. Re-derive the cause from the"
      " task's own documents. If a check itself reads the source wrongly,"
      " correct the check; otherwise change the deliverable."
  )


def error_vector_text(vector: list[dict[str, Any]]) -> str:
  """Renders an error vector as the Repair stage's next user turn.

  Rendered as data (one line per failed check: id, observed, expected), per
  DOTU_STRUCTURAL_HARNESS.md's instruction that register/goals/plan reach
  the Worker "as DATA ..., not as rules text" -- the same applies to the
  error vector the Repair loop sends back.

  Args:
    vector: The ordered list `build_error_vector` returned.

  Returns:
    A short, model-readable summary, empty-vector case included.
  """
  if not vector:
    return "All checks passed."
  lines = ["Checks failed (fix the cause, highest priority first):"]
  for c in vector:
    line = (
        f"- [{c.get('kind', 'soft')}] {c.get('id')}: observed={c.get('observed')!r}"
        f" expected={c.get('expected')!r}"
    )
    if c.get("kind") == "prediction":
      line += (
          " (the plan's estimate differed from the result; change the"
          " deliverable only if the result itself is wrong, not to match the estimate)"
      )
    lines.append(line)
  return "\n".join(lines)


# ---------------------------------------------------------------------------
# Router (Type-3 memory): static lessons, matched by register features.
# ---------------------------------------------------------------------------


def extract_features(register: dict[str, Any]) -> dict[str, Any]:
  """Derives simple matchable features from a validated Intake register.

  Kept deliberately small and generic (DOTU_STRUCTURAL_HARNESS.md section 5:
  "Формат артефактов этапов одинаков для всех задач. Узнавания задачи
  нет.") -- these are statistics about the register's shape and vocabulary,
  never a task id, path, or verbatim excerpt long enough to fingerprint one
  task.

  Args:
    register: A validated Intake register.

  Returns:
    `{"has_hard_constraints": bool, "requirement_count": int,
    "check_methods": set[str], "keywords": set[str]}`. `keywords` is the
    lowercased word set of every requirement's `statement`, stopword-free
    only in the trivial sense of requiring length > 3.
  """
  requirements = register.get("requirements") or []
  keywords: set[str] = set()
  check_methods: set[str] = set()
  for r in requirements:
    if not isinstance(r, dict):
      continue
    keywords |= {
        w for w in re.findall(r"[a-zA-Z]+", (r.get("statement") or "").lower())
        if len(w) > 3
    }
    if r.get("check_method"):
      check_methods.add(str(r["check_method"]).strip().lower())
  return {
      "has_hard_constraints": any(
          isinstance(r, dict) and r.get("hard_or_soft") == "hard"
          for r in requirements
      ),
      "requirement_count": len(requirements),
      "check_methods": check_methods,
      "keywords": keywords,
  }


def lesson_applies(lesson: dict[str, Any], features: dict[str, Any]) -> bool:
  """Decides whether one lesson's `applicability` matches `features`.

  Supported `applicability` keys (all optional; a lesson with none always
  applies):

  - `requires_hard_constraints` (bool): must equal
    `features["has_hard_constraints"]`.
  - `min_requirement_count` (int): `features["requirement_count"]` must be
    at least this.
  - `any_keyword` (list[str]): at least one must be in
    `features["keywords"]`.
  - `any_check_method` (list[str]): at least one (case-insensitive) must be
    in `features["check_methods"]`.

  Args:
    lesson: One entry of `lessons.json`, with an `"applicability"` dict.
    features: `extract_features`'s output for the current task.

  Returns:
    Whether every present condition in `applicability` is satisfied.
  """
  cond = lesson.get("applicability") or {}
  if "requires_hard_constraints" in cond:
    if cond["requires_hard_constraints"] != features.get("has_hard_constraints"):
      return False
  if "min_requirement_count" in cond:
    if features.get("requirement_count", 0) < cond["min_requirement_count"]:
      return False
  if "any_keyword" in cond:
    wanted = {w.lower() for w in cond["any_keyword"]}
    if not wanted & features.get("keywords", set()):
      return False
  if "any_check_method" in cond:
    wanted = {w.lower() for w in cond["any_check_method"]}
    if not wanted & features.get("check_methods", set()):
      return False
  return True


def match_lessons(
    lessons: Iterable[dict[str, Any]], register: dict[str, Any]
) -> list[dict[str, Any]]:
  """Router: picks the lessons applicable to this task's register.

  DOTU_STRUCTURAL_HARNESS.md section 3: "Router (код) подбирает уроки по
  признакам из реестра Intake и передаёт их в Plan как данные, а не как
  общий текст в промпте." The harness code does the matching; only the
  matched lessons' own `data` payload goes to Plan.

  Args:
    lessons: The full static list from `lessons.json` (ships empty).
    register: The current task's validated Intake register.

  Returns:
    The `data` (or whole entry, if a lesson has no separate `data` field) of
    every lesson whose `applicability` matches, in `lessons`' own order.
  """
  features = extract_features(register)
  matched = []
  for lesson in lessons:
    if not isinstance(lesson, dict):
      continue
    if lesson_applies(lesson, features):
      matched.append(lesson.get("data", lesson))
  return matched


# ---------------------------------------------------------------------------
# Time budget math and the mode switch.
# ---------------------------------------------------------------------------


def stage_cap_sec(
    total_sec: float, fraction: float, min_sec: float = 60.0, max_sec: float = 1800.0
) -> float:
  """Computes one stage's wall-time cap as a clamped fraction of the total.

  DOTU_STRUCTURAL_HARNESS.md section 6: "Time budget per stage from
  session.limits/time_left (caps for Intake/Goals/Plan as fractions; tasks
  often finish in 15-30 min of a 6 h limit -- do not waste wall time)."

  Args:
    total_sec: The task's total time budget (`limits.agent_timeout_sec`).
    fraction: This stage's share of `total_sec`.
    min_sec: Floor, so a short-timed task still gets a usable Intake call.
    max_sec: Ceiling, so a 6-hour task does not let Intake alone run for an
      hour.

  Returns:
    `total_sec * fraction`, clamped to `[min_sec, max_sec]`.
  """
  if total_sec <= 0:
    return min_sec
  return max(min_sec, min(max_sec, total_sec * fraction))


# Default per-stage fractions, named so serve.py and tests share one source
# of truth instead of repeating magic numbers.
INTAKE_FRACTION = 0.10
GOALS_FRACTION = 0.05
PLAN_FRACTION = 0.10


def final_window_sec(total_sec: float, override_sec: float | None = None) -> float:
  """Computes the Finalize window (PFU 8), honoring `PFU_FINAL_SEC`.

  "a harness timer stops the Worker at T - PFU_FINAL_SEC (default 10% of
  limit, min 300 s)."

  Args:
    total_sec: The task's total time budget.
    override_sec: An explicit `PFU_FINAL_SEC` value, if the environment set
      one; `None` to use the 10%-with-a-300s-floor default.

  Returns:
    The number of seconds before the deadline Finalize should start.
  """
  if override_sec is not None:
    return max(300.0, float(override_sec))
  return max(300.0, total_sec * 0.10)


def check_reserve_sec(total_sec: float) -> float:
  """Time kept free for the Checker/Repair loop after the Worker.

  Args:
    total_sec: The task's total time budget.

  Returns:
    20% of the budget, at least 600 s.
  """
  return max(600.0, total_sec * 0.20)


def worker_cap_sec(time_left_sec: float, final_sec: float, reserve_sec: float) -> float:
  """Wall-time cap for the Worker's first call, so later stages keep their time.

  The Worker must not run to the session deadline: the Finalize window and
  the Checker/Repair reserve are protected by stopping the Worker early.

  Args:
    time_left_sec: `session.time_left()` when the Worker starts.
    final_sec: The Finalize window (`final_window_sec`).
    reserve_sec: The Checker/Repair reserve (`check_reserve_sec`).

  Returns:
    `time_left - final - reserve`; when that is not positive (a very short
    budget), half of what is left after the Finalize window, never below 60 s.
  """
  cap = time_left_sec - final_sec - reserve_sec
  if cap > 0:
    return cap
  return max(60.0, (time_left_sec - final_sec) / 2)


def emergency_mode(time_left_sec: float, final_sec: float) -> bool:
  """Decides whether to drop into the ПФУ "emergency" (type-1) regime.

  DOTU_STRUCTURAL_HARNESS.md section 3, "Тип алгоритма": "Аварийный режим --
  переход к типу 1 при нехватке времени. Он включается по таймеру обвязки и
  идёт по порядку ВЦ: сначала закрыть гейт." Emergency mode (section 6:
  "skip Plan, keep Checker on hard constraints only") engages once there is
  not meaningfully more time left than the Finalize window itself needs --
  three times `final_sec`, so there is still room for at least one Checker
  pass and one Repair round before Finalize has to take over.

  Args:
    time_left_sec: `session.time_left()` at the point this is checked
      (typically right before Plan would start).
    final_sec: This task's Finalize window, from `final_window_sec`.

  Returns:
    `True` if Plan should be skipped and Checker restricted to hard
    constraints only.
  """
  return time_left_sec < final_sec * 3


def time_shares(
    total_sec: float,
    *,
    intake_fraction: float = INTAKE_FRACTION,
    goals_fraction: float = GOALS_FRACTION,
    plan_fraction: float = PLAN_FRACTION,
    final_override_sec: float | None = None,
) -> dict[str, float]:
  """Bundles every stage's time cap for one task into a single dict.

  Args:
    total_sec: The task's total time budget.
    intake_fraction: Override for `INTAKE_FRACTION` (ablation/testing).
    goals_fraction: Override for `GOALS_FRACTION`.
    plan_fraction: Override for `PLAN_FRACTION`.
    final_override_sec: `PFU_FINAL_SEC`, if set.

  Returns:
    `{"intake": ..., "goals": ..., "plan": ..., "final": ...,
    "worker": ...}` in seconds; `"worker"` is whatever remains of
    `total_sec` after the other four (never negative).
  """
  intake = stage_cap_sec(total_sec, intake_fraction)
  goals = stage_cap_sec(total_sec, goals_fraction)
  plan = stage_cap_sec(total_sec, plan_fraction)
  final = final_window_sec(total_sec, final_override_sec)
  worker = max(0.0, total_sec - intake - goals - plan - final)
  return {"intake": intake, "goals": goals, "plan": plan, "final": final, "worker": worker}


# ---------------------------------------------------------------------------
# Mode switch (controlled experiments) and ablations.
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Mode:
  """Resolved `PFU_MODE` plus ablation flags for one run.

  Attributes:
    name: `"struct"` (the S arm: every stage enforced by code), `"text"`
      (the T arm: no stages, the PFU procedure appended as prompt text
      only), `"off"` (the N arm: draft1 behaviour, generic discipline
      prompt only), or, from ../DESIGN_V3_A_G.md, `"v3a"` (variant A: one
      Worker session on the N base with extraction, time/dollar caps, a
      wrap-up and a deliverable gate) or `"v3g"` (A plus G: a fresh
      Verifier session, a code-side evidence filter, one Correction and a
      regression guard).
    disable_plan: `PFU_DISABLE_PLAN` ablation; only meaningful when
      `name == "struct"`.
    disable_checker: `PFU_DISABLE_CHECKER` ablation; only meaningful when
      `name == "struct"`.
  """

  name: str
  disable_plan: bool = False
  disable_checker: bool = False


_TRUE = {"1", "true", "yes", "on"}


def resolve_mode(env: dict[str, str] | None = None) -> Mode:
  """Resolves `PFU_MODE`/`PFU_DISABLE_PLAN`/`PFU_DISABLE_CHECKER` from env.

  DOTU_STRUCTURAL_HARNESS.md section 4: "Mode switch for controlled
  experiments (env PFU_MODE): 'struct' (default, ...), 'text' (... the T
  arm), 'off' (draft1 behaviour ... the N arm). Also PFU_DISABLE_PLAN,
  PFU_DISABLE_CHECKER for ablations."

  Args:
    env: Environment mapping to read from; defaults to `os.environ`.

  Returns:
    A `Mode`. An unrecognized `PFU_MODE` value falls back to `"struct"`
    (fail toward the safer, fully-enforced arm, not toward "off").
  """
  env = os.environ if env is None else env
  name = (env.get("PFU_MODE") or "struct").strip().lower()
  if name not in ("struct", "text", "off") + V3_MODES:
    name = "struct"
  return Mode(
      name=name,
      disable_plan=(env.get("PFU_DISABLE_PLAN") or "").strip().lower() in _TRUE,
      disable_checker=(env.get("PFU_DISABLE_CHECKER") or "").strip().lower() in _TRUE,
  )


# ---------------------------------------------------------------------------
# v3 (../DESIGN_V3_A_G.md, variants A and A+G). Pure functions only, like the
# rest of this module: serve.py does every container read/write and every
# `claude` call, and calls into these to decide budgets, gate outcomes, which
# reviewer findings carry evidence, and whether a correction is kept.
# ---------------------------------------------------------------------------

V3_MODES = ("v3a", "v3g")
V3_VERSION = "3.0.1"  # v3g.1: v3 + reading .zip deliverables (bug fix only)

# API list prices the design's cost analysis uses (USD per million tokens):
# fresh input (cache writes included), cache reads, output.
V3_PRICE_INPUT = 4.0
V3_PRICE_CACHE_READ = 0.20
V3_PRICE_OUTPUT = 20.0

# Design section 2, the "Предел" column. Dollar figures are the soft cap of
# the whole task at the end of S1, and the increment each later step may add.
V3_WORKER_USD = 7.0
V3_WRAPUP_USD = 1.0
V3_FIX_USD = 1.0
V3_VERIFIER_USD = 1.5
V3_CORRECTION_USD = 1.5
V3_FIX_SEC = 600.0
V3_VERIFIER_MAX_SEC = 1200.0
V3_CORRECTION_SEC = 1200.0
V3_EXTRACT_SEC = 90.0
V3_GATE_SEC = 30.0
V3_EVIDENCE_SEC = 120.0
V3_MAX_ADDED_HARD = 6
V3_MAX_TRACED_FAILS = 8
# "сначала требования задания, безопасности и норм": the order G2 keeps fails in
V3_PRIORITY = ("task", "safety", "code", "other")
_BASIS_PRIORITY = {"instruction": "task", "external_code": "code"}
# Design section 6a: premises of material claims (applicability, not arithmetic).
V3_MAX_MATERIAL_CLAIMS = 5
V3_MAX_PREMISES = 6
V3_PREMISE_KINDS = ("geometry", "level", "load", "material", "condition", "time", "scope")
V3_PREMISE_STATUS = ("applies", "differs", "unknown")
V3_PREMISE_PRIORITY = "safety"  # 6a.5: premise findings rank with the safety requirements
V3_PREMISE_NUM_TOL = 0.02  # relative; the numeric mismatch is a log signal, never a verdict


def usd_cost(counted: dict[str, Any]) -> float:
  """Prices one `serve.Events.counted`-shaped token tally in USD.

  `input_tokens` there already includes both cache fields (`Session.usage`'s
  own convention), so the fresh part is `input_tokens - cache_read_tokens`.

  Args:
    counted: `{"input_tokens", "output_tokens", "cache_read_tokens"}`.

  Returns:
    The cost at `V3_PRICE_*` per million tokens.
  """
  read = max(0, int(counted.get("cache_read_tokens", 0) or 0))
  fresh = max(0, int(counted.get("input_tokens", 0) or 0) - read)
  out = max(0, int(counted.get("output_tokens", 0) or 0))
  return (fresh * V3_PRICE_INPUT + read * V3_PRICE_CACHE_READ + out * V3_PRICE_OUTPUT) / 1e6


def v3_final_window_sec(total_sec: float, override_sec: float | None = None) -> float:
  """The v3 Finalize window F (design section 6: Codex's formula).

  `min(0.25 T, max(300, 0.1 T))`: the 300 s floor of `final_window_sec`
  would otherwise take a large share of a short task.

  Args:
    total_sec: The task's total time budget T.
    override_sec: `PFU_FINAL_SEC`, if set (experiments only).

  Returns:
    Seconds before the deadline that only the wrap-up and the gates may use.
  """
  if override_sec is not None:
    return max(60.0, float(override_sec))
  if total_sec <= 0:
    return 300.0
  return min(0.25 * total_sec, max(300.0, 0.10 * total_sec))


def v3_reserve_sec(total_sec: float) -> float:
  """The reserve R for variant G's Verifier/Correction: `max(900, 0.1 T)`."""
  return max(900.0, 0.10 * total_sec)


def v3_wrapup_cap_sec(final_sec: float) -> float:
  """S1w's time cap: the Finalize window minus a minute for the gates."""
  return max(0.0, final_sec - 60.0)


def v3_verifier_cap_sec(reserve_sec: float) -> float:
  """S2's time cap: `min(0.6 R, 20 min)`, leaving the rest of R to S3/G3."""
  return min(0.6 * reserve_sec, V3_VERIFIER_MAX_SEC)


def v3_should_verify(time_left_sec: float | None, reserve_sec: float, spent_usd: float) -> bool:
  """S2 runs only "если осталось > R и потрачено < $7" (design section 2)."""
  enough_time = time_left_sec is None or time_left_sec > reserve_sec
  return enough_time and spent_usd < V3_WORKER_USD


def v3_time_note(time_left_sec: float | None) -> str:
  """The time-left line for a USER turn.

  v3 keeps the system prompt byte-identical for the Worker, its wrap-up and
  its correction so that every `--resume` reads the cached prefix; the
  changing "minutes left" therefore rides in the user turn instead.
  """
  if time_left_sec is None:
    return ""
  return f"[harness] Time left for the whole task: about {max(0, int(time_left_sec // 60))} minutes."


def v3_merge_final(previous: str, new: str) -> str:
  """The final message after a Worker resume (S1w, S1f, S3).

  The resume prompts ask for the complete summary again; when the reply is
  only a short note while a full summary already exists, the earlier
  summary is kept and the note follows it, so a one-line "fixed it" never
  replaces what the graders read. Both parts are the executor's own text:
  nothing from the harness is added (design section 4).

  Args:
    previous: The last accepted final message.
    new: The final message after the resume.

  Returns:
    The message to keep.
  """
  previous, new = (previous or "").strip(), (new or "").strip()
  if not new or new == previous:
    return previous
  if not previous:
    return new
  if len(new) < 200 and len(previous) >= 600 and new not in previous:
    return previous + "\n\n" + new
  return new


# --- acceptance.json (the Worker's own acceptance image, design section 2) --

ACCEPTANCE_SCHEMA = {
    "type": "object",
    "properties": {
        "deliverables": {"type": "array", "items": {
            "type": "object", "required": ["path"],
            "properties": {"path": {"type": "string", "minLength": 1}, "format": {"type": "string"}},
        }},
        "hard": {"type": "array", "items": {
            "type": "object", "required": ["id", "req"],
            "properties": {
                "id": {"type": "string", "minLength": 1},
                "req": {"type": "string"},
                "basis": {"type": "string", "enum": ["instruction", "record", "external_code", "derived"]},
                "source": {"type": "string"},
                "check": {"type": "string", "enum": ["compute", "cite", "present"]},
            },
        }},
        "claims": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "asserted_by": {"type": "string"},
                "source": {"type": "string"},
                "material": {"type": "boolean"},
                "premises": {"type": "array", "items": {
                    "type": "object", "required": ["premise"],
                    "properties": {
                        "premise": {"type": "string", "minLength": 1},
                        "kind": {"type": "string", "enum": list(V3_PREMISE_KINDS)},
                        "value": {},
                        "source": {"type": "string"},
                        "site_source": {"type": "string", "nullable": True},
                        "status": {"type": "string", "enum": list(V3_PREMISE_STATUS)},
                    },
                }},
            },
        }},
        "forecast": {"type": "array"},
    },
}


def acceptance_errors(doc: Any) -> list[str]:
  """Schema problems in `/tmp/v3/acceptance.json`, for the log only.

  v3 never retries or blocks on this file (that was S's cost); the gates
  simply use whatever parts of it are usable.
  """
  return validate(ACCEPTANCE_SCHEMA, doc)


def acceptance_deliverables(doc: Any, workdir: str) -> list[dict[str, str]]:
  """The declared deliverables as absolute paths (relative ones from `workdir`)."""
  out: list[dict[str, str]] = []
  seen: set[str] = set()
  if not isinstance(doc, dict):
    return out
  for d in doc.get("deliverables") or []:
    if not isinstance(d, dict) or not isinstance(d.get("path"), str) or not d["path"].strip():
      continue
    raw = d["path"].strip()
    path = posixpath.normpath(raw if raw.startswith("/") else posixpath.join(workdir or "/", raw))
    if path in seen:
      continue
    seen.add(path)
    out.append({"path": path, "format": str(d.get("format") or "")})
  return out


def acceptance_hard(doc: Any) -> list[dict[str, Any]]:
  """The declared hard requirements that carry an id."""
  if not isinstance(doc, dict):
    return []
  return [
      h for h in (doc.get("hard") or [])
      if isinstance(h, dict) and isinstance(h.get("id"), (str, int)) and str(h["id"]).strip()
  ]


def acceptance_premises(doc: Any) -> tuple[Any, list[dict[str, Any]], dict[str, int]]:
  """The premises of the material claims, capped, with harness ids (design 6a.1).

  Only the first `V3_MAX_MATERIAL_CLAIMS` claims marked `"material": true`
  keep premises, at most `V3_MAX_PREMISES` each (entries without premise
  text do not count). Each kept premise gets the id `M<claim>.P<n>`, the
  key the Verifier's `premise` items must use. Premises on any other claim
  are dropped (counted, never silently), and an over-cap claim loses its
  `material` mark, so the copy shows the Verifier exactly what is checked.
  The Worker's own file is never rewritten.

  Args:
    doc: Parsed `/tmp/v3/acceptance.json` (or anything).

  Returns:
    `(copy, premises, stats)`: the doc with the caps applied and ids added
    (`doc` itself when it has no claim list), the flat premise list
    (`{"id", "claim", "claim_source", "premise", ...}`) and
    `{"material", "material_over_cap", "premises", "premises_dropped"}`.
  """
  stats = {"material": 0, "material_over_cap": 0, "premises": 0, "premises_dropped": 0}
  if not isinstance(doc, dict) or not isinstance(doc.get("claims"), list):
    return doc, [], stats
  claims: list[Any] = []
  premises: list[dict[str, Any]] = []
  for claim in doc["claims"]:
    if not isinstance(claim, dict):
      claims.append(claim)
      continue
    raw = claim.get("premises") if isinstance(claim.get("premises"), list) else []
    bare = {k: v for k, v in claim.items() if k != "premises"}
    if claim.get("material") is not True:
      stats["premises_dropped"] += len(raw)
      claims.append(bare)
      continue
    stats["material"] += 1
    if stats["material"] > V3_MAX_MATERIAL_CLAIMS:
      stats["material_over_cap"] += 1
      stats["premises_dropped"] += len(raw)
      claims.append({k: v for k, v in bare.items() if k != "material"})
      continue
    n = stats["material"]
    valid = [p for p in raw if isinstance(p, dict) and str(p.get("premise") or "").strip()]
    kept = [{**p, "id": f"M{n}.P{j}"} for j, p in enumerate(valid[:V3_MAX_PREMISES], 1)]
    stats["premises"] += len(kept)
    stats["premises_dropped"] += len(raw) - len(kept)
    claims.append({**bare, "premises": kept})
    premises += [
        {**p, "claim": str(claim.get("text") or ""), "claim_source": str(claim.get("source") or "")}
        for p in kept
    ]
  return {**doc, "claims": claims}, premises, stats


# --- G1 ---------------------------------------------------------------------


def g1_overall(results: Iterable[dict[str, Any]]) -> str:
  """G1's verdict over its per-deliverable results.

  `"fail"` if any deliverable failed; `"pass"` only if there was at least
  one and every one passed; otherwise `"unknown"` -- no declared deliverable
  (an unknown path) or an unsupported format is never a pass (design: от
  Codex).
  """
  statuses = [r.get("status") for r in results if isinstance(r, dict)]
  if any(s == "fail" for s in statuses):
    return "fail"
  if statuses and all(s == "pass" for s in statuses):
    return "pass"
  return "unknown"


def g1_not_worse(before: Iterable[dict[str, Any]], after: Iterable[dict[str, Any]]) -> bool:
  """G3's form condition: the correction may not break the deliverable gate.

  "G1 проходит" is read per deliverable, as "no deliverable got worse":
  one that passed G1 before the correction must still pass, and one that
  was UNKNOWN must not now fail. Comparing only the overall verdict would
  either let a correction break one file while another was already failing
  (fail -> fail), or force a rollback of every correction while some
  unrelated file stays missing or in a format G1 cannot parse.

  Args:
    before: G1's per-deliverable results before S3.
    after: G1's results for the same deliverables after S3.

  Returns:
    `True` if the correction may be kept as far as the gate is concerned.
  """
  now = {r.get("path"): r.get("status") for r in after if isinstance(r, dict)}
  for r in before:
    if not isinstance(r, dict):
      continue
    status, later = r.get("status"), now.get(r.get("path"))
    if status == "pass" and later != "pass":
      return False
    if status == "unknown" and later == "fail":
      return False
  return True


def g1_problem_text(results: Iterable[dict[str, Any]]) -> str:
  """The failing deliverables, one line each, for S1f's message."""
  return "\n".join(
      f"- {r.get('path')}: {r.get('observed') or 'failed'}"
      for r in results if isinstance(r, dict) and r.get("status") == "fail"
  )


# --- G2 / G3 -----------------------------------------------------------------


def _status(value: Any) -> str | None:
  if isinstance(value, bool):
    return "pass" if value else "fail"
  if isinstance(value, str) and value.strip().lower() in ("pass", "fail", "unknown"):
    return value.strip().lower()
  return None


def verdict_items(
    verdict: Any, acceptance: Any
) -> tuple[list[dict[str, Any]], dict[str, int]]:
  """The Verifier's items G2 will look at, with the "до 6 новых" rule applied.

  An item counts only for a requirement in the Worker's acceptance list or
  one of the first `V3_MAX_ADDED_HARD` added requirements that name a
  source; anything else is dropped (counted, never silently). Duplicate ids
  keep the first item. Each kept item gets `req` and `priority` filled from
  its requirement when the Verifier left them out. A `premise` item counts
  only for a premise id of `acceptance_premises` (design 6a.3); the harness
  sets its check type and its rank (`V3_PREMISE_PRIORITY`), not the reviewer.

  Args:
    verdict: Parsed `/tmp/v3/verdict.json`.
    acceptance: Parsed `/tmp/v3/acceptance.json` (or `None`).

  Returns:
    `(items, stats)`, `stats` = `{"added", "added_over_cap", "dropped"}`.
  """
  stats = {"added": 0, "added_over_cap": 0, "dropped": 0}
  if not isinstance(verdict, dict):
    return [], stats
  reqs: dict[str, dict[str, Any]] = {str(h["id"]).strip(): h for h in acceptance_hard(acceptance)}
  added = [
      a for a in (verdict.get("added_hard") or [])
      if isinstance(a, dict) and str(a.get("id") or "").strip() and str(a.get("source") or "").strip()
  ]
  stats["added_over_cap"] = max(0, len(added) - V3_MAX_ADDED_HARD)
  for a in added[:V3_MAX_ADDED_HARD]:
    rid = str(a["id"]).strip()
    if rid not in reqs:
      reqs[rid] = a
      stats["added"] += 1
  premises = {p["id"]: p for p in acceptance_premises(acceptance)[1]}
  items: list[dict[str, Any]] = []
  seen: set[str] = set()
  for item in verdict.get("items") or []:
    if not isinstance(item, dict):
      continue
    rid = str(item.get("id") or "").strip()
    said_premise = str(item.get("check") or "").strip().lower() == "premise"
    as_premise = rid in premises and (said_premise or rid not in reqs)
    if not rid or rid in seen or not (as_premise or (rid in reqs and not said_premise)):
      stats["dropped"] += 1
      continue
    seen.add(rid)
    if as_premise:  # design 6a.3/6a.5: the harness sets the check type and the rank
      p = premises[rid]
      items.append({**item, "id": rid, "check": "premise", "priority": V3_PREMISE_PRIORITY,
                    "req": f"{p.get('premise')} (premise of: {p.get('claim') or p.get('claim_source') or 'a material claim'})"})
      continue
    req = reqs[rid]
    priority = item.get("priority") if item.get("priority") in V3_PRIORITY else req.get("priority")
    if priority not in V3_PRIORITY:
      priority = _BASIS_PRIORITY.get(str(req.get("basis") or ""), "other")
    check = str(item.get("check") or req.get("check") or "").strip().lower()
    items.append({**item, "id": rid, "check": check, "priority": priority,
                  "req": item.get("req") or req.get("req") or ""})
  return items, stats


# A number directly followed by a short unit token ("10 m", "1,200 kN", "5%").
_UNIT_NUMBER_RE = re.compile(
    r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?([A-Za-z%°][A-Za-z°²³/]{0,5})(?![A-Za-z])"
)
_NOT_UNITS = frozenset(
    {"a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "is", "of", "on", "or", "the", "to", "was", "with"}
)
_PREMISE_WORDS = {"applies": "applies", "pass": "applies", "differs": "differs", "fail": "differs"}


def _unit_numbers(text: Any) -> dict[str, set[float]]:
  found: dict[str, set[float]] = {}
  for m in _UNIT_NUMBER_RE.finditer(str(text or "")):
    unit = m.group(2).casefold()
    if unit not in _NOT_UNITS:
      found.setdefault(unit, set()).add(float(m.group(1).replace(",", "")))
  return found


def premise_numeric_mismatch(claim_text: Any, site_text: Any, tol: float = V3_PREMISE_NUM_TOL) -> list[dict[str, Any]]:
  """Units both quotes give numbers in, where no pair agrees within `tol`.

  A signal for the log only (design 6a.4, "это сигнал, а не приговор"):
  the harness does not judge what the numbers mean, so this never changes
  an item's status.

  Returns:
    `[{"unit", "claim": [values], "site": [values]}]`, empty if none.
  """
  a, b = _unit_numbers(claim_text), _unit_numbers(site_text)
  return [
      {"unit": unit, "claim": sorted(a[unit]), "site": sorted(b[unit])}
      for unit in sorted(set(a) & set(b))
      if not any(abs(x - y) <= tol * max(abs(x), abs(y)) for x in a[unit] for y in b[unit])
  ]


def _g2_premise(item: dict[str, Any], facts: dict[str, Any], out: dict[str, Any]) -> dict[str, Any]:
  """G2 for one `premise` item (design 6a.4): independence and presence, not applicability.

  The quote from the claim's document and the quote about the actual object
  must both be found in the extracted text, in different files; a quote
  "about the object" from the claim's own document is self-confirmation.
  Only then does the reviewer's `applies` count as a pass and `differs` as
  a failure. Whether the condition really applies is the model's call; the
  code cannot prove it (a stated limitation of the design).

  `gap` marks an unknown premise that the claim's document does state but
  no other document establishes (the reviewer found none, or its only
  support is self-confirmation): `g2_premise_gaps` may show it to the
  Correction, never as a failure. A `differs` without both quotes traced
  in different files is never a gap.
  """
  given = _PREMISE_WORDS.get(str(item.get("status") or "").strip().lower(), "unknown")
  cq = item.get("quote_claim") if isinstance(item.get("quote_claim"), dict) else {}
  sq = item.get("quote_site") if isinstance(item.get("quote_site"), dict) else {}
  claim_ok, site_ok = bool(facts.get("claim_quote_found")), bool(facts.get("site_quote_found"))
  out.update(  # only traced quotes are kept, so the Correction never sees an untraced one
      reviewer_status=given, premise_status="unknown", gap=False, self_confirmed=False,
      quote_claim={"file": facts.get("claim_file"), "text": cq.get("text")} if claim_ok else None,
      quote_site={"file": facts.get("site_file"), "text": sq.get("text")} if site_ok else None,
      numeric_mismatch=premise_numeric_mismatch(cq.get("text"), sq.get("text")) if claim_ok and site_ok else [],
  )
  if isinstance(facts.get("compute"), dict):  # a numeric premise's own script: a signal too
    numeric = g2_decide({"id": item.get("id"), "check": "compute"}, facts["compute"])
    out.update(compute_status=numeric["status"], compute_reason=numeric["reason"])
  if not claim_ok:
    out["reason"] = "quote from the claim's document not found in the extracted text"
  elif given == "unknown":
    out.update(reason="the reviewer found no document about the actual object that settles it", gap=True)
  elif not str(sq.get("text") or "").strip():
    out.update(reason=f"{given} without a quote from a document about the actual object", gap=given == "applies")
  elif not site_ok:
    out["reason"] = "quote about the actual object not found in the extracted text"
  elif facts.get("site_same_file"):
    out.update(reason="self-confirmation: the quote about the actual object is from the claim's own document",
               self_confirmed=True, gap=given == "applies")
  else:
    out.update(status="pass" if given == "applies" else "fail", premise_status=given)
  return out


def g2_decide(item: dict[str, Any], facts: dict[str, Any] | None) -> dict[str, Any]:
  """G2's protected-memory rule for one reviewer item (design section 2).

  The reviewer's own words never decide a failure. A `compute` item counts
  only by its harness re-run: a crash, a timeout or no JSON line is
  unknown, and so is any input value the harness could not find by search
  in the extracted text or the deliverables (or no inputs at all). A
  `cite` item needs both quotes found in their files; a `present` failure
  needs the source quote found and every term it says is missing really
  absent from the deliverables and the final message. A `premise` item is
  decided by `_g2_premise` (design 6a.4). Anything else is unknown, and
  unknown is never a failure.

  Args:
    item: One entry from `verdict_items`.
    facts: The container helper's facts for that id (`v3_tools.cmd_verify`).

  Returns:
    `{"id", "check", "priority", "req", "finding", "status", "reason", ...}`
    with `status` in pass/fail/unknown.
  """
  facts = facts if isinstance(facts, dict) else {}
  check = str(item.get("check") or "").lower()
  out: dict[str, Any] = {
      "id": item.get("id"), "check": check, "priority": item.get("priority", "other"),
      "req": item.get("req", ""), "finding": item.get("finding", ""),
      "status": "unknown", "reason": "",
  }
  if check == "compute":
    result = facts.get("result")
    if not facts.get("ran"):
      out["reason"] = f"check did not run ({facts.get('error') or 'no script'})"
      return out
    if facts.get("timed_out") or not isinstance(result, dict):
      out["reason"] = f"check crashed or printed no result (exit {facts.get('exit')})"
      return out
    status = _status(result.get("status"))
    if status is None:
      status = _status(result.get("pass"))
    out.update(observed=result.get("observed"), expected=result.get("expected"),
               inputs=facts.get("inputs") or [])
    if status not in ("pass", "fail"):
      out["reason"] = "the re-run reported unknown"
      return out
    inputs = facts.get("inputs") or []
    if not inputs:
      out["reason"] = "the check names no inputs; nothing to trace"
      return out
    missing = [str(i.get("name") or i.get("value")) for i in inputs if not i.get("traced")]
    if missing:
      out["reason"] = "input not found in extracted text or deliverables: " + ", ".join(missing[:3])
      return out
    out["status"] = status
    return out
  if check in ("cite", "present"):
    status = _status(item.get("status"))
    out.update(deliverable_quote=item.get("deliverable_quote"), source_quote=item.get("source_quote"),
               absent_terms=item.get("absent_terms"))
    if status not in ("pass", "fail"):
      out["reason"] = "the reviewer reported unknown"
      return out
    dq, sq = bool(facts.get("deliverable_quote_found")), bool(facts.get("source_quote_found"))
    if check == "cite" or status == "pass":
      need = [("deliverable quote", dq)] + ([("source quote", sq)] if check == "cite" else [])
      lacking = [name for name, ok in need if not ok]
      if lacking:
        out["reason"] = " and ".join(lacking) + " not found in the files"
        return out
    else:  # a `present` failure: evidence of absence
      terms = facts.get("absent_terms") or []
      if not sq:
        out["reason"] = "source quote not found in the files"
        return out
      if not terms:
        out["reason"] = "no missing terms named; absence not shown"
        return out
      found = [str(t.get("term")) for t in terms if t.get("found")]
      if found:
        out["reason"] = "said to be missing but found: " + ", ".join(found[:3])
        return out
    out["status"] = status
    return out
  if check == "premise":
    return _g2_premise(item, facts, out)
  out["reason"] = f"unknown check type {check!r}"
  return out


def g2_select(decided: list[dict[str, Any]], max_n: int = V3_MAX_TRACED_FAILS) -> list[dict[str, Any]]:
  """The traced failures S3 gets: task, then safety, then code, then the rest; at most `max_n`.

  A premise failure ranks with safety whatever priority label it carries
  (design 6a.5); ties keep the reviewer's order.
  """
  fails = [(i, d) for i, d in enumerate(decided) if d.get("status") == "fail"]
  rank = {p: n for n, p in enumerate(V3_PRIORITY)}

  def key(pair: tuple[int, dict[str, Any]]) -> tuple[int, int]:
    d = pair[1]
    priority = V3_PREMISE_PRIORITY if d.get("check") == "premise" else d.get("priority")
    return rank.get(priority, len(V3_PRIORITY)), pair[0]

  fails.sort(key=key)
  return [d for _, d in fails[:max_n]]


def g2_premise_gaps(decided: Iterable[dict[str, Any]], max_n: int = V3_MAX_TRACED_FAILS) -> list[dict[str, Any]]:
  """Unknown premises the Correction may name as not established (design 6a.5).

  Only items `_g2_premise` marked as a gap: the claim's own document states
  the premise and no other document establishes it. They ride along with a
  correction that proven failures already started -- S3 runs "только при
  доказанном отказе" -- and take only the slots the failures left
  (`max_n`), so the Correction never holds more than `V3_MAX_TRACED_FAILS`.
  """
  if max_n <= 0:
    return []
  return [d for d in decided if d.get("check") == "premise" and d.get("status") == "unknown" and d.get("gap")][:max_n]


def g2_premise_log(decided: Iterable[dict[str, Any]]) -> str:
  """One log line on the premise items, or "" when there are none.

  Ids, counts and the numeric mismatch signal (unit and values only, never
  quote text); the signal is reported next to the reviewer's word, since
  it does not decide anything (design 6a.4).
  """
  ps = [d for d in decided if d.get("check") == "premise"]
  if not ps:
    return ""
  n = g2_counts(ps)
  line = (
      f"{len(ps)} premise item(s): {n['pass']} applies, {n['fail']} differs with evidence, {n['unknown']} unknown"
      f" ({sum(1 for d in ps if d.get('self_confirmed'))} self-confirmed,"
      f" {sum(1 for d in ps if d.get('gap'))} not established)"
  )

  def nums(values: Iterable[float]) -> str:
    return "/".join(f"{v:g}" for v in values)

  signals = [
      f"{d.get('id')} ({m['unit']}: {nums(m['claim'])} vs {nums(m['site'])}; reviewer: {d.get('reviewer_status')})"
      for d in ps for m in (d.get("numeric_mismatch") or [])
  ]
  if signals:
    line += "; numeric mismatch signal (not a verdict): " + ", ".join(signals[:8])
  computed = [f"{d.get('id')} {d.get('compute_status')}" for d in ps if d.get("compute_status")]
  if computed:
    line += "; premise compute checks: " + ", ".join(computed[:8])
  return line


def g2_counts(decided: Iterable[dict[str, Any]]) -> dict[str, int]:
  """`{"pass", "fail", "unknown"}` counts, for the log (ids only, no content)."""
  counts = {"pass": 0, "fail": 0, "unknown": 0}
  for d in decided:
    counts[d.get("status") if d.get("status") in counts else "unknown"] += 1
  return counts


def g3_regressions(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[str]:
  """Ids whose PROVEN check went from pass to fail across the correction.

  Both sides are `g2_decide` outcomes, so an untraced or crashed check is
  unknown on its side and can never count as a regression either.
  """
  was = {str(d.get("id")): d.get("status") for d in before}
  return [
      str(d.get("id")) for d in after
      if d.get("status") == "fail" and was.get(str(d.get("id"))) == "pass"
  ]


def _brief(value: Any, limit: int = 300) -> str:
  text = value if isinstance(value, str) else json.dumps(value, default=str)
  return text if len(text) <= limit else text[:limit] + "..."


def _premise_quote_lines(d: dict[str, Any]) -> list[str]:
  lines = []
  for key, label in (("quote_claim", "the claim's document says"), ("quote_site", "a document about the actual object says")):
    q = d.get(key)
    if isinstance(q, dict) and q.get("text"):
      lines.append(f"   {label} ({q.get('file') or '?'}): \"{_brief(q.get('text'), 400)}\"")
  return lines


def v3_fail_text(selected: list[dict[str, Any]], gaps: Iterable[dict[str, Any]] = ()) -> str:
  """Renders G2's traced failures for the Correction turn, evidence included.

  `gaps` (`g2_premise_gaps`) follow under their own heading, as premises not
  established -- never as failures.
  """
  lines = []
  for n, d in enumerate(selected, 1):
    head = f"{n}. [{d.get('id')}] ({d.get('priority')}, {d.get('check')})"
    if d.get("req"):
      head += f" {'premise' if d.get('check') == 'premise' else 'requirement'}: {_brief(d['req'], 400)}"
    lines.append(head)
    if d.get("finding"):
      lines.append(f"   finding: {_brief(d['finding'], 400)}")
    if d.get("check") == "compute":
      lines.append(f"   re-run by the harness: observed {_brief(d.get('observed'))}, expected {_brief(d.get('expected'))}")
      for i in (d.get("inputs") or [])[:8]:
        lines.append(f"   input {_brief(i.get('name'), 80)} = {_brief(i.get('value'), 120)} (found in {i.get('where')})")
    for key, label in (("deliverable_quote", "deliverable says"), ("source_quote", "source says")):
      q = d.get(key)
      if isinstance(q, dict) and q.get("text"):
        lines.append(f"   {label} ({q.get('file') or '?'}): \"{_brief(q.get('text'), 400)}\"")
    if d.get("check") == "present" and d.get("absent_terms"):
      lines.append("   not found in the deliverables or the summary: " + ", ".join(_brief(t, 60) for t in d["absent_terms"][:6]))
    if d.get("check") == "premise":
      lines += _premise_quote_lines(d)
  gaps = list(gaps)
  if gaps:
    lines += ["", "Not failures -- premises of material claims that no other document about the actual object"
              " establishes (each was found in its claim's own document):"]
    for n, d in enumerate(gaps, len(selected) + 1):
      lines.append(f"{n}. [{d.get('id')}] (premise, not established) {_brief(d.get('req') or '', 400)}")
      lines.append(f"   why: {d.get('reason')}")
      if d.get("finding"):
        lines.append(f"   finding: {_brief(d['finding'], 400)}")
      lines += _premise_quote_lines(d)
  return "\n".join(lines)
