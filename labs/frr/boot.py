"""Runs only in the lab image, after Docker or Containerlab has wired the ports."""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path


def run(*command):
    subprocess.run(command, check=True, timeout=10)


def main():
    if not Path("/.dockerenv").exists():
        raise RuntimeError("Start through the isolated Docker lab.")
    if len(sys.argv) == 2:
        folder = Path(sys.argv[1])
        plan = json.loads((folder / "interfaces.json").read_text())
        config = "" if "gateway" in plan else (folder / "frr.conf").read_text()
    else:
        plan, config = json.load(sys.stdin)

    names = set(plan["ports"])
    if {name for _, name in socket.if_nameindex()} != names | {"lo"}:
        raise RuntimeError(
            "Unexpected devices. Use a network namespace with only the lab interfaces."
        )
    for interface, addr in plan["ports"].items():
        run("ip", "-4", "addr", "flush", "dev", interface)
        run("ip", "link", "set", interface, "up")
        run("ip", "addr", "add", addr, "dev", interface)
    if subprocess.check_output(["ip", "-4", "route", "show", "default"]):
        raise RuntimeError("Unexpected default route")
    if plan.get("gateway"):
        run("ip", "route", "add", "default", "via", plan["gateway"])
        return

    protocol = plan["protocol"]
    daemon = {"ospf": "ospfd", "bgp": "bgpd"}[protocol]
    run("install", "-d", "-o", "frr", "-g", "frr", "/run/frr")
    for name in ("zebra", daemon):
        run("/usr/lib/frr/" + name, "-d", "-A", "127.0.0.1")
        for _ in range(100):
            if Path("/run/frr/" + name + ".vty").is_socket():
                break
            time.sleep(0.05)
        else:
            raise RuntimeError(f"{name} failed to start")
    path = Path("/etc/frr/frr.conf")
    path.write_text(config)
    run("vtysh", "-f", str(path))


if __name__ == "__main__":
    main()
