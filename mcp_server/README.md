# Jurisdiction Rules MCP Server

This is a standalone Model Context Protocol (MCP) server that exposes tool APIs for querying legal repair notice periods and escalation paths based on geographical jurisdiction and issue type.

## Exposed Tools

1. `get_notice_period(jurisdiction, issue_type)`: Returns the integer number of days a landlord has to repair an issue, along with statute details.
2. `get_escalation_path(jurisdiction, issue_type)`: Returns details of the escalation actions (e.g. rent withholding, code enforcement complaint) allowed under law.

## Architecture

This server is run as a stdio subprocess spawned by the RepairClock FastAPI backend (using python `mcp` client SDK). It connects to the SQLite database or falls back to a built-in high-fidelity rule dictionary if the database is not yet initialized.

## Local Development & Test Execution

Run the server standalone via stdio:
```bash
python server.py
```
