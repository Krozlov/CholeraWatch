"""Pick a private /24 address range for the CholeraWatch Docker network.

The NGW server is shared, so a fixed range can clash with another project's Docker
network ("Pool overlaps with other one on this address space"). This prints
"<subnet> <gateway>" for the first candidate range that overlaps no Docker network
and no route on this machine. Used by scripts/ngw_server.sh docker-up.

    python3 scripts/docker_net.py            # -> 172.31.250.0/24 172.31.250.1
"""
from __future__ import annotations

import ipaddress
import re
import subprocess
import sys


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, check=False).stdout
    except FileNotFoundError:
        return ""


def used_networks() -> list[ipaddress.IPv4Network]:
    """Subnets of every Docker network plus every IPv4 route on this machine."""
    found: list[str] = []
    ids = _run(["docker", "network", "ls", "-q"]).split()
    if ids:
        out = _run(["docker", "network", "inspect", *ids,
                    "--format", "{{range .IPAM.Config}}{{.Subnet}} {{end}}"])
        found += out.split()
    found += re.findall(r"^(\d+\.\d+\.\d+\.\d+/\d+)", _run(["ip", "-4", "route"]), re.M)
    nets = []
    for s in found:
        try:
            net = ipaddress.ip_network(s, strict=False)
        except ValueError:
            continue
        if net.version == 4 and net.prefixlen > 0:  # skip IPv6 and the default route
            nets.append(net)
    return nets


def candidates():
    yield ipaddress.ip_network("172.31.250.0/24")
    for third in range(200, 256):
        yield ipaddress.ip_network(f"10.213.{third}.0/24")
    for third in range(200, 256):
        yield ipaddress.ip_network(f"192.168.{third}.0/24")


def pick(used: list[ipaddress.IPv4Network]) -> ipaddress.IPv4Network | None:
    for cand in candidates():
        if not any(cand.overlaps(u) for u in used):
            return cand
    return None


def main() -> int:
    net = pick(used_networks())
    if net is None:
        print("No free private /24 found; set CW_SUBNET and CW_GATEWAY by hand.", file=sys.stderr)
        return 1
    print(net, next(net.hosts()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
