"""A read-only Kubernetes MCP server for incident investigation.

Every tool is bounded: namespaces come from an allowlist, results are capped,
and long messages and logs are truncated. Nothing here can change the cluster;
the RBAC in deploy/rbac.yaml only grants get/list/watch.
"""

import os

from kubernetes import client, config
from mcp.server.fastmcp import FastMCP

ALLOWED_NAMESPACES = {
    ns.strip() for ns in os.environ.get("ALLOWED_NAMESPACES", "default").split(",") if ns.strip()
}
MAX_ITEMS = 50
MAX_LOG_LINES = 200
MAX_TEXT = 300

mcp = FastMCP("ops-readonly")

try:
    config.load_incluster_config()
except config.ConfigException:
    config.load_kube_config()
core = client.CoreV1Api()


def _check_namespace(namespace: str) -> None:
    if namespace not in ALLOWED_NAMESPACES:
        allowed = ", ".join(sorted(ALLOWED_NAMESPACES))
        raise ValueError(f"namespace not allowed: {namespace} (allowed: {allowed})")


def _clamp(value: int, upper: int) -> int:
    return max(1, min(value, upper))


@mcp.tool()
def list_namespaces() -> list[str]:
    """Return the namespaces this server may read. Call this first if unsure."""
    return sorted(ALLOWED_NAMESPACES)


@mcp.tool()
def warning_events(namespace: str, limit: int = 20) -> list[dict]:
    """Return the most recent Warning events in one namespace, newest first.

    Use this first when an alert names a namespace. Read-only.
    """
    _check_namespace(namespace)
    events = core.list_namespaced_event(namespace, field_selector="type=Warning")
    items = sorted(
        events.items,
        key=lambda e: e.last_timestamp or e.event_time or e.metadata.creation_timestamp,
        reverse=True,
    )
    return [
        {
            "object": f"{e.involved_object.kind}/{e.involved_object.name}",
            "reason": e.reason,
            "message": (e.message or "")[:MAX_TEXT],
            "count": e.count,
        }
        for e in items[: _clamp(limit, MAX_ITEMS)]
    ]


@mcp.tool()
def unhealthy_pods(namespace: str) -> list[dict]:
    """Return pods that are not Running/Succeeded or have restarting containers. Read-only."""
    _check_namespace(namespace)
    result = []
    for pod in core.list_namespaced_pod(namespace).items:
        statuses = pod.status.container_statuses or []
        restarts = sum(s.restart_count for s in statuses)
        waiting = [s.state.waiting.reason for s in statuses if s.state and s.state.waiting]
        if pod.status.phase not in ("Running", "Succeeded") or restarts or waiting:
            result.append(
                {
                    "pod": pod.metadata.name,
                    "phase": pod.status.phase,
                    "restarts": restarts,
                    "waiting": waiting,
                    "node": pod.spec.node_name,
                }
            )
    return result[:MAX_ITEMS]


@mcp.tool()
def recent_logs(namespace: str, pod: str, container: str | None = None, lines: int = 100) -> str:
    """Return the last lines of one container's log (capped at 200 lines). Read-only."""
    _check_namespace(namespace)
    return core.read_namespaced_pod_log(
        pod,
        namespace,
        container=container,
        tail_lines=_clamp(lines, MAX_LOG_LINES),
        timestamps=True,
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
