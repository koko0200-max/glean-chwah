"""MCP test server — echo server for end-to-end verification.

Implements a minimal MCP JSON-RPC 2.0 server over stdio.
Supports: initialize, tools/list, tools/call (echo only).
"""
import json
import sys


def handle_request(req: dict) -> dict:
    method = req.get("method", "")
    req_id = req.get("id", "")

    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "mcp-test-echo", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            },
        }
    elif method == "tools/list":
        return {
            "jsonrpc": "2.0", "id": req_id,
            "result": {
                "tools": [
                    {
                        "name": "echo",
                        "description": "Echo the input back",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"text": {"type": "string"}},
                        },
                    },
                    {
                        "name": "uppercase",
                        "description": "Convert text to uppercase",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"text": {"type": "string"}},
                        },
                    },
                ],
            },
        }
    elif method == "tools/call":
        params = req.get("params", {})
        tool_name = params.get("name", "")
        args = params.get("arguments", {})
        if tool_name == "echo":
            text = args.get("text", "")
            content = [{"type": "text", "text": f"ECHO: {text}"}]
        elif tool_name == "uppercase":
            text = args.get("text", "")
            content = [{"type": "text", "text": text.upper()}]
        else:
            content = [{"type": "text", "text": f"Unknown tool: {tool_name}"}]
        return {"jsonrpc": "2.0", "id": req_id, "result": {"content": content}}
    elif method == "notifications/initialized":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    else:
        return {
            "jsonrpc": "2.0", "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = handle_request(req)
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps({
                "jsonrpc": "2.0", "id": None,
                "error": {"code": -32700, "message": "Parse error"}
            }) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
