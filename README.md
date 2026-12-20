# MCP Toolbox Server

A small [Model Context Protocol](https://modelcontextprotocol.io) server in Python with four safe, read-only tools, plus tests that run the real server through an MCP client.

## Tools
| Tool | What it does |
|---|---|
| `check_file_format` | Compares a file's extension with its real type (first bytes). Catches a PNG renamed to `.pdf`. |
| `summarize_csv` | Row count, columns, empty-cell counts, and min/max/mean for numeric columns. |
| `redact_pii` | Masks emails, US phone numbers and SSNs in text and reports counts. |
| `business_days` | Weekdays and calendar days between two dates (holidays not considered). |

## Guardrails
- **Read-only.** Nothing is written, deleted or executed.
- **Folder sandbox.** File tools only read inside `MCP_FILES_ROOT` (default `sample_files/`). `../` paths, absolute paths and symlinks that escape the folder are refused, and this is tested.
- **Clear errors.** Bad input raises an error the client can show, not a crash or silent wrong answer.
- **Bounded work.** CSV files over 100,000 rows are rejected.

## Run
```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest                # unit tests + an end-to-end test over stdio
```

## Use it from Claude Code
```
claude mcp add toolbox -- python C:\path\to\mcp-toolbox-server\server.py
```
Set `MCP_FILES_ROOT` to the folder the file tools may read. Then ask Claude to "check whether invoice.pdf is really a PDF" or "summarize orders.csv."

## Notes
- Pinned to `mcp<2` (the 1.x `FastMCP` API). MCP SDK 2.x renamed the server class.
- Sample files in `sample_files/` are fictional. `invoice.pdf` is deliberately a PNG with a `.pdf` name.
