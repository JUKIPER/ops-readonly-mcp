# ops-readonly-mcp

A small, read-only [MCP](https://modelcontextprotocol.io) server that lets an AI agent investigate Kubernetes incidents without being able to change anything.

It goes with the JUKIPER posts [MCP for Operations: Giving Agents Safe Tools](https://jukiper.com/blog/mcp-for-operations/) and [Building an AI SRE: Read-Only Investigations Under Guardrails](https://jukiper.com/blog/ai-sre-read-only-investigations/).

## Tools

| Tool | What it returns |
| --- | --- |
| `list_namespaces` | The namespaces the server may read |
| `warning_events` | Recent Warning events in one namespace, newest first |
| `unhealthy_pods` | Pods that are not healthy or have restarting containers |
| `recent_logs` | The last lines of one container's log (max 200) |

Every tool is bounded: namespaces come from an allowlist, results are capped and long text is truncated.

## Run it locally

```bash
uv venv && uv pip install -e .
ALLOWED_NAMESPACES=default,payments python server.py
```

Locally it uses your current kubeconfig context; in a cluster it uses its service account.

Add it to an MCP client (for example Claude Desktop or Claude Code):

```json
{
  "mcpServers": {
    "ops-readonly": {
      "command": "python",
      "args": ["/path/to/ops-readonly-mcp/server.py"],
      "env": { "ALLOWED_NAMESPACES": "default,payments" }
    }
  }
}
```

## Guardrails

- **RBAC is the real boundary.** `deploy/rbac.yaml` grants only `get`, `list` and `watch` on pods, logs and events, bound per namespace.
- **The allowlist is a second check**, so a bad prompt cannot ask for a namespace the agent should not see.
- **Output is capped** so a noisy namespace cannot flood the model's context.
- Logs can contain secrets. Keep log access to namespaces where that risk is understood.

## License

MIT
