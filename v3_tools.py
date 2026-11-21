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

"""Harness v3 helper that runs INSIDE THE TASK CONTAINER (../DESIGN_V3_A_G.md).

`serve.py` uploads this file to `/tmp/v3/_v3_tools.py` before every use (so a
model that edited the container copy cannot change what the harness runs) and
calls one subcommand at a time through `session.exec`:

    python3 /tmp/v3/_v3_tools.py <command> <args.json>

Every command reads its arguments from a JSON file, writes its full result to
the `out` path named there (read back by the harness with `read_file`, so a
100 KB exec-output cut can never corrupt it), and prints exactly ONE short
JSON summary line to stdout -- never document text (design section 4:
"extractions are not printed whole").

Commands:

- `extract` (S0): text of the task's PDF/DOCX/XLSX/PPTX and text files under
  the working directory into `<root>/extract/<rel>.txt`, plus `INDEX.tsv`,
  `ids.tsv` (requirement-like identifiers -> file:line) and `candidates.txt`
  (sentences with normative wording, at most 300 lines). Skips a format
  gracefully when its tool is absent; stops at its time budget.
- `gate` (G1): each declared deliverable exists, is a regular non-empty file
  and parses; an unsupported format is UNKNOWN, never "pass".
- `verify` (G2/G3 facts): re-runs every compute check script, traces each of
  its input values with grep-like search in the extracted text or the
  deliverables, and looks up quotes and "absent" terms; for a `premise`
  item, where its two quotes are in the extracted sources and whether the
  one about the actual object comes only from the claim's own file. It only
  reports facts; the pass/fail/unknown DECISION is `pfu.g2_decide`,
  harness-side.
- `stat` / `remove`: hashes for the deliverable snapshot/restore around the
  Verifier and the Correction (and deletion of a file the Verifier created).
- `totext <src> <dst>`: the same text extraction for one file, offered to the
  model (its own deliverables included); prints only a status line.

Stdlib only, and written for an older python3 as well (no walrus, no match,
no 3.9+ string methods): this runs in whatever Python the task image has.
Nothing here knows anything about any particular task.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from xml.etree import ElementTree as ET

MAX_CANDIDATES = 300
MAX_ID_ROWS = 4000
MAX_ID_PER_TOKEN = 10
MAX_FILES = 3000
MAX_OFFICE_BYTES = 60 * 1024 * 1024
MAX_TEXT_BYTES = 8 * 1024 * 1024
MIN_QUOTE_CHARS = 10  # a shorter "quote" matches almost anything: no evidence
INSTRUCTION_NAME = "_task_instruction.txt"

PDF_EXT = (".pdf",)
DOCX_EXT = (".docx", ".docm")
XLSX_EXT = (".xlsx", ".xlsm")
PPTX_EXT = (".pptx",)
TEXT_EXT = (
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".yaml", ".yml",
    ".xml", ".html", ".htm", ".rst", ".tex", ".ini", ".cfg", ".toml", ".py",
    ".log", ".dat",
)
ALL_EXT = PDF_EXT + DOCX_EXT + XLSX_EXT + PPTX_EXT + TEXT_EXT
# Directories never worth walking (environments, caches, VCS) and, when the
# working directory is "/", the system tree.
SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    "site-packages", "dist-packages", ".cache", ".mypy_cache", ".pytest_cache",
}
SYSTEM_DIRS = {
    "proc", "sys", "dev", "usr", "lib", "lib32", "lib64", "bin", "sbin",
    "etc", "var", "run", "boot", "opt", "tmp", "snap", "srv", "media", "mnt",
}

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


# ---------------------------------------------------------------------------
# Text extraction, shared by extract, gate, verify and totext so that what
# the model greps and what the harness traces is always the same text.
# ---------------------------------------------------------------------------


def _fmt_num(raw):
  """Writes a stored spreadsheet number the way a reader would type it."""
  try:
    value = float(raw)
  except (TypeError, ValueError):
    return str(raw)
  if value != value or value in (float("inf"), float("-inf")):
    return str(raw)
  if value == int(value) and abs(value) < 1e15:
    return str(int(value))
  return "%.12g" % value


def _docx_par(p):
  parts = []
  for el in p.iter():
    if el.tag == W + "t" and el.text:
      parts.append(el.text)
    elif el.tag == W + "tab":
      parts.append("\t")
    elif el.tag in (W + "br", W + "cr"):
      parts.append(" ")
  return "".join(parts).strip()


def _docx_lines(el, out):
  for child in el:
    if child.tag == W + "p":
      text = _docx_par(child)
      if text:
        out.append(text)
    elif child.tag == W + "tbl":
      # one line per table row, cells joined by " | ": a requirement and its
      # value usually sit in one row, so one grep line finds both
      for tr in child.iter(W + "tr"):
        cells = []
        for tc in tr.findall(W + "tc"):
          cells.append(" ".join(t for t in (_docx_par(p) for p in tc.iter(W + "p")) if t))
        if any(cells):
          out.append(" | ".join(cells))
    else:
      _docx_lines(child, out)


def docx_text(path):
  out = []
  with zipfile.ZipFile(path) as z:
    names = set(z.namelist())
    parts = ["word/document.xml"] + sorted(
        n for n in names
        if re.match(r"word/(header|footer|footnotes|endnotes|comments)\d*\.xml$", n)
    )
    for name in parts:
      if name in names:
        _docx_lines(ET.fromstring(z.read(name)), out)
  return "\n".join(out)


def _col_index(ref):
  letters = re.match(r"[A-Z]+", ref or "")
  if not letters:
    return None
  n = 0
  for ch in letters.group(0):
    n = n * 26 + (ord(ch) - 64)
  return n - 1


def _xlsx_text_openpyxl(path):
  import openpyxl  # optional; the zip path below needs nothing
  lines = []
  book = openpyxl.load_workbook(path, read_only=True, data_only=True)
  try:
    for ws in book.worksheets:
      lines.append("## sheet: %s" % ws.title)
      for idx, row in enumerate(ws.iter_rows(values_only=True), 1):
        cells = ["" if v is None else (_fmt_num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)) for v in row]
        while cells and cells[-1] == "":
          cells.pop()
        if cells:
          lines.append("r%d: %s" % (idx, " | ".join(cells)))
  finally:
    book.close()
  return "\n".join(lines)


def _xlsx_text_zip(path):
  lines = []
  with zipfile.ZipFile(path) as z:
    names = set(z.namelist())
    shared = []
    if "xl/sharedStrings.xml" in names:
      for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(S + "si"):
        shared.append("".join(t.text or "" for t in si.iter(S + "t")))
    sheets = []
    try:
      book = ET.fromstring(z.read("xl/workbook.xml"))
      rels = {}
      if "xl/_rels/workbook.xml.rels" in names:
        for rel in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(PKG_REL + "Relationship"):
          rels[rel.get("Id")] = rel.get("Target") or ""
      for sh in book.iter(S + "sheet"):
        target = rels.get(sh.get(R_ID), "")
        target = target.lstrip("/")
        if target and not target.startswith("xl/"):
          target = "xl/" + target
        sheets.append((sh.get("name") or "?", target))
    except (KeyError, ET.ParseError):
      sheets = []
    if not sheets or not all(t in names for _, t in sheets):
      sheets = [
          (os.path.splitext(os.path.basename(n))[0], n)
          for n in sorted(names, key=lambda s: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)])
          if re.match(r"xl/worksheets/sheet\d+\.xml$", n)
      ]
    for title, target in sheets:
      lines.append("## sheet: %s" % title)
      root = ET.fromstring(z.read(target))
      for row in root.iter(S + "row"):
        cells = {}
        for c in row.findall(S + "c"):
          col = _col_index(c.get("r"))
          if col is None:
            col = len(cells)
          kind = c.get("t")
          v = c.find(S + "v")
          f = c.find(S + "f")
          if kind == "s" and v is not None:
            try:
              text = shared[int(v.text)]
            except (ValueError, IndexError, TypeError):
              text = ""
          elif kind == "inlineStr":
            text = "".join(t.text or "" for t in c.iter(S + "t"))
          elif kind == "b" and v is not None:
            text = "TRUE" if v.text == "1" else "FALSE"
          elif v is not None and v.text is not None:
            text = v.text if kind in ("str", "e") else _fmt_num(v.text)
          else:
            text = ""
          if f is not None and f.text:
            text = "%s (=%s)" % (text, f.text)
          cells[col] = text
        if cells:
          width = max(cells) + 1
          values = [cells.get(i, "") for i in range(width)]
          lines.append("r%s: %s" % (row.get("r") or "?", " | ".join(values)))
  return "\n".join(lines)


def xlsx_text(path):
  try:
    return _xlsx_text_openpyxl(path)
  except Exception:  # pylint: disable=broad-exception-caught
    # not installed, or it choked on this file: the stdlib reader needs nothing
    return _xlsx_text_zip(path)


def pptx_text(path):
  lines = []
  with zipfile.ZipFile(path) as z:
    slides = sorted(
        (n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
        key=lambda s: int(re.findall(r"\d+", s)[-1]),
    )
    for i, name in enumerate(slides, 1):
      lines.append("## slide %d" % i)
      for p in ET.fromstring(z.read(name)).iter(A + "p"):
        text = "".join(t.text or "" for t in p.iter(A + "t")).strip()
        if text:
          lines.append(text)
  return "\n".join(lines)


def pdf_text(path, timeout):
  """pdftotext first (fast, keeps layout), then pypdf/PyPDF2 if importable."""
  tool = shutil.which("pdftotext")
  if tool and timeout > 1:
    try:
      proc = subprocess.run(
          [tool, "-layout", "-q", path, "-"], stdout=subprocess.PIPE,
          stderr=subprocess.DEVNULL, timeout=timeout,
      )
      if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.decode("utf-8", "replace"), "pdftotext"
    except (OSError, subprocess.SubprocessError):
      pass
  reader_cls = None
  try:
    from pypdf import PdfReader as reader_cls  # pylint: disable=import-outside-toplevel
  except ImportError:
    try:
      from PyPDF2 import PdfReader as reader_cls  # pylint: disable=import-outside-toplevel
    except ImportError:
      reader_cls = None
  if reader_cls is None:
    return None, "no pdf tool (pdftotext, pypdf)"
  import logging  # pylint: disable=import-outside-toplevel
  import warnings  # pylint: disable=import-outside-toplevel
  logging.disable(logging.CRITICAL)  # pypdf warns per odd object; never print it
  warnings.simplefilter("ignore")
  deadline = time.monotonic() + max(1.0, timeout)
  pages = []
  for page in reader_cls(path).pages:
    if time.monotonic() > deadline:
      pages.append("[... extraction stopped at the time budget ...]")
      break
    pages.append(page.extract_text() or "")
  return "\n\f\n".join(pages), "pypdf"


def read_text_file(path):
  with open(path, "rb") as f:
    data = f.read(MAX_TEXT_BYTES + 1)
  if b"\x00" in data[:8192]:
    return None
  return data[:MAX_TEXT_BYTES].decode("utf-8", "replace")


ZIP_EXT = (".zip",)
ZIP_MAX_MEMBERS = 64
ZIP_MAX_MEMBER_BYTES = 32 * 1024 * 1024


def zip_text(path, timeout=30.0):
  """v3g.1 (from v3.1c): the text of an archive's members, each under a `== name ==` line.

  A deliverable packed as a .zip (a submission archive of JSON, CSV, xlsx,
  docx, pdf ...) was invisible to G2: no quote or input value could ever be
  traced in it, so every check on it came out unknown. Members are read in
  memory (text) or through a private temporary copy (office/pdf); nested
  archives, oversized members and unsupported formats are skipped.
  """
  import tempfile  # pylint: disable=import-outside-toplevel
  parts = []
  deadline = time.monotonic() + timeout
  with zipfile.ZipFile(path) as z:
    infos = [i for i in z.infolist() if not i.is_dir()][:ZIP_MAX_MEMBERS]
    with tempfile.TemporaryDirectory(prefix="v3zip-") as tmp:
      for n, info in enumerate(infos):
        if time.monotonic() > deadline or info.file_size > ZIP_MAX_MEMBER_BYTES:
          continue
        ext = os.path.splitext(info.filename)[1].lower()
        if ext in ZIP_EXT:
          continue
        if ext in TEXT_EXT:
          data = z.read(info)
          if b"\x00" in data[:8192]:
            continue
          text = data[:MAX_TEXT_BYTES].decode("utf-8", "replace")
        elif ext in PDF_EXT + DOCX_EXT + XLSX_EXT + PPTX_EXT:
          member = os.path.join(tmp, "m%d%s" % (n, ext))
          with open(member, "wb") as f:
            f.write(z.read(info))
          text, _ = text_of(member, max(1.0, deadline - time.monotonic()))
        else:
          continue
        if text:
          parts.append("== %s ==\n%s" % (info.filename, text))
  return "\n".join(parts)


def text_of(path, timeout=30.0):
  """Returns `(text or None, how)` for one file; never raises."""
  ext = os.path.splitext(path)[1].lower()
  try:
    if ext in ZIP_EXT:
      return zip_text(path, timeout) or None, "zip members"
    if ext in PDF_EXT:
      return pdf_text(path, timeout)
    if ext in DOCX_EXT:
      return docx_text(path), "docx-xml"
    if ext in XLSX_EXT:
      return xlsx_text(path), "xlsx"
    if ext in PPTX_EXT:
      return pptx_text(path), "pptx-xml"
    if ext in TEXT_EXT:
      text = read_text_file(path)
      return (text, "text") if text is not None else (None, "binary content")
    return None, "format not extracted"
  except Exception as exc:  # pylint: disable=broad-exception-caught
    return None, "error: %s" % type(exc).__name__


# ---------------------------------------------------------------------------
# S0: extract.
# ---------------------------------------------------------------------------

# Requirement-like identifiers: two or more capitals (optionally a second
# capital group) then digits ("REQ-12", "SR3.1", "AB-CD-04"), or one capital
# with an explicit separator ("R-1", "H_2"). One capital glued to digits
# ("A1", "M8") is left out on purpose: spreadsheet references and sizes.
ID_RE = re.compile(
    r"(?<![A-Za-z0-9])("
    r"[A-Z]{2,8}(?:[-_][A-Z]{1,8})*[-_.]?\d{1,5}(?:[.\-]\d{1,4}){0,3}[a-z]?"
    r"|[A-Z][-_]\d{1,5}(?:[.\-]\d{1,4}){0,3}"
    r")(?![A-Za-z0-9])"
)
NORM_RE = re.compile(
    r"\b(shall|must|required|requires|requirement|mandatory|not exceed|"
    r"not to exceed|at least|no less than|not less than|no more than|"
    r"not more than|minimum|maximum|prohibited|not permitted|is limited to)\b",
    re.IGNORECASE,
)
FORMULA_RE = re.compile(r"\(=[^)]*\)")


def _walk(workdir, skip_root, limit):
  top_is_root = os.path.abspath(workdir) == "/"
  found = []
  for base, dirs, files in os.walk(workdir):
    rel_base = os.path.relpath(base, workdir)
    keep = []
    for d in sorted(dirs):
      full = os.path.join(base, d)
      if d in SKIP_DIRS or d.startswith(".") or os.path.abspath(full) == skip_root:
        continue
      if top_is_root and rel_base == "." and d in SYSTEM_DIRS:
        continue
      if os.path.islink(full):
        continue
      keep.append(d)
    dirs[:] = keep
    for name in sorted(files):
      if name.startswith(".") or os.path.splitext(name)[1].lower() not in ALL_EXT:
        continue  # only files we can extract count toward the limit
      found.append(os.path.join(base, name))
      if len(found) >= limit:
        return found
  return found


def _scan_lines(label, text, ids, id_counts, cands):
  for n, line in enumerate(text.splitlines(), 1):
    clean = FORMULA_RE.sub("", line)
    for m in ID_RE.finditer(clean):
      token = m.group(1)
      if id_counts.get(token, 0) < MAX_ID_PER_TOKEN and len(ids) < MAX_ID_ROWS:
        id_counts[token] = id_counts.get(token, 0) + 1
        ids.append((token, label, n))
    if NORM_RE.search(clean):
      sentence = " ".join(clean.split())
      if sentence:
        cands.append("%s:%d: %s" % (label, n, sentence[:400]))


def cmd_extract(args):
  start = time.monotonic()
  budget = float(args.get("budget_sec") or 90)
  deadline = start + budget
  workdir = os.path.abspath(args["workdir"])
  root = os.path.abspath(args["root"])
  extract_dir = os.path.join(root, "extract")
  os.makedirs(extract_dir, exist_ok=True)
  index = []
  ids, id_counts = [], {}
  per_source = []  # [(label, [candidate lines])], merged round-robin below
  counts = {"extracted": 0, "skipped": 0, "errors": 0}
  stopped = False

  instruction = os.path.join(extract_dir, INSTRUCTION_NAME)
  if os.path.isfile(instruction):
    text = read_text_file(instruction) or ""
    cands = []
    _scan_lines("(task instruction)", text, ids, id_counts, cands)
    per_source.append(("(task instruction)", cands))

  for path in _walk(workdir, root, MAX_FILES):
    if time.monotonic() > deadline:
      stopped = True
      break
    rel = os.path.relpath(path, workdir)
    ext = os.path.splitext(path)[1].lower()
    if ext in PDF_EXT:
      kind = "pdf"
    elif ext in DOCX_EXT:
      kind = "docx"
    elif ext in XLSX_EXT:
      kind = "xlsx"
    elif ext in PPTX_EXT:
      kind = "pptx"
    elif ext in TEXT_EXT:
      kind = "text"
    else:
      continue
    try:
      size = os.path.getsize(path)
    except OSError:
      continue
    limit = MAX_TEXT_BYTES if kind == "text" else MAX_OFFICE_BYTES
    dest = os.path.join(extract_dir, rel + ".txt")
    if size > limit:
      index.append((path, kind, "skipped: %d bytes, over the size limit" % size, 0, ""))
      counts["skipped"] += 1
      continue
    text, how = text_of(path, timeout=min(30.0, max(0.0, deadline - time.monotonic())))
    if text is None:
      status = ("error: " + how) if how.startswith("error") else ("skipped: " + how)
      counts["errors" if how.startswith("error") else "skipped"] += 1
      index.append((path, kind, status, 0, ""))
      continue
    try:
      os.makedirs(os.path.dirname(dest), exist_ok=True)
      with open(dest, "w", encoding="utf-8") as f:
        f.write(text if text.endswith("\n") else text + "\n")
    except OSError as exc:
      counts["errors"] += 1
      index.append((path, kind, "error: %s" % type(exc).__name__, 0, ""))
      continue
    counts["extracted"] += 1
    index.append((path, kind, "ok (%s)" % how, len(text), dest))
    cands = []
    _scan_lines(rel, text, ids, id_counts, cands)
    if cands:
      per_source.append((rel, cands))

  with open(os.path.join(extract_dir, "INDEX.tsv"), "w", encoding="utf-8") as f:
    f.write("source\tkind\tstatus\tchars\textract\n")
    for row in index:
      f.write("\t".join(str(x).replace("\t", " ") for x in row) + "\n")
  with open(os.path.join(extract_dir, "ids.tsv"), "w", encoding="utf-8") as f:
    f.write("id\tsource\tline\n")
    for token, label, n in ids:
      f.write("%s\t%s\t%d\n" % (token, label, n))
  # round-robin across sources, so one long document cannot fill all 300 lines
  merged = []
  queues = [list(c) for _, c in per_source]
  while len(merged) < MAX_CANDIDATES and any(queues):
    for q in queues:
      if q and len(merged) < MAX_CANDIDATES:
        merged.append(q.pop(0))
  with open(os.path.join(extract_dir, "candidates.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(merged) + ("\n" if merged else ""))
  tools = {"pdftotext": bool(shutil.which("pdftotext"))}
  for mod in ("pypdf", "openpyxl"):
    try:
      __import__(mod)
      tools[mod] = True
    except ImportError:
      tools[mod] = False
  return {
      "ok": True, "files": len(index), "extracted": counts["extracted"],
      "skipped": counts["skipped"], "errors": counts["errors"],
      "ids": len(ids), "candidates": len(merged), "stopped_at_budget": stopped,
      "elapsed_sec": round(time.monotonic() - start, 1), "tools": tools,
  }


# ---------------------------------------------------------------------------
# G1: deliverable gate.
# ---------------------------------------------------------------------------

GATE_TEXT = (".txt", ".md", ".markdown", ".yaml", ".yml", ".html", ".htm", ".xml", ".py", ".rst", ".tex")


def gate_one(path, declared=""):
  """One deliverable: `{"path", "status": pass|fail|unknown, "observed"}`."""
  res = {"path": path, "status": "fail", "observed": ""}
  if not path:
    res.update(status="unknown", observed="no path given")
    return res
  if not os.path.lexists(path):
    res["observed"] = "missing"
    return res
  if not os.path.isfile(path):
    res["observed"] = "not a regular file"
    return res
  size = os.path.getsize(path)
  if size == 0:
    res["observed"] = "empty"
    return res
  ext = os.path.splitext(path)[1].lower()
  if not ext and declared:
    token = str(declared).strip().lower().lstrip(".")
    ext = "." + token if re.fullmatch(r"[a-z0-9]{1,5}", token) else ""
  try:
    if ext == ".json":
      with open(path, encoding="utf-8") as f:
        json.load(f)
      res.update(status="pass", observed="%d bytes, valid JSON" % size)
    elif ext in (".csv", ".tsv"):
      import csv  # pylint: disable=import-outside-toplevel
      with open(path, encoding="utf-8-sig", newline="") as f:
        rows = sum(1 for _ in zip(range(1000000), csv.reader(f, delimiter="\t" if ext == ".tsv" else ",")))
      res.update(status="pass" if rows else "fail", observed="%d bytes, %d rows" % (size, rows))
    elif ext in DOCX_EXT:
      with zipfile.ZipFile(path) as z:
        bad = z.testzip()
      if bad is not None:
        res["observed"] = "zip member corrupt"
      else:
        chars = len(docx_text(path).strip())
        res.update(status="pass" if chars >= 200 else "fail", observed="%d characters of text" % chars)
    elif ext in XLSX_EXT:
      with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        book = z.read("xl/workbook.xml") if "xl/workbook.xml" in z.namelist() else b""
      sheets = len(ET.fromstring(book).findall(".//" + S + "sheet")) if book else 0
      if bad is not None:
        res["observed"] = "zip member corrupt"
      else:
        res.update(status="pass" if sheets else "fail", observed="%d sheet(s)" % sheets)
    elif ext in PPTX_EXT:
      with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        slides = [n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)]
      if bad is not None:
        res["observed"] = "zip member corrupt"
      else:
        res.update(status="pass" if slides else "fail", observed="%d slide(s)" % len(slides))
    elif ext == ".pdf":
      with open(path, "rb") as f:
        head = f.read(1024)
      ok = b"%PDF-" in head
      res.update(status="pass" if ok else "fail", observed="PDF header %s" % ("found" if ok else "missing"))
    elif ext in ZIP_EXT:  # v3g.1 (from v3.1c): an archive deliverable is checked, not UNKNOWN
      with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        members = [i for i in z.infolist() if not i.is_dir() and i.file_size > 0]
      if bad is not None:
        res["observed"] = "zip member corrupt"
      else:
        res.update(status="pass" if members else "fail", observed="%d non-empty member(s)" % len(members))
    elif ext in GATE_TEXT:
      with open(path, "rb") as f:
        head = f.read(8192)
      ok = b"\x00" not in head
      res.update(status="pass" if ok else "fail", observed="%d bytes%s" % (size, "" if ok else ", binary content"))
    else:
      # Codex's rule in the design: an unchecked format is UNKNOWN, not "pass"
      res.update(status="unknown", observed="%d bytes; format %s not checked" % (size, ext or "(none)"))
  except Exception as exc:  # pylint: disable=broad-exception-caught
    res.update(status="fail", observed="does not parse: %s" % type(exc).__name__)
  return res


def cmd_gate(args):
  results = []
  for d in args.get("deliverables") or []:
    if isinstance(d, dict):
      results.append(gate_one(d.get("path") or "", d.get("format") or ""))
  return {"ok": True, "results": results}


# ---------------------------------------------------------------------------
# G2 facts: re-run, trace, quote lookup.
# ---------------------------------------------------------------------------

_NUM_PLAIN = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
NUMBER_TEXT_RE = re.compile(
    r"^\s*([-+]?(?:\d[\d,\s  ']*)?\.?\d+(?:[eE][-+]?\d+)?)\s*([A-Za-z%°/²³]{0,8})\s*$"
)
_NUM_GROUPED = re.compile(r"\d{1,3}(?:[,  ' ]\d{3})+(?:\.\d+)?")
_NUM_DECCOMMA = re.compile(r"\d+,\d+")


def num_key(raw):
  try:
    value = float(str(raw).strip())
  except (TypeError, ValueError):
    return None
  if value != value or value in (float("inf"), float("-inf")):
    return None
  if value == 0:
    return "0"
  return "%.12g" % value


def numbers_in(text):
  keys = set()
  for m in _NUM_PLAIN.finditer(text):
    token = m.group(0)
    for t in (token, token.lstrip("+-")):  # "R-5" or "3-5" must still give 5
      k = num_key(t)
      if k:
        keys.add(k)
  for m in _NUM_GROUPED.finditer(text):
    k = num_key(re.sub(r"[,  ' ]", "", m.group(0)))
    if k:
      keys.add(k)
  for m in _NUM_DECCOMMA.finditer(text):
    k = num_key(m.group(0).replace(",", "."))
    if k:
      keys.add(k)
  return keys


_QUOTE_MAP = {
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "−": "-", " ": " ", " ": " ",
    "­": "",
}


def norm(text):
  text = re.sub(r"(\w)-[ \t]*\n[ \t]*(\w)", r"\1\2", str(text))  # line-end hyphenation
  for a, b in _QUOTE_MAP.items():
    text = text.replace(a, b)
  text = text.replace("|", " ")  # table cells were joined with " | "
  return " ".join(text.split()).casefold()


class Corpus(object):
  """Lazily loaded, normalized texts of the extract dir and the deliverables."""

  def __init__(self, root, deliverables, final_message_file, workdir):
    self.root = os.path.abspath(root)
    self.extract_dir = os.path.join(self.root, "extract")
    self.workdir = workdir
    self.deliverables = [os.path.abspath(p) for p in deliverables if p]
    self.final_message_file = final_message_file
    self._raw = {}
    self._norm = {}
    self._nums = {}
    self.index = {}
    index_path = os.path.join(self.extract_dir, "INDEX.tsv")
    if os.path.isfile(index_path):
      with open(index_path, encoding="utf-8", errors="replace") as f:
        next(f, None)
        for line in f:
          cols = line.rstrip("\n").split("\t")
          if len(cols) >= 5 and cols[4]:
            self.index[os.path.abspath(cols[0])] = cols[4]

  def extract_files(self):
    found = []
    if os.path.isdir(self.extract_dir):
      for base, _, files in os.walk(self.extract_dir):
        for name in files:
          if name.endswith(".txt"):
            found.append(os.path.join(base, name))
    return sorted(found)

  def deliverable_files(self, with_final=True):
    files = list(self.deliverables)
    if with_final and self.final_message_file and os.path.isfile(self.final_message_file):
      files.append(self.final_message_file)
    return files

  def raw(self, path):
    if path not in self._raw:
      if path == self.final_message_file or path.startswith(self.extract_dir + os.sep):
        text = read_text_file(path) if os.path.isfile(path) else None
      else:
        text, _ = text_of(path) if os.path.isfile(path) else (None, "missing")
      self._raw[path] = text or ""
    return self._raw[path]

  def normed(self, path):
    if path not in self._norm:
      self._norm[path] = norm(self.raw(path))
    return self._norm[path]

  def nums(self, path):
    if path not in self._nums:
      self._nums[path] = numbers_in(self.raw(path))
    return self._nums[path]

  def resolve(self, name, kind):
    """Maps a cited file name to the text file(s) to search.

    `kind` is "source" (extract dir), "deliverable" (deliverables and the
    final message) or "any" (both). A named file that is not eligible, or
    no name at all, searches the whole eligible set.
    """
    pool = []
    if kind in ("source", "any"):
      pool += self.extract_files()
    if kind in ("deliverable", "any"):
      pool += self.deliverable_files()
    if name:
      name = str(name).strip()
      candidates = [name]
      if not name.startswith("/"):
        candidates += [os.path.join(self.workdir, name), os.path.join(self.extract_dir, name)]
      for c in candidates:
        c = os.path.abspath(c)
        for option in (c, c + ".txt", self.index.get(c, "")):
          if option and option in pool:
            return [option]
      if name in ("final_message", "final message", "summary") and kind != "source":
        return [p for p in pool if p == self.final_message_file] or pool
    return pool

  def value_found(self, value, files):
    if value is None:
      return None
    if isinstance(value, bool):
      value = "true" if value else "false"
    if isinstance(value, (int, float)):
      key = num_key(value)
      return next((f for f in files if key and key in self.nums(f)), None)
    text = str(value).strip()
    if not text:
      return None
    # A number, possibly with separators or a short unit ("250", "1,200",
    # "120 kN"), is matched as a whole number token -- never as a substring,
    # which would find "25" inside "250".
    m = NUMBER_TEXT_RE.match(text)
    if m:
      plain = re.sub(r"[\s  ']", "", m.group(1))
      keys = {num_key(plain.replace(",", ""))}
      if plain.count(",") == 1 and "." not in plain:
        keys.add(num_key(plain.replace(",", ".")))  # a decimal comma
      keys.discard(None)
      return next((f for f in files if keys & self.nums(f)), None)
    needle = norm(text)
    return next((f for f in files if needle and needle in self.normed(f)), None)

  def quote_found(self, text, files):
    needle = norm(text or "")
    if len(needle) < MIN_QUOTE_CHARS:
      return None
    return next((f for f in files if needle in self.normed(f)), None)

  def quote_files(self, text, files):
    """Every file in `files` that holds the quote (same rules as `quote_found`)."""
    needle = norm(text or "")
    if len(needle) < MIN_QUOTE_CHARS:
      return []
    return [f for f in files if needle in self.normed(f)]


def safe_id(rid):
  return re.sub(r"[^A-Za-z0-9._-]", "_", str(rid))[:120] or "_"


def _parse_result(stdout):
  for line in reversed(stdout.splitlines()):
    line = line.strip()
    if not line.startswith("{"):
      continue
    try:
      doc = json.loads(line)
    except ValueError:
      continue
    if isinstance(doc, dict) and ("status" in doc or "pass" in doc):
      return doc
  return None


def _short(value, limit=300):
  if isinstance(value, (int, float, bool)) or value is None:
    return value
  text = value if isinstance(value, str) else json.dumps(value, default=str)
  return text if len(text) <= limit else text[:limit] + "..."


def run_check(path, workdir, timeout):
  facts = {"ran": False, "exit": None, "timed_out": False, "result": None}
  if not os.path.isfile(path):
    facts["error"] = "no check script"
    return facts
  cmd = [sys.executable, path] if path.endswith(".py") else ["bash", path]
  try:
    proc = subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=max(1.0, timeout), cwd=workdir if os.path.isdir(workdir) else None,
    )
  except subprocess.TimeoutExpired:
    facts.update(ran=True, timed_out=True, error="timed out")
    return facts
  except OSError as exc:
    facts["error"] = type(exc).__name__
    return facts
  facts.update(ran=True, exit=proc.returncode)
  facts["result"] = _parse_result(proc.stdout.decode("utf-8", "replace"))
  return facts


def check_script(checks_dir, rid):
  script = os.path.join(checks_dir, safe_id(rid) + ".py")
  if not os.path.isfile(script) and os.path.isfile(os.path.join(checks_dir, safe_id(rid) + ".sh")):
    script = os.path.join(checks_dir, safe_id(rid) + ".sh")
  return script


def compute_facts(corpus, script, workdir, left):
  """Re-runs one check script and traces each input value it names."""
  facts = run_check(script, workdir, min(55.0, left))
  result = facts.get("result")
  traced = []
  inputs = result.get("inputs") if isinstance(result, dict) else None
  for inp in (inputs if isinstance(inputs, list) else [])[:20]:
    if not isinstance(inp, dict):
      traced.append({"name": _short(inp, 60), "traced": False, "where": None})
      continue
    files = corpus.resolve(inp.get("file"), "any")
    where = corpus.value_found(inp.get("value"), files)
    traced.append({
        "name": _short(inp.get("name"), 80), "value": _short(inp.get("value"), 120),
        "file": _short(inp.get("file"), 200), "traced": where is not None, "where": where,
    })
  facts["inputs"] = traced
  if isinstance(result, dict):
    facts["result"] = {k: _short(v) for k, v in result.items() if k != "inputs"}
  return facts


def cmd_verify(args):
  start = time.monotonic()
  deadline = start + float(args.get("budget_sec") or 110)
  root = os.path.abspath(args["root"])
  workdir = args.get("workdir") or "/"
  checks_dir = os.path.join(root, "checks")
  corpus = Corpus(root, args.get("deliverables") or [], args.get("final_message_file"), workdir)
  out = {}
  not_run = 0
  for item in args.get("items") or []:
    if not isinstance(item, dict) or item.get("id") is None:
      continue
    rid = str(item.get("id"))
    check = str(item.get("check") or "").strip().lower()
    facts = {}
    if check == "compute":
      left = deadline - time.monotonic()
      if left < 2:
        facts = {"ran": False, "error": "harness time budget for re-running checks used up"}
        not_run += 1
      else:
        facts = compute_facts(corpus, check_script(checks_dir, rid), workdir, left)
    elif check == "premise":
      # Design 6a.4: both quotes in the extracted sources (never the
      # deliverables: the Worker's own text is no evidence about the object),
      # and the quote about the object from a file other than the claim's.
      cq = item.get("quote_claim") if isinstance(item.get("quote_claim"), dict) else {}
      sq = item.get("quote_site") if isinstance(item.get("quote_site"), dict) else {}
      claim_file = corpus.quote_found(cq.get("text"), corpus.resolve(cq.get("file"), "source"))
      site_files = corpus.quote_files(sq.get("text"), corpus.resolve(sq.get("file"), "source"))
      other = [f for f in site_files if f != claim_file]
      facts.update(
          claim_quote_found=claim_file is not None, claim_file=claim_file,
          site_quote_found=bool(site_files), site_file=(other or site_files or [None])[0],
          site_same_file=bool(site_files) and claim_file is not None and not other,
      )
      script = check_script(checks_dir, rid)
      if os.path.isfile(script):  # a numeric premise may have its own compute check
        left = deadline - time.monotonic()
        if left < 2:
          facts["compute"] = {"ran": False, "error": "harness time budget for re-running checks used up"}
          not_run += 1
        else:
          facts["compute"] = compute_facts(corpus, script, workdir, left)
    elif check in ("cite", "present"):
      dq = item.get("deliverable_quote") if isinstance(item.get("deliverable_quote"), dict) else {}
      sq = item.get("source_quote") if isinstance(item.get("source_quote"), dict) else {}
      facts["deliverable_quote_found"] = corpus.quote_found(
          dq.get("text"), corpus.resolve(dq.get("file"), "deliverable")) is not None
      facts["source_quote_found"] = corpus.quote_found(
          sq.get("text"), corpus.resolve(sq.get("file"), "source")) is not None
      terms = item.get("absent_terms") if isinstance(item.get("absent_terms"), list) else []
      haystack = corpus.deliverable_files()
      facts["absent_terms"] = [
          {"term": _short(t, 80), "found": any(norm(t) in corpus.normed(f) for f in haystack)}
          for t in terms[:10] if isinstance(t, str) and len(norm(t)) >= 3
      ]
    else:
      facts["error"] = "unknown check type"
    out[rid] = facts
  return {"ok": True, "facts": out, "not_run": not_run, "elapsed_sec": round(time.monotonic() - start, 1)}


# ---------------------------------------------------------------------------
# Snapshot support and the model-facing converter.
# ---------------------------------------------------------------------------


def cmd_stat(args):
  res = {}
  for p in args.get("paths") or []:
    entry = {"exists": os.path.lexists(p), "is_file": os.path.isfile(p)}
    if entry["is_file"]:
      entry["size"] = os.path.getsize(p)
      h = hashlib.sha256()
      with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
          h.update(chunk)
      entry["sha256"] = h.hexdigest()
    res[p] = entry
  return {"ok": True, "stat": res}


def cmd_remove(args):
  """Removes files (a Verifier-created deliverable, a stale verdict) and,
  only below `root` (the harness's own /tmp/v3), whole directories."""
  removed = []
  for p in args.get("paths") or []:
    if os.path.isfile(p) or os.path.islink(p):
      os.remove(p)
      removed.append(p)
  root = os.path.abspath(args.get("root") or "/nonexistent") + os.sep
  for d in args.get("dirs") or []:
    full = os.path.abspath(d)
    if full.startswith(root) and os.path.isdir(full):
      shutil.rmtree(full, ignore_errors=True)
      removed.append(full)
  return {"ok": True, "removed": removed}


COMMANDS = {
    "extract": cmd_extract, "gate": cmd_gate, "verify": cmd_verify,
    "stat": cmd_stat, "remove": cmd_remove,
}


def main(argv):
  if len(argv) >= 4 and argv[1] == "totext":
    text, how = text_of(argv[2], timeout=60.0)
    if text is None:
      print(json.dumps({"ok": False, "reason": how}))
      return 1
    os.makedirs(os.path.dirname(os.path.abspath(argv[3])) or ".", exist_ok=True)
    with open(argv[3], "w", encoding="utf-8") as f:
      f.write(text)
    print(json.dumps({"ok": True, "how": how, "chars": len(text), "lines": text.count("\n") + 1}))
    return 0
  if len(argv) < 3 or argv[1] not in COMMANDS:
    print(json.dumps({"ok": False, "reason": "usage: %s <%s> <args.json> | totext <src> <dst>" % (argv[0], "|".join(sorted(COMMANDS)))}))
    return 2
  with open(argv[2], encoding="utf-8") as f:
    args = json.load(f)
  try:
    result = COMMANDS[argv[1]](args)
  except Exception as exc:  # pylint: disable=broad-exception-caught
    result = {"ok": False, "reason": "%s: %s" % (type(exc).__name__, str(exc)[:200])}
  result["nonce"] = args.get("nonce")
  out = args.get("out")
  if out:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
      json.dump(result, f, default=str)
  summary = {k: v for k, v in result.items() if k not in ("results", "facts", "stat")}
  print(json.dumps(summary, default=str))
  return 0 if result.get("ok") else 1


if __name__ == "__main__":
  sys.exit(main(sys.argv))
