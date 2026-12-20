"""Compare modeled ICMP outcomes with an isolated Linux packet forwarding lab.

Requires Docker Desktop in Linux mode and an existing postgres:17-alpine image.
The image supplies BusyBox ip and ping. No database is started. All four
containers use dedicated bridges with IP masquerading disabled, publish no
ports, and are removed in the finally block. Docker-assigned default routes
are deleted. Only the lab routers have IP forwarding enabled.
"""

import subprocess
from contextlib import ExitStack
from uuid import uuid4

from routeproof.engine import evaluate
from routeproof.models import Failure, Topology
from routeproof.resilience import apply_failures

SEGMENTS = {
    "labs": ("10.251.10.0/28", {"pc": "10.251.10.2", "edge": "10.251.10.3"}),
    "primary": ("10.251.90.0/28", {"edge": "10.251.90.2", "core": "10.251.90.3"}),
    "backup": ("10.251.91.0/28", {"edge": "10.251.91.2", "core": "10.251.91.3"}),
    "servers": ("10.251.30.0/28", {"core": "10.251.30.2", "server": "10.251.30.3"}),
}
ROUTES = {
    "pc": [("0.0.0.0/0", "labs", "10.251.10.3", 10)],
    "edge": [
        ("10.251.30.0/28", "primary", "10.251.90.3", 10),
        ("10.251.30.0/28", "backup", "10.251.91.3", 50),
    ],
    "core": [
        ("10.251.10.0/28", "primary", "10.251.90.2", 10),
        ("10.251.10.0/28", "backup", "10.251.91.2", 50),
    ],
    "server": [("0.0.0.0/0", "servers", "10.251.30.2", 10)],
}


def topology():
    def device(name):
        return {
            "id": name,
            "label": name,
            "kind": "router" if name in {"edge", "core"} else "endpoint",
            "interfaces": [
                {"name": segment, "ip": f"{hosts[name]}/28"}
                for segment, (_, hosts) in SEGMENTS.items()
                if name in hosts
            ],
            "routes": [
                {"prefix": prefix, "port": port, "via": via, "metric": metric}
                for prefix, port, via, metric in ROUTES[name]
            ],
            "services": ["icmp"] if name == "server" else [],
        }

    return Topology.model_validate(
        {
            "devices": [device(name) for name in ROUTES],
            "links": [
                {
                    "id": segment,
                    "a": f"{next(iter(hosts))}:{segment}",
                    "b": f"{list(hosts)[1]}:{segment}",
                }
                for segment, (_, hosts) in SEGMENTS.items()
            ],
            "checks": [
                {
                    "id": "ping",
                    "label": "ICMP exchange",
                    "source": "pc",
                    "destination": "server",
                    "service": "icmp",
                    "expect": "permit",
                }
            ],
        }
    )


def docker(*args, check=True):
    return subprocess.run(
        ["docker", *args], text=True, capture_output=True, check=check, timeout=30
    )


def run_lab():
    prefix = "routeproof-kernel-" + uuid4().hex[:8] + "-"

    def name(key):
        return prefix + key

    def exec_ip(host, *args):
        return docker("exec", name(host), "ip", *args).stdout.strip()

    def route(host, verb, index):
        prefix, _, via, metric = ROUTES[host][index]
        exec_ip(host, "route", verb, prefix, "via", via, "metric", str(metric))

    def observe(title, candidate):
        prediction = evaluate(candidate)["checks"][0]
        actual = docker(
            "exec", name("pc"), "ping", "-c", "2", "-W", "1", "10.251.30.3", check=False
        )
        if actual.returncode not in (0, 1):
            raise RuntimeError(actual.stderr or actual.stdout)
        observed = actual.returncode == 0
        print(
            f"| {title} | {prediction['passed']} | {observed} | {prediction['reason']} |",
            flush=True,
        )
        if prediction["passed"] != observed:
            for host in ROUTES:
                print(f"{host}\n{exec_ip(host, 'route', 'show')}", flush=True)
            raise AssertionError(actual.stdout + actual.stderr)

    with ExitStack() as cleanup:
        for segment, (subnet, _) in SEGMENTS.items():
            docker(
                "network",
                "create",
                "--opt",
                "com.docker.network.bridge.enable_ip_masquerade=false",
                "--subnet",
                subnet,
                name(segment),
            )
            cleanup.callback(docker, "network", "rm", name(segment), check=False)
        for host in ROUTES:
            connected = [s for s, (_, hosts) in SEGMENTS.items() if host in hosts]
            first = connected[0]
            options = ["--cap-add", "NET_ADMIN"]
            if host in {"edge", "core"}:
                options += ["--sysctl", "net.ipv4.ip_forward=1"]
            docker(
                "run",
                "-d",
                "--name",
                name(host),
                "--network",
                name(first),
                "--ip",
                SEGMENTS[first][1][host],
                *options,
                "--entrypoint",
                "sh",
                "postgres:17-alpine",
                "-c",
                "sleep 600",
            )
            cleanup.callback(docker, "rm", "-f", name(host), check=False)
            for segment in connected[1:]:
                docker(
                    "network",
                    "connect",
                    "--ip",
                    SEGMENTS[segment][1][host],
                    name(segment),
                    name(host),
                )
        for host, routes in ROUTES.items():
            # Never use the daemon-managed bridge gateway as a forwarding path.
            docker("exec", name(host), "ip", "route", "del", "default", check=False)
            for index in range(len(routes)):
                route(host, "add", index)
        base = topology()
        missing = Failure(kind="route", target="core:1")
        primary = Failure(kind="link", target="primary")
        print(
            "| Scenario | Model delivered | Kernel ping delivered | Model explanation |\n|---|---|---|---|",
            flush=True,
        )
        observe("Baseline", base)
        route("core", "del", 1)
        observe("Missing backup return route", apply_failures(base, [missing]))
        route("core", "add", 1)
        # Withdraw both preferred static routes and disconnect their interfaces.
        # This explicitly reproduces RouteProof's direct-carrier withdrawal rule.
        route("edge", "del", 0)
        route("core", "del", 0)
        for host in ("edge", "core"):
            address = SEGMENTS["primary"][1][host]
            rows = exec_ip(host, "-o", "addr", "show").splitlines()
            port = next(row.split()[1] for row in rows if f" {address}/28 " in row)
            exec_ip(host, "link", "set", port, "down")
        observe("Primary outage", apply_failures(base, [primary]))
        route("core", "del", 1)
        observe(
            "Primary outage + missing return route",
            apply_failures(base, [primary, missing]),
        )
        route("core", "add", 1)
        observe("Restored backup return route", apply_failures(base, [primary]))


if __name__ == "__main__":
    run_lab()
