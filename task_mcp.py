# Copyright 2026 Google LLC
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
#
# Modified for cc-opus-v2 (Claude Code CLI harness): the `shell`, `read_file`,
# `write_file`, and `edit_file` tools below are carried over from
# `sample_submissions/agy-gemini/task_mcp.py` essentially unchanged (Claude
# Code's descriptions substituted for agy's), by way of this entry's own
# draft1 (`cc-opus/task_mcp.py`, not modified in place -- this is a separate
# file). `list_app_tools`/`describe_app_tool` and `call_app_tool` let this
# one stdio MCP server also reach the task's own MCP servers
# (`session.mcp_servers`), proxied the same way `taskbridge.MCPClient` does,
# instead of registering each app server natively in Claude Code's own
# `--mcp-config`. See this entry's README.md ("Why one stdio bridge instead
# of native HTTP MCP entries") for why.
#
# Changed from draft1, per from-imac/REVIEW_CC_OPUS_DRAFT1.md:
# - M4: `list_app_tools(server)` used to dump every tool's full description
#   and input schema in one uncapped response (a task's catalog can be ~500
#   KB -- docs/protocol.md -- well past MAX_MCP_OUTPUT_TOKENS). It is now
#   compact by default (name + first line of description), takes `query`
#   (substring/regex over name+description) and `offset`/`limit` to page
#   through a large catalog, and is clipped like every other tool's output.
#   `describe_app_tool(server, tool)` is new: the full description and input
#   schema for exactly one tool, once the model knows which one it wants.
# - m3: `call_app_tool`'s MCP `isError` is now threaded through to this
#   server's own `tools/call` response instead of always reporting success;
#   see `call_app_tool`'s own docstring.
# - m4: on an HTTP 404 with a session id already set, the app's handshake
#   state is dropped and `_ensure_app` retries once with a fresh
#   `initialize`, per the MCP spec's own guidance that a 404 on a session id
#   means the server no longer recognizes it.

"""Stdio MCP server exposing task container tools via `taskbridge.Relay`.

Claude Code runs in the serve container with its own file/shell tools turned
off (`--tools ""`) and only this server's tools allowed (`--allowedTools
mcp__bridge*`). It reaches the task container through `shell`, `read_file`,
`write_file`, and `edit_file`, all backed by `taskbridge.Relay` over
`TASK_RELAY_URL`. The task's own MCP servers (apps such as documents,
spreadsheets, email, CAD, etc., listed in `session.mcp_servers`) are not
registered as separate native MCP entries in Claude Code's `--mcp-config`;
instead this process proxies them too, through `list_app_tools`/
`describe_app_tool` (discover what an app offers) and `call_app_tool`
(invoke one of its tools), each request forwarded to
`TASK_RELAY_URL/mcp/<name>/` exactly as `taskbridge.MCPClient` would, using
the same JSON/SSE message parsing.
"""

from __future__ import annotations

import base64
from concurrent import futures
import itertools
import json
import os
import posixpath
import re
import sys
import threading
from typing import Any
import urllib.error
import urllib.request

# taskbridge.py sits beside this file, a folder python -I leaves off sys.path.
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import taskbridge  # pylint: disable=g-import-not-at-top,g-bad-import-order

RELAY = os.environ["TASK_RELAY_URL"]
WORKDIR = os.environ.get("TASK_WORKDIR", "/")
# {app_name: relay proxy URL}, e.g. {"docs": "http://127.0.0.1:PORT/TOKEN/mcp/docs/"}
# built by serve.py from session.mcp_servers via relay.mcp_url(name).
APPS: dict[str, str] = json.loads(os.environ.get("TASK_APPS") or "{}")
MCP_VERSION = "2025-06-18"  # the MCP protocol version this bridge asks for
# v3 (../DESIGN_V3_A_G.md section 3): serve.py sets TASK_MAX_TEXT=16000 for
# the v3 modes only -- every character of a tool result is re-sent on every
# later turn, so a smaller cap cuts the cache-read bill; the cut note then
# points at grep. Unset (off/struct): 40,000 and the old note, as before.
_V3_CAP = os.environ.get("TASK_MAX_TEXT")
MAX_TEXT = taskbridge.positive_int(_V3_CAP, 40_000) if _V3_CAP else 40_000
CUT_HINT = "; search with grep -n or read a line range instead" if _V3_CAP else ""
MAX_IMAGE = 5 << 20
IMAGE_MAGIC = {
    b"\x89PNG": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"GIF8": "image/gif",
    b"RIFF": "image/webp",
}
# the relay is local: skip any HTTP proxy
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
# write_file and edit_file take turns, so concurrent edits cannot undo each
# other
_files = threading.Lock()
# one handshake per app server, even if several tool calls race for it
_app_locks = {name: threading.Lock() for name in APPS}
_app_state = {
    name: {"session_id": None, "protocol_version": None, "tools": None}
    for name in APPS
}
_app_ids = {name: itertools.count(1) for name in APPS}


def _schema(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
  """Builds a JSON Schema object definition for an MCP tool.

  Args:
    props: Mapping of property names to JSON Schema definitions.
    required: List of required property names.

  Returns:
    A JSON Schema dictionary of type `object`.
  """
  return {"type": "object", "properties": props, "required": required}


TOOLS = [
    {
        "name": "shell",
        "description": (
            "Run a bash command in the task's Linux container (no internet)"
            " and return its exit code and output. Every call starts in"
            f" {WORKDIR}; a cd does not carry over. Use it to inspect files,"
            " run python3 and other installed tools, and check your"
            " deliverables."
        ),
        "inputSchema": _schema(
            {
                "command": {"type": "string"},
                "timeout_sec": {
                    "type": "integer",
                    "description": "default 600, at most 600",
                },
            },
            ["command"],
        ),
    },
    {
        "name": "read_file",
        "description": (
            "Read a file from the task container: text comes back with line"
            " numbers, png/jpeg/gif/webp images come back as images. Use offset"
            " and limit to page through long files."
        ),
        "inputSchema": _schema(
            {
                "path": {"type": "string"},
                "offset": {
                    "type": "integer",
                    "description": "first line to return, from 1",
                },
                "limit": {
                    "type": "integer",
                    "description": "number of lines (default 2000)",
                },
            },
            ["path"],
        ),
    },
    {
        "name": "write_file",
        "description": (
            "Write a text file in the task container, replacing it if it exists"
            " and creating its parent directories."
        ),
        "inputSchema": _schema(
            {"path": {"type": "string"}, "content": {"type": "string"}},
            ["path", "content"],
        ),
    },
    {
        "name": "edit_file",
        "description": (
            "Replace text in a file in the task container. old_text must appear"
            " exactly once, unless replace_all is true."
        ),
        "inputSchema": _schema(
            {
                "path": {"type": "string"},
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
                "replace_all": {"type": "boolean"},
            },
            ["path", "old_text", "new_text"],
        ),
    },
    {
        "name": "list_app_tools",
        "description": (
            "List the task's own MCP servers (apps such as documents,"
            " spreadsheets, email, or CAD) and the tools each one offers."
            " Call with no arguments to see which apps exist and how many"
            " tools each has; call with a server name to see that app's"
            " tool names and the first line of each description (compact --"
            " a catalog can be hundreds of tools). Use query to filter by a"
            " substring/regex over name+description, and offset/limit to"
            " page. Use describe_app_tool for one tool's full description"
            " and input schema, then call_app_tool to invoke it."
        ),
        "inputSchema": _schema(
            {
                "server": {
                    "type": "string",
                    "description": "an app name from a prior list_app_tools call; omit to list apps",
                },
                "query": {
                    "type": "string",
                    "description": "case-insensitive substring or regex over each tool's name+description",
                },
                "offset": {"type": "integer", "description": "first matching tool to return, from 0"},
                "limit": {"type": "integer", "description": "max tools to return (default 50)"},
            },
            [],
        ),
    },
    {
        "name": "describe_app_tool",
        "description": (
            "Get one app tool's full description and input schema (see"
            " list_app_tools for names)."
        ),
        "inputSchema": _schema(
            {"server": {"type": "string"}, "tool": {"type": "string"}},
            ["server", "tool"],
        ),
    },
    {
        "name": "call_app_tool",
        "description": (
            "Call one tool of one of the task's own MCP servers (see"
            " list_app_tools/describe_app_tool). Returns that tool's result"
            " content as-is (text and/or images); if the app itself reports"
            " the call failed, this tool call is reported as an error too,"
            " with that content as the error detail."
        ),
        "inputSchema": _schema(
            {
                "server": {"type": "string"},
                "tool": {"type": "string"},
                "arguments": {
                    "type": "object",
                    "description": "that tool's input, matching its input schema",
                },
            },
            ["server", "tool"],
        ),
    },
]


def relay(route: str, **fields: Any) -> dict[str, Any]:
  """Posts a JSON request to the local taskbridge relay.

  Args:
    route: Relay endpoint route (`exec`, `read_file`, or `write_file`).
    **fields: JSON payload fields to include in the request body.

  Returns:
    The parsed JSON response dictionary from the relay.
  """
  req = urllib.request.Request(
      f"{RELAY}/{route}",
      data=json.dumps(fields).encode(),
      method="POST",
      headers={"Content-Type": "application/json"},
  )
  with OPENER.open(req, timeout=900) as resp:
    return json.loads(resp.read())


def resolve(path: str) -> str:
  """Resolves `path` against `WORKDIR` and normalizes it.

  Args:
    path: Absolute or workdir-relative container path.

  Returns:
    The normalized absolute POSIX path in the container.
  """
  return posixpath.normpath(
      path if path.startswith("/") else posixpath.join(WORKDIR, path)
  )


def clip(content: str) -> str:
  """Truncates `content` in the middle if it exceeds `MAX_TEXT` characters.

  Args:
    content: Text string to clip.

  Returns:
    The original string if within `MAX_TEXT`, or a middle-truncated string.
  """
  if len(content) <= MAX_TEXT:
    return content
  return (
      content[: MAX_TEXT // 2]
      + f"\n[... {len(content) - MAX_TEXT} characters cut{CUT_HINT} ...]\n"
      + content[-MAX_TEXT // 2 :]
  )


def read_bytes(path: str) -> bytes:
  """Reads the full contents of `path` from the task container via the relay.

  Args:
    path: Absolute path inside the task container.

  Returns:
    Raw file bytes.

  Raises:
    ValueError: If the file cannot be read or exceeds the 10 MB read limit.
  """
  r = relay("read_file", path=path)
  if not r.get("ok"):
    raise ValueError(r.get("error") or f"could not read {path}")
  if r.get("truncated"):
    raise ValueError(
        f"{path} is {r.get('size')} bytes, over the 10 MB a read returns; work"
        " on it with shell"
    )
  return base64.b64decode(r["content_b64"])


def write_bytes(path: str, data: bytes) -> int:
  """Writes `data` to `path` in the task container via the relay.

  Args:
    path: Absolute path inside the task container.
    data: Raw bytes to write.

  Returns:
    The number of bytes written.

  Raises:
    ValueError: If the relay reports a write failure.
  """
  r = relay(
      "write_file",
      path=path,
      content_b64=base64.b64encode(data).decode(),
      append=False,
  )
  if not r.get("ok"):
    raise ValueError(r.get("error") or f"could not write {path}")
  return r.get("size", len(data))


def text(message: str) -> list[dict[str, Any]]:
  """Wraps `message` in an MCP text content block list.

  Args:
    message: Text content to return from a tool call.

  Returns:
    A single-element list containing the MCP text content block.
  """
  return [{"type": "text", "text": message}]


def shell(command: str, timeout_sec: int = 600) -> list[dict[str, Any]]:
  """Runs a bash command in the task container and formats the output for MCP.

  Args:
    command: Bash command string to execute.
    timeout_sec: Maximum execution time in seconds (up to `MAX_TIMEOUT_SEC`).

  Returns:
    An MCP content list with the command's exit code and clipped output.

  Raises:
    ValueError: If the relay rejects the `exec` request.
  """
  r = relay(
      "exec",
      command=command,
      timeout_sec=taskbridge.positive_int(
          timeout_sec, taskbridge.MAX_TIMEOUT_SEC, taskbridge.MAX_TIMEOUT_SEC
      ),
  )
  if not r.get("ok", True):
    raise ValueError(r.get("error"))
  notes = " (timed out)" if r.get("timed_out") else ""
  notes += " (output cut)" if r.get("truncated") else ""
  return text(
      f"exit_code={r.get('exit_code')}{notes}\n{clip(r.get('output') or '')}"
  )


def read_file(
    path: str, offset: int = 1, limit: int = 2000
) -> list[dict[str, Any]]:
  """Reads a text or image file from the task container.

  Args:
    path: Path to the file inside the task container.
    offset: 1-based starting line number for text files.
    limit: Maximum number of lines to return for text files.

  Returns:
    An MCP content list containing numbered text lines or base64 image data.
  """
  path = resolve(path)
  data = read_bytes(path)
  mime = next(
      (m for magic, m in IMAGE_MAGIC.items() if data.startswith(magic)), None
  )
  if mime and (mime != "image/webp" or data[8:12] == b"WEBP"):
    if len(data) > MAX_IMAGE:
      return text(
          f"{path} is a {len(data)}-byte image, too large to view; downscale it"
          " first"
      )
    return [
        {
            "type": "image",
            "data": base64.b64encode(data).decode(),
            "mimeType": mime,
        },
        {"type": "text", "text": f"{path} ({mime}, {len(data)} bytes)"},
    ]
  if b"\x00" in data[:8192]:
    return text(
        f"{path} is a binary file of {len(data)} bytes; inspect or convert it"
        " with shell commands"
    )
  lines = data.decode("utf-8", "replace").splitlines()
  start = taskbridge.positive_int(offset, 1)
  if not lines:
    return text(f"{path} is empty")
  if start > len(lines):
    return text(
        f"{path} has {len(lines)} line{'' if len(lines) == 1 else 's'}; offset"
        f" {start} is past the end"
    )
  shown = lines[start - 1 : start - 1 + taskbridge.positive_int(limit, 2000)]
  body = "\n".join(f"{n:6d}\t{line}" for n, line in enumerate(shown, start))
  more = (
      f"\n[lines {start}-{start + len(shown) - 1} of {len(lines)}]"
      if len(shown) < len(lines)
      else ""
  )
  return text(clip(body) + more)


def write_file(path: str, content: str) -> list[dict[str, Any]]:
  """Writes a UTF-8 text file to `path` in the task container.

  Args:
    path: Destination file path inside the task container.
    content: Text content to write.

  Returns:
    An MCP content list confirming the number of bytes written.
  """
  path = resolve(path)
  with _files:
    return text(f"wrote {write_bytes(path, content.encode())} bytes to {path}")


def edit_file(
    path: str, old_text: str, new_text: str, replace_all: bool = False
) -> list[dict[str, Any]]:
  """Replaces `old_text` with `new_text` in a file inside the task container.

  Args:
    path: Target file path inside the task container.
    old_text: Existing substring to search for.
    new_text: Replacement string.
    replace_all: Whether to replace all occurrences instead of requiring one.

  Returns:
    An MCP content list reporting the number of replacements made.

  Raises:
    ValueError: If `old_text` is not found, or appears multiple times when
      `replace_all` is `False`.
  """
  path = resolve(path)
  with _files:
    current = read_bytes(path).decode("utf-8")
    count = current.count(old_text) if old_text else 0
    if count == 0:
      raise ValueError(f"old_text was not found in {path}")
    if count > 1 and not replace_all:
      raise ValueError(
          f"old_text appears {count} times in {path}; give more context or set"
          " replace_all"
      )
    write_bytes(
        path,
        current.replace(old_text, new_text, -1 if replace_all else 1).encode(),
    )
  return text(f"replaced {count if replace_all else 1} occurrence(s) in {path}")


def _mcp_messages(body: str) -> list[dict[str, Any]]:
  """Extracts JSON-RPC message objects from a JSON or SSE response body.

  Mirrors `taskbridge.MCPClient.messages`, reimplemented here because this
  process has no `Session` to call it through.

  Args:
    body: Decoded HTTP response body string (raw JSON or SSE stream).

  Returns:
    List of parsed JSON-RPC message dictionaries found in `body`.
  """
  stripped = body.strip()
  if stripped.startswith(("{", "[")):
    chunks = [stripped]
  else:
    chunks = [
        "\n".join(
            line[5:].lstrip()
            for line in block.splitlines()
            if line.startswith("data:")
        )
        for block in re.split(r"\r?\n\r?\n", stripped)
    ]
  found = []
  for chunk in filter(None, chunks):
    try:
      data = json.loads(chunk)
    except ValueError:
      continue
    found += [
        m for m in (data if isinstance(data, list) else [data])
        if isinstance(m, dict)
    ]
  return found


class _AppSessionExpired(Exception):
  """Raised internally when an app server 404s a once-valid `Mcp-Session-Id`.

  Per the MCP spec (and `taskbridge.Relay`'s own proxying of it), a 404 on a
  session id means the server has forgotten it (restarted, evicted it, ...),
  not that the request itself was bad. Caught one level up (`_handshake`'s
  callers) to redo `initialize` once instead of surfacing a confusing error
  to the model for something a silent retry fixes. See
  from-imac/REVIEW_CC_OPUS_DRAFT1.md, m4.
  """


def _app_rpc(
    name: str, method: str, params: dict[str, Any] | None = None, *,
    notify: bool = False,
) -> dict[str, Any] | None:
  """Sends one JSON-RPC request or notification to app server `name`.

  POSTs directly to `APPS[name]` (the relay's local `/mcp/<name>/` proxy
  URL), carrying the session's `Mcp-Session-Id` and `MCP-Protocol-Version`
  once `initialize` has set them, exactly as `taskbridge.MCPClient.rpc` does
  over `Session.http`.

  Args:
    name: App server name (a key of `APPS`).
    method: JSON-RPC method (`initialize`, `tools/list`, `tools/call`, ...).
    params: Optional JSON-RPC `params` object.
    notify: If `True`, sends a notification (no `id`) and returns `None`.

  Returns:
    The JSON-RPC `result` dictionary, or `None` for a notification.

  Raises:
    _AppSessionExpired: On an HTTP 404 while a session id was already set
      (see that class's docstring); the caller decides whether to retry.
    ValueError: On any other HTTP error, a JSON-RPC error reply, or no
      matching response message.
  """
  state = _app_state[name]
  rid = None if notify else next(_app_ids[name])
  body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
  if params is not None:
    body["params"] = params
  if rid is not None:
    body["id"] = rid
  headers = {
      "Content-Type": "application/json",
      "Accept": "application/json, text/event-stream",
  }
  if state["session_id"]:
    headers["Mcp-Session-Id"] = state["session_id"]
  if state["protocol_version"]:
    headers["MCP-Protocol-Version"] = state["protocol_version"]
  req = urllib.request.Request(
      APPS[name],
      data=json.dumps(body).encode(),
      method="POST",
      headers=headers,
  )
  try:
    # The relay forwards this call to the evaluator's own app MCP server with
    # Relay._mcp's hardcoded timeout_sec=MAX_TIMEOUT_SEC (taskbridge.py), and
    # docs/protocol.md's http request spec allows a task MCP tool call to take
    # up to that same MAX_TIMEOUT_SEC (default 120 s, max 600 s). Match
    # `relay()`'s own margin above the 600 s exec cap so a legitimately slow
    # app tool call never times out here before the evaluator's own timeout
    # would fire.
    with OPENER.open(req, timeout=taskbridge.MAX_TIMEOUT_SEC + 30) as resp:
      sid = resp.headers.get("Mcp-Session-Id")
      if sid:
        state["session_id"] = sid
      raw = resp.read()
  except urllib.error.HTTPError as exc:  # pylint: disable=broad-exception-caught
    if exc.code == 404 and state["session_id"]:
      state["session_id"] = None
      state["protocol_version"] = None
      raise _AppSessionExpired(f"{name}: session id expired (404)") from None
    raw = exc.read()
    if exc.code >= 400 and not raw:
      raise ValueError(f"{name}.{method}: HTTP {exc.code}") from None
  if notify:
    return None
  text_body = raw.decode("utf-8", "replace")
  for message in _mcp_messages(text_body):
    if message.get("id") == rid:
      if "error" in message:
        raise ValueError(f"{name}.{method}: {message['error']}")
      result = message.get("result")
      return result if isinstance(result, dict) else {}
  raise ValueError(f"{name}.{method}: no answer in {text_body[:300]!r}")


def _handshake(name: str) -> None:
  """Performs `initialize` + `notifications/initialized` for app `name`.

  Updates `_app_state[name]["protocol_version"]`
  (`_app_rpc`/`_app_state["session_id"]` picks up the session id as a side
  effect of `initialize` itself). Called with `_app_locks[name]` held, both
  on first use (`_ensure_app`) and to recover from `_AppSessionExpired`.

  Args:
    name: App server name.
  """
  state = _app_state[name]
  result = _app_rpc(
      name,
      "initialize",
      {
          "protocolVersion": MCP_VERSION,
          "capabilities": {},
          "clientInfo": {"name": "cc-opus-v2-task-mcp", "version": "1"},
      },
  )
  version = (result or {}).get("protocolVersion")
  state["protocol_version"] = (
      version if isinstance(version, str) and version else MCP_VERSION
  )
  _app_rpc(name, "notifications/initialized", notify=True)


def _list_tools(name: str) -> list[dict[str, Any]]:
  """Pages through `tools/list` for app `name` and returns every tool.

  Args:
    name: App server name; must already be handshaked (`_handshake`).

  Returns:
    That server's tool definitions.
  """
  tools: list[dict[str, Any]] = []
  cursor = None
  for _ in range(100):  # taskbridge.MCPClient.list_tools's own page cap
    page = _app_rpc(name, "tools/list", {"cursor": cursor} if cursor else {})
    found = (page or {}).get("tools")
    tools += [
        t for t in (found if isinstance(found, list) else [])
        if isinstance(t, dict) and t.get("name")
    ]
    cursor = (page or {}).get("nextCursor")
    if not cursor:
      break
  return tools


def _ensure_app(name: str) -> list[dict[str, Any]]:
  """Performs the MCP handshake with app `name` on first use and lists its tools.

  Cached after the first call; concurrent callers for the same app block on
  `_app_locks[name]` rather than handshaking twice. If the handshake or
  first listing hits `_AppSessionExpired` (a 404 on a session id the first
  `initialize` itself just handed out -- unlikely, but the spec allows a
  server to do this), retries the whole handshake exactly once (draft1
  review m4).

  Args:
    name: App server name.

  Returns:
    That server's tool definitions, as returned by its `tools/list`.

  Raises:
    ValueError: If `name` is not one of this task's MCP servers, or the
      handshake or listing fails for a reason other than an expired session.
  """
  if name not in APPS:
    known = ", ".join(sorted(APPS)) or "(none)"
    raise ValueError(f"no such app MCP server {name!r}; known: {known}")
  with _app_locks[name]:
    state = _app_state[name]
    if state["tools"] is not None:
      return state["tools"]
    try:
      _handshake(name)
      tools = _list_tools(name)
    except _AppSessionExpired:
      _handshake(name)
      tools = _list_tools(name)
    state["tools"] = tools
  return tools


def _tool_matches(tools: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
  """Filters `tools` by a case-insensitive substring/regex over name+description.

  Args:
    tools: Tool definitions, as returned by `tools/list`.
    query: Substring or regex to match against `"<name> <description>"`; an
      invalid regex is matched as a literal substring instead of raising.

  Returns:
    The matching tools, in their original order.
  """
  if not query:
    return list(tools)
  try:
    pattern = re.compile(query, re.IGNORECASE)
  except re.error:
    pattern = re.compile(re.escape(query), re.IGNORECASE)
  return [
      t for t in tools
      if pattern.search(f"{t.get('name', '')} {t.get('description', '')}")
  ]


def list_app_tools(
    server: str = "", query: str = "", offset: int = 0, limit: int = 50
) -> list[dict[str, Any]]:
  """Lists the task's app MCP servers, or one server's tools, compactly.

  Fix for draft1 review M4: a task's app catalog can be ~500 KB
  (docs/protocol.md), well past `MAX_MCP_OUTPUT_TOKENS`. With `server`
  given, this now returns only each matching tool's name and the first line
  of its description, paged by `offset`/`limit` and clipped; the full
  description and input schema of one tool is `describe_app_tool`'s job.

  Args:
    server: An app name to detail, or `""` to summarize every app.
    query: Optional substring/regex filter over name+description (only used
      with `server`).
    offset: First matching tool to show, 0-based.
    limit: Maximum tools to show (default 50, capped at 500).

  Returns:
    An MCP text content list.
  """
  if not server:
    if not APPS:
      return text("this task has no MCP servers of its own (session.mcp_servers is empty)")
    lines = []
    for name in APPS:
      try:
        lines.append(f"{name}: {len(_ensure_app(name))} tool(s)")
      except Exception as exc:  # pylint: disable=broad-exception-caught
        lines.append(f"{name}: could not list its tools ({exc})")
    return text(clip("\n".join(lines)))
  tools = _ensure_app(server)
  matches = _tool_matches(tools, query)
  if not matches:
    return text(
        f"{server} has no tool matching {query!r}" if query else f"{server} has no tools"
    )
  start = taskbridge.positive_int(offset, 0)
  count = taskbridge.positive_int(limit, 50, 500)
  page = matches[start : start + count]
  lines = [
      f"- {t['name']}: {(t.get('description') or '').strip().splitlines()[0]}"
      if (t.get("description") or "").strip()
      else f"- {t['name']}"
      for t in page
  ]
  remaining = len(matches) - start - len(page)
  more = f"\n[{remaining} more; call again with offset={start + len(page)}]" if remaining > 0 else ""
  shown = f"{start + 1}-{start + len(page)}" if page else "0-0"
  filt = f" matching {query!r}" if query else ""
  header = f"{server} ({len(matches)} tool(s){filt}, showing {shown}):\n"
  return text(clip(header + "\n".join(lines) + more))


def describe_app_tool(server: str, tool: str) -> list[dict[str, Any]]:
  """Returns one app tool's full description and input schema.

  Args:
    server: App server name (see `list_app_tools`).
    tool: Tool name on that server.

  Returns:
    An MCP text content list with that tool's description and JSON Schema.

  Raises:
    ValueError: If `server` or `tool` is not known.
  """
  tools = _ensure_app(server)
  match = next((t for t in tools if t.get("name") == tool), None)
  if match is None:
    known = ", ".join(sorted(t.get("name", "") for t in tools)) or "(none)"
    raise ValueError(f"{server} has no tool named {tool!r}; known: {known}")
  body = (
      f"{match['name']}: {match.get('description', '')}\ninput schema:"
      f" {json.dumps(match.get('inputSchema') or {})}"
  )
  return text(clip(body))


def call_app_tool(
    server: str, tool: str, arguments: dict[str, Any] | None = None
) -> tuple[list[dict[str, Any]], bool]:
  """Calls one tool of one app MCP server and returns its content as-is.

  Fix for draft1 review m3: this now returns the app's own `isError` flag
  alongside the content (`call`'s dispatcher threads it through to this
  server's own `tools/call` response), instead of always reporting success
  no matter what the app server said. Fix for m4: a `tools/call` that hits
  an expired session (`_AppSessionExpired`) is retried once after a fresh
  handshake.

  Args:
    server: App server name (see `list_app_tools`).
    tool: Tool name on that server.
    arguments: That tool's input arguments.

  Returns:
    `(content, is_error)`: the app tool's own MCP content list (text and/or
    image blocks), passed through unchanged, and whether the app itself
    reported the call as an error. Falls back to a text summary if the
    server did not return a content list.
  """
  _ensure_app(server)  # handshakes and validates `server` if not done yet
  try:
    result = _app_rpc(server, "tools/call", {"name": tool, "arguments": arguments or {}})
  except _AppSessionExpired:
    with _app_locks[server]:
      _handshake(server)
    result = _app_rpc(server, "tools/call", {"name": tool, "arguments": arguments or {}})
  content = (result or {}).get("content")
  is_error = bool((result or {}).get("isError"))
  if isinstance(content, list) and content:
    return content, is_error
  status = "error" if is_error else "ok"
  return text(f"{server}.{tool}: {status} {json.dumps(result)[:2000]}"), is_error


HANDLERS = {
    "shell": shell,
    "read_file": read_file,
    "write_file": write_file,
    "edit_file": edit_file,
    "list_app_tools": list_app_tools,
    "describe_app_tool": describe_app_tool,
    "call_app_tool": call_app_tool,
}
_out = threading.Lock()


def send(message: dict[str, Any]) -> None:
  """Writes a JSON-RPC message line to stdout under a lock.

  Args:
    message: JSON-RPC response dictionary.
  """
  with _out:
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def call(rid: Any, params: dict[str, Any]) -> None:
  """Executes a `tools/call` request and sends the JSON-RPC response.

  A handler normally returns just a content list (`isError: False`); fix
  for draft1 review m3: `call_app_tool` instead returns `(content,
  is_error)` so the app server's own failure signal reaches the model
  instead of always reporting success.

  Args:
    rid: JSON-RPC request ID.
    params: Request `params` dictionary containing `name` and `arguments`.
  """
  name, args = params.get("name"), params.get("arguments") or {}
  try:
    if name not in HANDLERS:
      raise ValueError(f"unknown tool {name}")
    outcome = HANDLERS[name](**args)
    if isinstance(outcome, tuple) and len(outcome) == 2:
      content, is_error = outcome
    else:
      content, is_error = outcome, False
    send({
        "jsonrpc": "2.0",
        "id": rid,
        "result": {"content": content, "isError": is_error},
    })
  except Exception as exc:  # pylint: disable=broad-exception-caught
    message = (
        str(exc)
        if isinstance(exc, ValueError)
        else f"{type(exc).__name__}: {exc}"
    )
    send({
        "jsonrpc": "2.0",
        "id": rid,
        "result": {"content": text(f"error: {message}"), "isError": True},
    })


def error(rid: Any, code: int, message: str) -> None:
  """Sends a JSON-RPC error response to stdout.

  Args:
    rid: JSON-RPC request ID (or `None` if unknown).
    code: JSON-RPC numeric error code.
    message: Human-readable error message.
  """
  send(
      {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}
  )


def handle(pool: futures.ThreadPoolExecutor, req: Any) -> None:
  """Dispatches a single JSON-RPC message read from stdin.

  Executes `tools/call` in `pool` so long-running commands (including app
  tool calls and first-use app handshakes) do not block other requests.
  Ignores notifications and returns an Invalid Request error for non-dict
  messages.

  Args:
    pool: Thread pool executor for running tool calls concurrently.
    req: Parsed JSON-RPC request message.
  """
  if not isinstance(req, dict):
    error(None, -32600, "invalid request: not a JSON object")
    return
  rid, method = req.get("id"), req.get("method")
  if rid is None:
    return
  params = req.get("params") if isinstance(req.get("params"), dict) else {}
  if method == "initialize":
    version = params.get("protocolVersion", MCP_VERSION)
    send({
        "jsonrpc": "2.0",
        "id": rid,
        "result": {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "bridge", "version": "1"},
        },
    })
  elif method == "tools/list":
    send({"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}})
  elif method == "tools/call":
    pool.submit(call, rid, params)
  elif method == "ping":
    send({"jsonrpc": "2.0", "id": rid, "result": {}})
  else:
    error(rid, -32601, f"unknown method {method}")


def main() -> None:
  """Reads JSON-RPC lines from stdin and dispatches them until EOF."""
  pool = futures.ThreadPoolExecutor(8)
  for line in sys.stdin:
    if not line.strip():
      continue
    try:
      msg = json.loads(line)
    except ValueError:
      error(None, -32700, "parse error: not JSON")
      continue
    for req in msg if isinstance(msg, list) and msg else [msg]:
      handle(pool, req)


if __name__ == "__main__":
  main()
