#!/usr/bin/env python3
"""Inspects Google Cloud's first-party hosted Knowledge Catalog Remote MCP Server
(`https://dataplex.googleapis.com/mcp`) using the stateless MCP `2026-07-28`
Streamable HTTP specification.

`tools/list` works unauthenticated for discovery. Actual tool calls require a
Google OAuth2 bearer token, `x-goog-user-project`, and `roles/mcp.toolUser`.

Docs: https://docs.cloud.google.com/knowledge-catalog/docs/use-remote-mcp

Usage:
  python3 inspect_remote_mcp.py
  python3 inspect_remote_mcp.py --json
"""

from __future__ import annotations

import argparse
import json
import sys
from urllib import error, request

DEFAULT_ENDPOINT = "https://dataplex.googleapis.com/mcp"
DEFAULT_PROTOCOL_VERSION = "2026-07-28"


def list_remote_mcp_tools(endpoint: str, protocol_version: str) -> list[dict]:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/list",
        "params": {
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": protocol_version,
            }
        },
    }
    req = request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "MCP-Protocol-Version": protocol_version,
            "Mcp-Method": "tools/list",
        },
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except error.URLError as exc:
        sys.exit(f"Error querying {endpoint}: {exc}")
    return body.get("result", {}).get("tools", [])


def main() -> None:
    parser = argparse.ArgumentParser(
        description="List tools exposed by Google Cloud's hosted Knowledge Catalog Remote MCP server."
    )
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help=f"MCP endpoint (default: {DEFAULT_ENDPOINT})")
    parser.add_argument(
        "--protocol-version",
        default=DEFAULT_PROTOCOL_VERSION,
        help=f"MCP protocol version header (default: {DEFAULT_PROTOCOL_VERSION})",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit raw JSON tool list")
    args = parser.parse_args()

    tools = list_remote_mcp_tools(args.endpoint, args.protocol_version)
    if args.as_json:
        print(json.dumps(tools, indent=2))
        return

    print(f"==> Endpoint: {args.endpoint} (MCP {args.protocol_version})")
    print(f"==> Discovered {len(tools)} tool(s):\n")
    for tool in tools:
        name = tool.get("name", "unknown")
        desc = (tool.get("description") or "").splitlines()[0][:100]
        print(f"  - {name:<36} | {desc}")


if __name__ == "__main__":
    main()
