"""A small MCP server with four safe, read-only tools.

Guardrails: file tools can only read inside one root folder (MCP_FILES_ROOT), nothing is written
or executed, and every tool returns plain data or a clear error.
"""
import csv
import math
import os
import re
from datetime import date, timedelta
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("toolbox")

MAX_CSV_ROWS = 100_000
MAGIC = [
    (b"%PDF", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpg"),
    (b"GIF8", "gif"),
    (b"PK\x03\x04", "zip"),  # also docx, xlsx, pptx
]
ZIP_FAMILY = {"zip", "docx", "xlsx", "pptx"}


def files_root():
    return Path(os.environ.get("MCP_FILES_ROOT", Path(__file__).parent / "sample_files")).resolve()


def safe_path(name):
    """Resolve name inside the root; refuse anything that escapes it (../, absolute paths, symlinks)."""
    root = files_root()
    p = (root / name).resolve()
    if root != p and root not in p.parents:
        raise ValueError("Path is outside the allowed folder")
    if not p.is_file():
        raise ValueError(f"File not found: {name}")
    return p


def detect_format(head):
    for sig, kind in MAGIC:
        if head.startswith(sig):
            return kind
    return "unknown"


@mcp.tool()
def check_file_format(filename: str) -> dict:
    """Compare a file's extension with its real content type (first bytes). Catches renamed or mislabeled files."""
    p = safe_path(filename)
    with p.open("rb") as fh:
        detected = detect_format(fh.read(16))
    ext = p.suffix.lower().lstrip(".")
    if detected == "zip":
        matches = ext in ZIP_FAMILY
    elif detected == "unknown":
        matches = None  # cannot tell (plain text, csv, etc.)
    else:
        matches = ext == detected or (detected == "jpg" and ext == "jpeg")
    return {"filename": filename, "extension": ext, "detected": detected, "matches": matches}


@mcp.tool()
def summarize_csv(filename: str) -> dict:
    """Row count, column names, empty-cell counts, and min/max/mean for numeric columns of a CSV file."""
    p = safe_path(filename)
    with p.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        cols = reader.fieldnames or []
        empty = {c: 0 for c in cols}
        nums = {c: [] for c in cols}
        bad = set()
        rows = 0
        for row in reader:
            rows += 1
            if rows > MAX_CSV_ROWS:
                raise ValueError(f"File has more than {MAX_CSV_ROWS} rows")
            for c in cols:
                v = (row.get(c) or "").strip()
                if not v:
                    empty[c] += 1
                    continue
                try:
                    x = float(v.replace(",", ""))
                except ValueError:
                    x = math.nan
                if math.isfinite(x):
                    nums[c].append(x)
                else:
                    bad.add(c)
    numeric = {c: {"min": min(v), "max": max(v), "mean": round(sum(v) / len(v), 4)}
               for c, v in nums.items() if v and c not in bad}
    return {"rows": rows, "columns": cols, "empty_cells": empty, "numeric_columns": numeric}


PATTERNS = {
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "phone": re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)"),
}


@mcp.tool()
def redact_pii(text: str) -> dict:
    """Mask emails, US phone numbers and SSNs in text. Returns the redacted text and a count per type."""
    counts = {}
    for name in ("ssn", "email", "phone"):  # ssn first so it is not read as a phone number
        text, n = PATTERNS[name].subn(f"[{name.upper()}]", text)
        counts[name] = n
    return {"text": text, "redacted": counts}


def parse_day(s):
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise ValueError(f"Not a YYYY-MM-DD date: {s!r}")


@mcp.tool()
def business_days(start: str, end: str) -> dict:
    """Count weekdays (Mon-Fri) from start up to but not including end, and calendar days. Dates are YYYY-MM-DD.
    Holidays are not considered."""
    a, b = parse_day(start), parse_day(end)
    if b < a:
        raise ValueError("end is before start")
    weekdays = sum(1 for i in range((b - a).days) if (a + timedelta(days=i)).weekday() < 5)
    return {"calendar_days": (b - a).days, "business_days": weekdays}


if __name__ == "__main__":
    mcp.run()
