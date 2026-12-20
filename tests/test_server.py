import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server  # noqa: E402


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_FILES_ROOT", str(tmp_path))
    (tmp_path / "orders.csv").write_text("id,amount,note\n1,10.5,a\n2,20,\n3,\"1,000\",c\n", encoding="utf-8")
    (tmp_path / "fake.pdf").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    (tmp_path / "real.pdf").write_bytes(b"%PDF-1.7\n")
    (tmp_path / "doc.docx").write_bytes(b"PK\x03\x04" + b"0" * 20)
    (tmp_path / "notes.txt").write_text("hello")
    (tmp_path.parent / "secret.txt").write_text("outside")
    return tmp_path


def test_format_mismatch_is_caught():
    r = server.check_file_format("fake.pdf")
    assert r["detected"] == "png" and r["matches"] is False


def test_format_matches_and_unknown():
    assert server.check_file_format("real.pdf")["matches"] is True
    assert server.check_file_format("doc.docx")["matches"] is True
    assert server.check_file_format("notes.txt")["matches"] is None


def test_path_traversal_blocked():
    for bad in ("../secret.txt", "..\\secret.txt", str(Path(os.environ["MCP_FILES_ROOT"]).parent / "secret.txt")):
        with pytest.raises(ValueError):
            server.check_file_format(bad)


def test_missing_file():
    with pytest.raises(ValueError):
        server.summarize_csv("nope.csv")


def test_csv_summary():
    r = server.summarize_csv("orders.csv")
    assert r["rows"] == 3 and r["columns"] == ["id", "amount", "note"]
    assert r["empty_cells"]["note"] == 1
    assert r["numeric_columns"]["amount"] == {"min": 10.5, "max": 1000.0, "mean": 343.5}
    assert "note" not in r["numeric_columns"]


def test_redaction():
    r = server.redact_pii("Mail a.b@example.com, call (865) 555-0100 or 865-555-0111, SSN 123-45-6789.")
    assert "@" not in r["text"] and "6789" not in r["text"] and "0100" not in r["text"]
    assert r["redacted"] == {"ssn": 1, "email": 1, "phone": 2}


def test_business_days():
    assert server.business_days("2025-06-02", "2025-06-09") == {"calendar_days": 7, "business_days": 5}
    with pytest.raises(ValueError):
        server.business_days("2025-06-09", "2025-06-02")
    with pytest.raises(ValueError):
        server.business_days("June 2", "2025-06-09")


def test_end_to_end_over_stdio():
    """Start the real server as a subprocess and call it through an MCP client."""
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")],
                                   env={**os.environ})

    async def run():
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as session:
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                res = await session.call_tool("business_days", {"start": "2025-06-02", "end": "2025-06-09"})
                bad = await session.call_tool("check_file_format", {"filename": "../secret.txt"})
                return names, res, bad

    names, res, bad = asyncio.run(run())
    assert names == {"check_file_format", "summarize_csv", "redact_pii", "business_days"}
    assert json.loads(res.content[0].text)["business_days"] == 5
    assert bad.isError is True


def test_csv_nan_and_inf_are_not_numeric(sandbox):
    (sandbox / "bad.csv").write_text("a,b\n1,nan\n2,inf\n3,5\n", encoding="utf-8")
    r = server.summarize_csv("bad.csv")
    assert "b" not in r["numeric_columns"] and "a" in r["numeric_columns"]
