# cc-opus-v2: Claude Code CLI, with PFU enforced by harness code

Wraps the [Claude Code CLI](https://github.com/anthropics/claude-code)
(`@anthropic-ai/claude-code`, pinned exact npm version, linux-x64) headless
as a PLE harness, on the Google-sponsored `google-cloud/claude-opus-5-5`
model -- same shape as this project's own draft1 entry (`../cc-opus/`, not
modified in place) and, through it, the kit's `agy-gemini` sample. What is
new here: the task's eventual answer is still produced by `claude -p`
sessions, but *which stage runs next, what format its artifact must have,
and whether it is good enough to hand to the next stage* is decided by
Python code in this repository (`pfu.py`, `serve.py`), not by asking the
model to follow a procedure written into its own prompt.

The reasoning for building it this way is `../DOTU_STRUCTURAL_HARNESS.md`
(ДОТУ's "структурный способ управления" vs. "бесструктурный"): on this
project's own prior branch, a PFU procedure given only as prompt text was
followed in 2 of 6 episodes. A procedure a harness enforces by refusing to
advance without a valid artifact cannot be skipped that way.

## Architecture: PFU stage -> component

| PFU stage | Component | What the model does | What harness code enforces |
|---|---|---|---|
| 1-2. Intake | one short `claude -p` call, `prompts/intake.md` | Reads the task's documents through the bridge; writes `/tmp/pfu/register.json` (id, source, statement, value/units, hard/soft, check_method) *in the task container* | `serve.py:run_stage` reads the file directly (`session.read_file`, bypassing the model); `pfu.validate_register` enforces the schema and the "at least one hard requirement, or say so explicitly" gate; one retry with the exact errors, then a safe fallback (`serve.py:fallback_register`) -- never blocks the task |
| 3. Goals (ВЦ) | one short call, `prompts/goals.md` | Deliverables + paths, which requirements gate acceptance, the objective, a priority order for forced sacrifice | `pfu.validate_goals` (schema) + `pfu.goals_defects` (duplicates, a deliverable without a path, a hard constraint without a check method, an unknown id, a hard constraint missing from the priority order); same retry-then-fallback |
| 4. Plan (predictor) | one short call, `prompts/plan.md`; skippable | Per-deliverable/decision predictions with a falsification check; 2-3 costed options for key choices | `pfu.validate_plan`; skipped under `PFU_DISABLE_PLAN` or `pfu.emergency_mode` (too little time left to be worth it) |
| Router (Type-3 memory) | `pfu.match_lessons` | -- (code only) | Matches `lessons.json` (ships `[]`) against features of the *current task's own register* (`pfu.extract_features`); only matched lessons reach Plan, as data |
| 5. Structures (Worker) | the main, long `claude -p` session, `prompts/worker.md` | Does the actual work | Register/Goals/Plan reach it as a rendered DATA block in the first user turn (`pfu.render_stage_data`), not as rules text; tool access is still `--tools "" --allowedTools mcp__bridge*` |
| 6. Control (Checker) | one short call per round, `prompts/checker.md` | Writes `/tmp/pfu/checks/*.py`, one per hard constraint and deliverable, each printing `{id, pass, observed, expected}` | `serve.py:exec_checks` *runs* every script itself (`session.exec`, a harness-written runner, `serve.py:RUN_CHECKS_PY`), plus its own generic deliverable checks (exists/non-empty/parses), compares Plan's predictions against what was observed (`pfu.compare_prediction`), and orders every failure into an error vector, hard first (`pfu.build_error_vector`) |
| 7. Correction (Repair) | resumes the Worker's own `claude` session, `prompts/repair.md` | Fixes the named failures, in the given order | Loops with Checker up to `PFU_MAX_REPAIR` rounds (default 3) or until the vector is empty or time runs out |
| 8. Finalize | a harness timer | -- | `pfu.final_window_sec` (10% of the task's time limit, floor 300 s, or `PFU_FINAL_SEC`); the Checker/Repair loop stops once `session.time_left()` drops to that window; nothing new starts inside it. Unconditionally (regardless of why the loop stopped), `run_worker_with_repair` then re-execs the check scripts and generic deliverable checks one last time (no new model call) and folds any still-failing count into the log and `final_message`, so Finalize always does the "check deliverables exist and parse" step its own docstring promises, even if the loop broke before `exec_checks` ever ran |

## Modes (`PFU_MODE`, for controlled experiments)

| Value | Arm | Behaviour |
|---|---|---|
| `struct` (default) | **S** | Every stage above, enforced by code |
| `text` | **T** | No stages: one resumable session, `prompts/text_mode.md` (the full PFU procedure spelled out as prompt text, nothing harness-enforced) |
| `off` | **N** | One resumable session, `prompts/off_mode.md` (draft1's own generic-discipline prompt, no PFU mention at all) |

Ablations (only meaningful under `struct`): `PFU_DISABLE_PLAN=1` skips stage
4 unconditionally; `PFU_DISABLE_CHECKER=1` skips stages 6-7 (the Worker's
own single pass is the whole answer). `PFU_MAX_REPAIR` (default `3`) caps
Repair rounds. `PFU_FINAL_SEC`, if set, overrides the computed Finalize
window.

## How it works, mechanically

Same bridge mechanism as draft1: `serve.py` writes one `--mcp-config`
registering a single stdio MCP server, `bridge` (`task_mcp.py`), per task
(shared across every stage's own separate `claude` process); Claude Code's
built-in tools are off (`--tools ""`), only `mcp__bridge*` is allowed.
`task_mcp.py` reaches the task container through `shell`, `read_file`,
`write_file`, `edit_file` (via `taskbridge.Relay`), and the task's own app
MCP servers through `list_app_tools`/`describe_app_tool`/`call_app_tool`
(proxied the same way, since `taskbridge.Relay`'s `/mcp/<name>/` refuses
`GET`, and this sidesteps the open question of whether Claude Code's native
Streamable-HTTP MCP client would cope with that).

Each PFU stage is its own, separate `claude` session (own `--session-id`),
except Repair, which `--resume`s the Worker's session so it keeps the whole
conversation's context. Every stage shares one scratch `HOME`/
`CLAUDE_CONFIG_DIR` for the task (so a later `--resume` can find an earlier
session file) and one `--mcp-config`.

## Files

| File | Purpose |
|---|---|
| `submission.yaml` | Model declaration, build script, server startup command, `PFU_MODE` default |
| `install.sh` | Pinned `@anthropic-ai/claude-code` from npm, a build-time check that `claude --help` still shows every flag this harness relies on, a Python venv |
| `serve.py` | Orchestration: MCP config, the `claude` argv/env, the stream-json parser, the resume-on-failure loop, and the PFU stage wiring |
| `pfu.py` | Everything DOTU_STRUCTURAL_HARNESS.md says must be *code*, not prompt text: the stage schemas, the Goals defect checker, the error-vector builder and ordering, the lesson router, and the stage/Finalize time-budget math. Zero dependency on `taskbridge`/`claude`/Docker/network -- every function is a pure transform, which is what `tests/test_pfu.py` exercises directly |
| `task_mcp.py` | Stdio MCP server exposing the task container (and its own MCP servers) to Claude Code |
| `taskbridge.py` | Serve protocol and local HTTP relay (modified from the kit's own copy -- secret redaction; see NOTICE) |
| `v3_tools.py` | v3 only: stdlib helper run inside the task container (S0 extraction, G1 gate, G2/G3 evidence facts, snapshot hashes); see "v3" below |
| `prompts/*.md` | Generic, task-agnostic prompt text per stage (English): `intake.md`, `goals.md`, `plan.md`, `worker.md`, `checker.md`, `repair.md`, plus `text_mode.md`/`off_mode.md` for the T/N arms |
| `lessons.json` | Static Type-3-memory lessons for the Router; ships `[]` on purpose (plain JSON, so no comment lives in the file itself): any lesson added later must be a general, task-agnostic rule with recorded provenance that is *not* derived from a dev-set grader (`docs/rules.md`'s fair-play rule), with its applicability conditions in `pfu.lesson_applies`'s documented shape -- see `pfu.match_lessons`'s own docstring and `tests/test_pfu.py`'s `test_shipped_lessons_json_is_an_empty_list`, which fails the suite if this ever silently stops being `[]` |
| `requirements.txt` | `websockets==15.0.1`, the only third-party dependency (for `taskbridge.py`) |
| `tests/test_pfu.py` | Stdlib `unittest` for every pure function in `pfu.py`: the mini JSON-schema checker, the register/goals/plan validators, the Goals defect checker, the error-vector ordering, `compare_prediction`, the lesson router, the time-budget math, and the mode switch. No network, no Docker, no `claude`. Run: `python3 -I tests/test_pfu.py -v` |
| `LICENSE` | Apache-2.0 |
| `NOTICE` | Attribution for code reused from the kit's sample submissions and from this entry's own draft1 |

## Fixes from draft1's review (`../from-imac/REVIEW_CC_OPUS_DRAFT1.md`)

The blocker and all 7 majors; cheap minors where noted.

| Review item | What changed here |
|---|---|
| **B1** (`--system-prompt-snapshot off` unverified) | Confirmed present with exactly that value, via `claude --help`, on a locally installed Claude Code **2.1.325** (the closest version available to check against; this entry pins **2.1.323**, the stand's version -- see "Open risks" below for the residual gap). `install.sh` now also greps `claude --help` on the *actually pinned* binary at build time for this and every other flag `run_argv`/`claude_env` rely on, and fails the build (not a task) if one goes missing. Also switched `--append-system-prompt-file` (never confirmed to exist as its own flag; see "Open risks") to `--append-system-prompt <text>` (inline), which **is** its own fully-documented flag in `claude --help`, removing that half of the uncertainty entirely. |
| **M1** (effort: "no flag -> gateway gives max" unverified, and risky) | Kept draft1's decision (never pass `--effort`, never set an effort-level env var), but on stronger grounds now: `docs/models.md` ("Tips for calling models") states directly, not just as this harness's inference, that the gateway already defaults Claude to `max` with *no* reasoning parameter sent at all, and that Opus 5.5 returns `400` for an *explicit* thinking budget. For `EFFORT=max` the textbook-correct action per that doc is to send nothing; sending something explicit is the riskier choice, not the safer one. See "Effort" below. |
| **M2** (usage lost on cancel/deadline) | `Events` (`serve.py`) now reads `usage` off *every* `assistant` message and flushes it via `session.usage` as that message arrives, deduplicated by `message.id` -- not accumulated and reported only from the final `result` event, which is absent exactly when a run is stopped by the deadline or cancelled. |
| **M3** (synthetic "API Error" messages counted as model turns) | A message whose `model` is the literal `"<synthetic>"` is logged, never counted as a turn, never used as `final_message`, and excluded from usage. |
| **M4** (`list_app_tools` dumps the whole catalog, uncapped) | `list_app_tools(server)` is now compact by default (name + first description line), takes `query`/`offset`/`limit`, and is clipped. `describe_app_tool(server, tool)` is new, for one tool's full schema. |
| **M5** (dev-by-subscription path promised more than the kit supports) | README no longer describes a `--env-file CLAUDE_CODE_OAUTH_TOKEN` path through `eval/run.py <entry>`/`kit check` (the kit does not pass arbitrary env-file variables into the serve container -- `kit/README.md`). See "Running locally" below for what this entry actually supports: `eval/run.py --url` on the host, with `CLAUDE_BIN` and `CLAUDE_CODE_OAUTH_TOKEN` in the *host* environment that starts `serve.py` (a host `CLAUDE_CONFIG_DIR` is overridden per task and therefore not used), never read or logged by this code. |
| **M6** (nonessential traffic / experimental betas not disabled) | `claude_env` now also sets `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` and `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1` (both confirmed present by `strings` on the installed binary; see the table below). |
| **M7** (`--permission-prompts none` unverified, called a needless risk) | Flag removed after the iMac host-path review (the stand runs without it). Earlier note: `"none"` is a documented choice (fails *closed*: anything that would prompt is denied). Kept, now on firmer ground than draft1 had it, rather than removed -- `--allowedTools`/`--disallowedTools`/`--tools ""` already deny everything not explicitly listed in `-p` mode, so this is defense-in-depth, not the only thing standing between the model and an unapproved action. |
| m1/m2 (taskbridge.py secret redaction) | `_SECRET_ENV_VARS` extended with `MODEL_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `MODEL_PROXY_KEY`; NOTICE/README now say the file is modified, not a verbatim copy. |
| m3 (`call_app_tool` always reported `isError: False`) | Now returns `(content, is_error)`; the dispatcher (`task_mcp.py:call`) threads it through to this server's own `tools/call` response. |
| m4 (no re-handshake on an expired app session id) | A `404` on a set `Mcp-Session-Id` clears that app's state and retries the handshake once (`task_mcp.py:_AppSessionExpired`). |
| m5 (rate-limit/transport patterns matched only against stderr) | `serve.py:_error_text` also matches synthetic-message text and the `result` event's own text (`stream-json` puts an API error there more often than in stderr). |
| m6 (resume used the original session id, not the observed one) | `run_turn` now updates its own `claude_session_id` from `events.session_id` as soon as one is observed. |
| m7 (no stall watchdog) | `run_with_stall_watch` (cheap version): every stdout line resets a timestamp; a 40-minute silence cancels the attempt. `API_FORCE_IDLE_TIMEOUT=0` still means Claude Code itself never self-aborts a silent model call, so this is the one thing that would otherwise catch a true hang. |
| m8 (turn count inflated; final message could be a mid-task aside) | Turns are deduplicated by `message.id`. |
| m9 (no lockfile) | `install.sh` uses `npm ci` if `package.json`+`package-lock.json` are present next to it; **none ship with this entry yet** (no network access while writing it) -- see "Open risks". |
| m10 (`API_TIMEOUT_MS` not set) | Set to `1800000` (30 min, matching the egress proxy's own idle-connection ceiling). |
| m11 (weak evidence that `--tools ""` spares MCP tools) | Unchanged reasoning from draft1 (cites the physical stand's own `--tools "" --allowedTools mcp__ple__...`), now additionally backed by this harness's own local `claude --help`: `--tools` is described as scoped to "the built-in set" specifically. |
| m12 (hardcoded venv python path) | `CLAUDE_PYTHON` defaults to `sys.executable`. |

## Effort

`submission.yaml` sets `EFFORT: "max"`. `serve.py` never passes `--effort`
(a confirmed real flag: `--help`, `"Effort level for the current session
(low, medium, high, xhigh, max)"`) and never sets an effort-related env var,
even though `CLAUDE_CODE_EFFORT_LEVEL` is a real name too (confirmed by
`strings` on the installed binary, 18 occurrences). `docs/models.md`:

> When you call a Google-sponsored model without specifying a reasoning
> level, the model gateway and `kit/model_proxy` default to the model's
> highest setting: `max` for Claude... Pass `reasoning_effort` (or
> `thinking`) explicitly to use a **lower** level.
>
> Claude Opus 5.5 returns `400` if you set... a thinking budget
> (`budget_tokens`)...

Since `max` is already the no-argument default, and an explicit reasoning
level very plausibly has to carry a `thinking.budget_tokens` value to reach
the Anthropic Messages API at all (there is no separate qualitative "give me
your best effort" field on that API), asking for `max` by name is the
*riskier* way to get `max`, not a more explicit or more correct one.
Sending nothing is both the documented default and the only verified-safe
choice available without a real gateway to test `--effort max` against.

## No calls to other models / no web tools / no telemetry

Unchanged from draft1: `--fallback-model` is never passed;
`ANTHROPIC_SMALL_FAST_MODEL`/`ANTHROPIC_DEFAULT_HAIKU_MODEL` are pinned to
`$MODEL_NAME`; `--tools ""` plus the `--disallowedTools` list removes
`WebFetch`/`WebSearch`, and the gateway rejects provider-hosted web tools
with `400` regardless; the `DISABLE_*` env vars (now including
`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`) plus the egress proxy's own
model-only allowlist are the backstop if one of those names turns out not
to do everything its name implies.

## Flags and environment variables

Checked against a locally installed **Claude Code 2.1.325** (`claude
--version`), the closest available install to this entry's pinned
**2.1.323** -- not against the actual Stage 2 gateway or `kit/model_proxy`,
which this sandbox cannot reach, and not literally 2.1.323 itself (no
network access to install that exact build here either). `install.sh`'s
build-time flag-presence check is what actually re-verifies the full list
against the real pinned binary, every build. "Confirmed" below means
`claude --help` showed the name and, where relevant, the exact value
choices; "confirmed (strings)" means the installed binary's compiled JS
contains the literal name (a much weaker signal: it says the string exists
somewhere, not that passing it does what its name implies) via `strings -a`
on `bin/claude.exe`; "assumption" means neither.

### CLI flags (`serve.py:run_argv`)

| Flag | Status |
|---|---|
| `-p`, `--output-format stream-json`, `--verbose` | Confirmed (`--help`; draft1 also reproduced the "`--output-format=stream-json` requires `--verbose`" error directly) |
| `--model <name>` | Confirmed flag exists; whether 2.1.323 recognizes `claude-opus-5-5` by that exact id is unchecked (no gateway access) |
| `--mcp-config <file>` | Confirmed; draft1 also confirmed the JSON schema via `claude mcp add-json` and a live run |
| `--strict-mcp-config`, `--setting-sources ""`, `--disable-slash-commands` | Confirmed |
| `--tools ""` | Confirmed; `--help` describes it as scoped to "the built-in set", and draft1's own live test (an MCP server still registered with `--tools ""` set) backs that it does not touch MCP tools |
| `--allowedTools "mcp__bridge,mcp__bridge__*"`, `--disallowedTools <BUILTIN_TOOLS>` | Confirmed flags; draft1's own live, isolated run is still the only end-to-end check of which built-in tool names actually exist in a given build (harmless either way: an unmatched `--disallowedTools` entry is a no-op, not an error) |
| `--system-prompt-snapshot off` | Confirmed, including the exact choice value and full behavioural description (`--help`) -- fixes B1 |
| `--append-system-prompt <text>` | Confirmed, its own documented flag (switched from the never-directly-confirmed `--append-system-prompt-file`; see "Open risks") |
| `--session-id <uuid>` / `--resume <uuid>` | Confirmed flags exist; a resumed run actually continuing the same conversation (vs. starting fresh) is still not independently verified end-to-end in this sandbox -- verify on the stand with a deliberately killed run, as draft1 already flagged |
| `--effort` | Confirmed to exist; deliberately never passed -- see "Effort" |

Deliberately **not** used, for the same reason draft1 gave (an unrecognized
or misused flag aborts `claude` immediately, every task, not just this
one): `--restricted`, `--no-session-persistence`, `--dangerously-skip-permissions`,
`--fallback-model`, `--permission-mode` (the stand does not pass it either).

### Environment variables (`serve.py:claude_env`)

| Variable | Status |
|---|---|
| `ANTHROPIC_BASE_URL`, `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, the proxy variables | Set by the evaluator or a local `--env-file`/host env; `serve.py` never reads, logs, or touches these -- see "Auth notes" |
| `HOME`, `CLAUDE_CONFIG_DIR` | Set by `serve.py` to one fresh per-task scratch directory, shared by every stage so a later `--resume` finds an earlier stage's session file |
| `ANTHROPIC_SMALL_FAST_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL` | Confirmed real names (`strings`) |
| `API_FORCE_IDLE_TIMEOUT=0` | Required by `docs/models.md` itself for any Claude Code wrapper |
| `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` | Confirmed real name (`strings`) |
| `DISABLE_AUTOUPDATER=1`, `DISABLE_TELEMETRY=1`, `DISABLE_ERROR_REPORTING=1`, `DISABLE_BUG_COMMAND=1` | Confirmed real names (`strings`) |
| `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1` | **New** (review M6). Confirmed real names (`strings`: 38 and 22 occurrences respectively); `DISABLE_NON_ESSENTIAL_MODEL_CALLS`, which an earlier pass over the review considered, does **not** appear in the binary at all (0 occurrences) and is not used |
| `MCP_TIMEOUT=60000`, `MCP_TOOL_TIMEOUT=660000`, `MAX_MCP_OUTPUT_TOKENS=50000` | Confirmed real names (`strings`); values unchanged from draft1 |
| `API_TIMEOUT_MS=1800000` | **New** (review m10). Confirmed real name (`strings`) |

Not independently verified beyond `strings` turning up the name (running
the binary with these set needs a real task container and model endpoint
this sandbox does not have): every variable above except
`API_FORCE_IDLE_TIMEOUT` (required verbatim by `docs/models.md`). Verify
their effect with `kit check` on the stand, same as draft1's own README
already said.

## Running locally

```bash
# from the PLE kit's root -- validate only, no Docker, no model calls
uv run python -m kit validate ../cc-opus-v2

# with a real proxy/key (kit/model_proxy, or your own Anthropic key via
# model_api: anthropic/claude-opus-5-5 for a dev-only run)
uv run python -m kit check ../cc-opus-v2 --env-file ../cc-opus-v2.env.local
uv run python -m kit artifacts ../cc-opus-v2
```

**By subscription, for dev (M5's fix):** the kit does not pass a
subscription token through `eval/run.py <entry>`/`kit check` into the serve
container at all (`kit/README.md`, `kit/check.py`: "no other variable of
`values` reaches the serve container"). What this entry *does* support is
running `serve.py` directly on a host that already has Claude Code signed
in, with `eval/run.py --url`:

`serve.py` always gives the CLI a fresh per-task `HOME`/`CLAUDE_CONFIG_DIR`
(isolation and `--resume`), so a host's signed-in config directory or keychain
login is **not** inherited. The only working dev credential on this path is a
long-lived subscription token (`claude setup-token`) in the serve process's
environment. Keep it in a mode-0600 file outside the repository; the operator
exports it without printing it:

```bash
export CLAUDE_BIN=/path/to/claude                 # pinned 2.1.323 build, not a binary another runner is using
set -a; . /path/outside/repo/cc-token.env; set +a # CLAUDE_CODE_OAUTH_TOKEN=..., never echoed
export MODEL_NAME=claude-opus-5-5                 # serve.py reads this directly
export PORT=8765
python3 serve.py &
uv run python -m eval.run --url ws://127.0.0.1:8765 --tasks <task>
```

`serve.py` never reads, prints, or copies `CLAUDE_CODE_OAUTH_TOKEN`,
`ANTHROPIC_API_KEY`, or any other credential -- it only lets whatever is
already in `os.environ` reach the `claude` subprocess unchanged
(`relay.env()`'s own copy). This path is **not** what produces the
committed `artifacts/`: `docs/rules.md` requires those to come from
`eval/run.py <entry>` on the declared `model_api`
(`google-cloud/claude-opus-5-5`), which needs the real gateway or
`kit/model_proxy`, not a subscription.

Nothing in this entry was run from the sandbox that wrote it: no Docker, no
network calls beyond `claude --help`/`claude auth`-style local checks and
`strings` on an already-installed binary (both explicitly allowed by this
task's own rules: "you may run `claude --help` ... NEVER run claude in a
way that contacts any server"), and neither `eval/run.py` nor `kit check`
were invoked. `tests/test_pfu.py` *was* run (`python3 -I tests/test_pfu.py
-v`, 79 tests, all passing) and every `.py` file here passes `python3 -I -m
py_compile`; the end-to-end data flow (the Checker runner's own output ->
`checks_with_predictions` -> `build_error_vector` -> `error_vector_text`)
was also exercised directly against a hand-built `/tmp/pfu` fixture, outside
this repository, as part of writing it. None of that reaches the Stage 2
gateway, `kit/model_proxy`, or a real task container, so `kit check`
(ideally with `--cancel-test`) is the next step before trusting this
against the real evaluator.

## Open risks (verify on the stand before relying on them)

1. **Version gap**: every `claude --help`/`strings` check above ran against
   a locally installed **2.1.325**; this entry pins **2.1.323** (matching
   `../from-imac/HARNESS_CC_DESIGN.md`'s stand). `install.sh`'s build-time
   flag check closes most of this gap (it runs against the actual pinned
   binary, every build, and fails loudly on a missing flag) but cannot
   catch a flag whose *behavior* changed without its name or `--help`
   wording changing.
2. **No lockfile yet** (m9): `install.sh` supports `npm ci` if
   `package.json`+`package-lock.json` are added next to it, but none ship
   with this entry (no network access while writing it). Generate one on
   the stand (see the comment in `install.sh`) before the real submission
   build, and verify the `npm ci` code path's bin-path normalization
   (marked unverified in `install.sh` itself) actually resolves.
3. **`--model claude-opus-5-5` against the real gateway**: unchanged from
   draft1 -- never checked against `ANTHROPIC_BASE_URL` pointed at the real
   model, only that the flag itself is recognized.
4. **`--effort`/thinking parameters against the real gateway**: the
   "Effort" section's reasoning is textbook-correct per `docs/models.md`,
   but was not checked against an actual request/response with
   `kit/model_proxy` in front of it (no proxy, no key, no network here).
5. **Resume continuity**: whether `--resume` truly continues the same
   conversation (register/goals/plan context included) across a crash mid-
   stage, and across a Repair round, is believed correct from `--help`'s
   own description but not watched end-to-end.
6. **The Checker stage's own check scripts**: `serve.py:RUN_CHECKS_PY` (the
   harness-side runner) was tested standalone against a hand-built
   `/tmp/pfu` fixture (see "Running locally"); whether the *model* reliably
   writes scripts in the expected one-JSON-line-to-stdout shape is
   unverified without a live `claude` call.
7. **Resource/time**: per-stage time caps (`pfu.time_shares`) are new in
   this entry and have never run against a real multi-hour task; watch the
   stage log lines (`pfu: <Stage> starting (cap=...)`) on the first live
   runs to see whether the default fractions (Intake 10%, Goals 5%, Plan
   10%, Finalize 10%/300 s floor) actually fit this project's dev tasks'
   real shape (per `../DOTU_STRUCTURAL_HARNESS.md` section 2, dev tasks
   often finish in 15-30 minutes of a 6-hour limit).

## Changes in v2-5 and v2-6

- **v2-5:** `run_turn` awaited the cancelled stall watcher under
  `suppress(Exception)`; the `CancelledError` escaped and silently ended the
  whole task right after Intake. Fixed (`asyncio.wait`); a stall now retries one
  attempt. Tests: `tests/test_run_turn.py`.
- **v2-6:**
  - Repair is bounded by the Finalize window and by stagnation
    (`PFU_MAX_STALLED`, default 3 rounds with an unchanged failing set), with a
    sanity cap `PFU_MAX_REPAIR` (default 10); a stalled round gets a
    "do not repeat the same fix" note.
  - An `IntakeReview` pass (`prompts/intake_review.md`) re-reads the sources
    and may only extend the register (no dropped id, no hard to soft);
    disable with `PFU_DISABLE_INTAKE_REVIEW=1` for ablations.
  - Reported usage tops up each run to the result event's totals (per-message
    `output_tokens` in the stream are placeholders).
  Tests: `tests/test_v26.py`.

- **v2-7:** trial3's six "failing" checks were prediction comparisons, not
  failures (a text prediction compared with a structured observation by `==`;
  duplicate ids resolved to the last value). Now: only numbers (range or 1%
  tolerance), booleans and short categorical strings can fail a prediction;
  anything else is UNKNOWN (`comparable: false`, not a failure); checks that
  share an id with different results are not compared; prediction mismatches
  never keep Repair alive or count for stagnation, and are worded as the
  plan's error signal; the Checker prompt asks for scalar `observed` with
  structure in `detail`. Tests: `tests/test_v26.py`.

- **v2-8:** accounting only, no change to what Repair does. A prediction with
  nothing observed or not comparable is UNKNOWN everywhere: the check log reads
  `N total, P passed, F failed, U unknown (not confirmed)` and "no check failed
  (U unknown)" instead of "all checks passed". A real (comparable) prediction
  mismatch is kept as the plan-correction signal even when all other checks
  pass: logged (ids only) as `pfu: plan signal: ...` and written to
  `/tmp/pfu/prediction_errors.json` in the task container. It never gates the
  run or consumes Repair rounds.

- **v2-9:** a Plan prediction with no matching check, or with checks sharing
  its id with different results, is now an explicit UNKNOWN entry
  (`comparable: false`, with a `reason`) instead of being skipped, so it is
  counted as unknown and never as a confirmed pass. `prediction_errors.json`
  always reflects the current round (an empty list once a mismatch is
  resolved, with a "plan signal cleared" log line); a failed write is logged
  (`plan signal file NOT written`, error type only) instead of swallowed.

- **v2-10:** deadline mode. The Worker had no cap but the session deadline
  and `shares["worker"]` was never used, so a long Worker could consume the
  Checker/Repair time and the Finalize window. Now the Worker is capped at
  `time_left - final window - reserve` (reserve = 20% of the budget, at least
  600 s; `pfu.worker_cap_sec`, `pfu.check_reserve_sec`), a Repair turn is
  capped at `time_left - final window`, and the final check always runs.
  Log lines: `pfu: Worker cap ...`, `pfu: Worker stopped at its time cap ...`.
  Tests: `tests/test_deadline.py`.

- **v2-11:** from the S-vs-N analysis on two tasks. (a) The check runner no
  longer runs helper files whose name starts with `_` or `.` (a `_common.py`
  counted as a failing check). (b) Plan predictions are renamed `P1..Pn`, the
  Checker sees the Plan and writes one probe `P<k>` per prediction; probes
  (`kind=probe`) measure the predicted quantity, leave the check list, and a
  failed/empty probe is UNKNOWN. (c) Register requirements may carry
  `evidence` (`established`/`not_established`/`unknown`) and, for
  `not_established`, a required `if_not_established` (DOTU type-3 "protected
  memory"): the Worker is told to state what it says instead of treating a
  figure from another source as the basis, and the Checker verifies it.
  Tests: `tests/test_v211.py`. See `../DOTU_STRUCTURAL_HARNESS.md` section 7.

- **v2-12 (separate copy, not shipped):** register scope binding, synthetic
  tests only. Requirements may carry `applies_to`, `value_from`, `scope_match`
  and `source_kind` (`record` / `external_norm` / `implied`). The validator
  forces `evidence = not_established` (with `if_not_established`) when
  `scope_match` is false, and an evidence status for every `external_norm`
  requirement. Intake and IntakeReview prompts ask for the fields and for
  rules that live outside the documents but are triggered by facts in them.
  No task-specific text. Tests: `tests/test_v212.py`.

- **v2-13 (separate copy):** the final message was overwritten by every later
  stage: in S runs on two tasks the message handed over was the Checker's
  report ("All 35 check scripts are in /tmp/pfu/checks/..."), not the
  Worker's summary. Now only the Worker, Repair and the single-session modes
  write it (`Events(sets_final=...)`, `run_turn(sets_final=...)`); Intake,
  IntakeReview, Goals, Plan and Checker replies still count turns and usage
  but never replace the answer. Tests: `tests/test_v213.py`.

- **v2-14 (separate copy):** an `external_norm` requirement must carry
  `rule_as_understood` (what the outside rule requires, as the model
  understands it), validated; the Worker states it as the working rule plus
  "adopted text not in the record, to be confirmed" (not "to be confirmed"
  alone), the Checker verifies the assertion and one no-self-contradiction
  check. Motivated by v2-12 on a rubric task: the register flagged the right
  outside rule but the deliverable only hedged. Includes v2-13 (final message
  from the executor only). Tests: `tests/test_v214.py`.

## v3: `PFU_MODE=v3a` and `PFU_MODE=v3g` (separate copy, `../DESIGN_V3_A_G.md`)

Two new arms in the same code; `off` (N) and `struct` (S) are unchanged
(every shared function takes the new behaviour only through an optional
argument the old modes never pass). Variant A is cheap reliability on the N
base; variant G adds an independent check of the hard requirements whose
findings count only with evidence the harness checked itself.

Budget: T = task limit; F = `min(0.25 T, max(300, 0.1 T))` (Codex's formula,
design section 6; `pfu.v3_final_window_sec`); R = `max(900, 0.1 T)`, v3g only
(`pfu.v3_reserve_sec`). Dollars are counted per task by `serve.DollarMeter`
from every `Events`' reported usage at $4 / $0.20 / $20 per million (fresh
input / cache read / output, `pfu.usd_cost`), plus a live lower-bound
estimate of output while a run is still going (per-message `output_tokens` in
the stream are placeholders, v2-6), so the cap can stop a run mid-way.

| Step | Mode | Code | Limit |
|---|---|---|---|
| S0 extraction | both | `serve.v3_extract` -> `v3_tools.py extract` in the task container: PDF (pdftotext, then pypdf/PyPDF2), DOCX/XLSX/PPTX (zip XML; openpyxl if importable), text files, and the task brief -> `/tmp/v3/extract/<rel>.txt`, `INDEX.tsv`, `ids.tsv`, `candidates.txt` (at most 300 lines, round-robin over files); a missing tool skips that format; stdout is one summary line, never document text | 90 s, $0 |
| S1 Worker | both | `serve.v3_worker_turn`; system prompt `off_mode.md` + `prompts/worker_v3.md` (acceptance notes `/tmp/v3/acceptance.json` incl. material claims with `premises`, early draft deliverable, generic review rules incl. "matching arithmetic confirms only the arithmetic", output hygiene) | T-F(-R) (`pfu.worker_cap_sec`); $7 soft cap (`PFU_V3_USD_CAP`) |
| S1w wrap-up | both | resume, `prompts/v3_wrapup.md`; only if S1 was stopped by a cap | F-60 s, +$1 |
| G1 gate | both | `serve.v3_gate` -> `v3_tools.py gate`: exists, regular, non-empty, parses (JSON/CSV load, DOCX >= 200 chars of text, XLSX has a sheet, PPTX a slide, PDF header, text not binary); unsupported format or no declared path = UNKNOWN (`pfu.g1_overall`) | 30 s |
| S1f fix | both | resume, `prompts/v3_fix.md`, once, only if G1 = FAIL | 10 min, +$1 |
| S2 Verifier | v3g | fresh session, `prompts/verifier_v3.md` (incl. the `premise` check), `sets_final=False`; runs only if time left > R and spent < $7 (`pfu.v3_should_verify`); deliverables and acceptance notes are snapshotted (bytes kept in the harness) and put back afterwards (`serve.v3_snapshot`/`v3_restore`); its brief carries the notes with the premise caps applied and premise ids added (`pfu.acceptance_premises`) | min(0.6 R, 20 min), +$1.5 |
| G2 evidence | v3g | `serve.v3_evidence` -> `v3_tools.py verify` (facts) + `pfu.g2_decide` (decision, harness-side): every compute check re-run, crash/timeout/no JSON = unknown, every input value must be found as a whole token or phrase in the extracted text or the deliverables (in the named file when it is one of those), quotes must match their files, "missing" terms must really be absent; premise items per design 6a (below, `pfu._g2_premise`); at most 6 added requirements (`pfu.verdict_items`); at most 8 traced failures, task -> safety (with premise failures) -> code -> other (`pfu.g2_select`) | 2 min |
| S3 Correction | v3g | resume of the Worker (same system prompt), `prompts/v3_correction.md`, exactly one round; starts only on a traced failure; premises not established ride along in the free slots (`pfu.g2_premise_gaps`) | 20 min, +$1.5 |
| G3 guard | v3g | snapshot before S3; re-run G1, then (only if no deliverable got worse) the evidence; rollback of deliverables and final message if a deliverable got worse at G1 (`pfu.g1_not_worse`, per deliverable) or a proven check went pass -> fail (`pfu.g3_regressions`). Each re-check starts only if it and a rollback still fit before the deadline (`serve.v3_g3_fits`); otherwise the correction is rolled back unchecked, since S3 edits the deliverables in place and nothing can be put back after the evaluator's cancel. `serve.v3_restore` retries a failed write once and returns what it could not put back; a partial rollback is logged as "rollback INCOMPLETE", never as "rolled back" | 2 min |
| S4 | both | last G1 for the log; the final message is the Worker's last accepted text (`pfu.v3_merge_final` keeps the earlier full summary if a resume replies with only a short note); no `[harness]` line is ever appended | -- |

Other v3-only behaviour: the time left goes into each USER turn
(`pfu.v3_time_note`), never the system prompt, so S1/S1w/S1f/S3 send
byte-identical system prompts and every resume can read the cache
(`serve.system_prompt_v3`); `task_mcp.py` caps a tool result at 16,000
characters (`TASK_MAX_TEXT`, set by `serve.mcp_config(max_text=...)` for v3
only) and the cut note points at grep. The model can call
`python3 /tmp/v3/_v3_tools.py totext <file> <out.txt>` for any PDF/office
file, its own deliverables included. Log lines are `v3: ...`, one per step
with its dollars and tokens (cache reads included), and a final per-step
cost line.

Deviation from the design text, on purpose: design section 2 accepts a
correction only if "G1 проходит". G3 reads that per deliverable, as "no
deliverable got worse at G1" (`pfu.g1_not_worse`), not as an overall PASS
after S3: a deliverable G1 already failed (and S1f could not fix) or cannot
parse (UNKNOWN format) would otherwise force a rollback of every correction,
whatever content failure it fixed. So a FAIL -> FAIL or UNKNOWN -> UNKNOWN
gate keeps a correction that has no proven regression; PASS -> anything else
and UNKNOWN -> FAIL roll it back.

### Premises of material claims (design section 6a)

Why: re-computing another party's calculation confirms its arithmetic, not
that its input conditions hold for the actual object, and G2 checked that
data is present, not that it applies (`../REVIEW_NOTE_SHORING_V3.md`). The
code checks independence and presence; whether a condition applies is the
model's call, and the code cannot prove it (a stated limitation).

| Design 6a | Code |
|---|---|
| 1. `claims[]` may carry `material: true` and `premises: [{premise, kind, value, source, site_source, status}]`; at most 5 material claims x 6 premises | `pfu.ACCEPTANCE_SCHEMA` (kinds `V3_PREMISE_KINDS`, statuses `V3_PREMISE_STATUS`); `pfu.acceptance_premises` caps (`V3_MAX_MATERIAL_CLAIMS`, `V3_MAX_PREMISES`), gives each kept premise the id `M<claim>.P<n>` and drops the rest, counted in one `v3: acceptance:` log line (`serve.v3_verify_and_correct`); the Worker's own file is never rewritten |
| 2. Worker rule: arithmetic confirms only arithmetic; list a third-party result's input conditions and confirm each against documents about the actual object; differs -> say the conclusion does not carry over, with a decision; no source -> name it as not established | `prompts/worker_v3.md` (acceptance example, `claims` bullet, one rule) |
| 3. Verifier check `premise`: `quote_claim` from the claim's document, `quote_site` from a different document about the actual object, `status` applies/differs/unknown; numeric ones may add a compute script | `prompts/verifier_v3.md`; `pfu.verdict_items` accepts a premise item only under a premise id and sets its check type and rank itself |
| 4. G2 for premises | `v3_tools.cmd_verify` (`premise` branch; `Corpus.quote_files`): both quotes searched in the extracted sources only, never the deliverables; the site quote counts from any file other than the claim quote's. `pfu._g2_premise`: claim quote not found -> unknown; `applies`/`differs` without a site quote, with one not found, or with one only in the claim's own file (self-confirmation) -> unknown; only then `applies` = pass, `differs` = fail. `pfu.premise_numeric_mismatch` (same unit token in both traced quotes, no pair within 2 %) and a premise's own compute script are logged as signals (`pfu.g2_premise_log`), never a verdict |
| 5. Correction: differs -> the conclusion does not carry over, and why; unknown -> name the premise and what would establish it; premise findings rank with safety | `prompts/v3_correction.md`; `pfu.g2_select` ranks `check == "premise"` with safety; `pfu.v3_fail_text(selected, gaps)` shows only traced quotes and lists the gaps under their own "Not failures" heading |

Two decisions the design leaves open, made here: (a) an unknown premise
reaches S3 only as a "not established" gap (`pfu.g2_premise_gaps`: the
claim's document states it, and the reviewer found no other document or the
only support is self-confirmation), only alongside a traced failure, and
only in the slots the failures leave (8 in all) -- S3 still runs "только при
доказанном отказе"; a `differs` without both quotes traced in different files
is never sent, not even as a gap. (b) G3 cannot re-check a premise finding
(it concerns the sources, which the correction does not change), so its
"kept" line counts fixed failures over the re-checkable ones and names the
premise findings apart.

Files: `v3_tools.py` (new; stdlib only, runs in the task container, re-
uploaded before every use, results returned through a file checked against
a nonce), `prompts/worker_v3.md`, `prompts/verifier_v3.md`,
`prompts/v3_wrapup.md`, `prompts/v3_fix.md`, `prompts/v3_correction.md`.
Tests: `tests/test_v3.py` (75 tests: design section 5 stage 0 list, plus the
budget math, the 6-addition cap, priority order, numeric tracing, G3 near
the deadline, partial rollbacks and the unchanged off/struct paths; and
design 6a: self-confirmation, a site quote from the claim's file, `applies`
without a site quote, `differs` traced or not, the numeric signal, the
5 x 6 caps, premise rank, gaps that never start S3 alone, and generic
prompts -- no quantity with a unit, dotted document id or elevation in any
v3 prompt). No task-specific text anywhere; `lessons.json` is not read in v3.

Not verified here: anything with a live model (stage 1 of the design) --
whether the Worker writes `acceptance.json`, whether a resume shows cache
reads, how close the live dollar estimate is to the result totals (hidden
reasoning tokens are not visible mid-run, so the soft cap fires late rather
than early), and pdftotext/pypdf/openpyxl paths (none installed on this
machine; the zip-XML and "tool absent" paths are tested). For design 6a:
whether the Worker marks material claims and lists premises at all (if it
does not, the Verifier has no premise ids to check), whether the Verifier
finds the document about the actual object, and the cost (+$0.3-0.6 per
task in the design's estimate; the v3 caps are unchanged).

## License

Apache-2.0 (`LICENSE`). See `NOTICE` for files carried over from the PLE
kit's own sample submissions and from this project's own draft1 entry.
