"""Run the exported diamond on dedicated Docker bridges in a local Linux engine."""

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from uuid import uuid4

from .export import IMAGE, INTERFACES, PORTS, ROUTERS, WIRES, generate


def docker(*args, stdin=None, check=True):
    p = subprocess.run(
        ["docker", *args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    if check and p.returncode:
        raise RuntimeError(f"Docker {args[0]} failed: {p.stdout} {p.stderr}")
    return p.stdout.strip()


def parallel(function, names):
    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        return dict(zip(names, pool.map(function, names), strict=True))


class Lab:
    def __init__(self, topology, protocol):
        self.prefix = "rp-" + protocol + "-" + uuid4().hex[:8] + "-"
        self.plans = generate(topology, protocol)
        self.protocol = protocol

    def run(self, node, *args, check=True):
        return docker("exec", self.prefix + node, *args, check=check)

    def cli(self, node, *commands):
        args = [arg for cmd in commands for arg in ("-c", cmd)]
        return self.run(node, "vtysh", *args)

    def start(self, node):
        name = self.prefix + node
        flags = ["--cap-add", "NET_ADMIN"]
        if node in ROUTERS:
            flags += ["--cap-add", "SYS_ADMIN", "--sysctl", "net.ipv4.ip_forward=1"]
        else:
            flags += ["--sysctl", "net.ipv4.ip_forward=0"]
        for label, pair in WIRES.items():
            for endpoint in pair:
                if endpoint.split(":")[0] == node:
                    network = self.prefix + label.lower()
                    flags.extend(
                        [
                            "--network",
                            f"name={network},driver-opt=com.docker.network.endpoint.ifname={INTERFACES[endpoint]}",
                        ]
                    )
        docker(
            "run",
            "-d",
            "--name",
            name,
            "--hostname",
            node,
            *flags,
            IMAGE,
            "sleep",
            "900",
        )
        docker(
            "exec",
            "-i",
            name,
            "python3",
            "/opt/boot.py",
            stdin=json.dumps(self.plans[node]),
        )

    def set_link(self, state):
        def apply(endpoint):
            self.run(
                endpoint.split(":")[0], "ip", "link", "set", INTERFACES[endpoint], state
            )

        parallel(apply, WIRES["North-1"])

    def preference(self, value):
        north = self.plans["r2"][0]["ports"][INTERFACES["r2:west"]].split("/")[0]
        return self.cli(
            "r1",
            "configure terminal",
            "route-map NORTH permit 10",
            f"set local-preference {value}",
            "end",
            f"clear bgp ipv4 unicast {north} soft in",
        )

    def cleanup(self):
        # Only the six exact container names from this run are candidates.
        known = set(
            docker(
                "ps", "-a", "--filter", f"name={self.prefix}", "--format", "{{.Names}}"
            ).splitlines()
        )
        ours = sorted(known & {self.prefix + node for node in PORTS})
        if ours:
            docker("rm", "-f", *ours)

    @contextmanager
    def active(self):
        context = docker("context", "inspect", "-f", "{{.Endpoints.docker.Host}}")
        if not os.environ.get("DOCKER_HOST", context).startswith(
            ("unix://", "npipe://")
        ):
            raise RuntimeError("A local Docker engine is required")
        docker("image", "inspect", IMAGE, "-f", "{{.Id}}")
        print("Lab prefix", self.prefix, flush=True)
        with ExitStack() as stack:
            for label in WIRES:
                name = self.prefix + label.lower()
                docker(
                    "network",
                    "create",
                    "--opt",
                    "com.docker.network.bridge.enable_ip_masquerade=false",
                    name,
                )
                stack.callback(docker, "network", "rm", name)
            stack.callback(self.cleanup)
            parallel(self.start, list(PORTS))
            yield self
