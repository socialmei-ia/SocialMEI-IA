"""Prepare login-only Caddy routes from private, adapted production JSON."""

import argparse
from copy import deepcopy
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path

LOGIN = "/api/v1/auth/login"
ORIGIN = "X-Socialmei-Login-Origin"
PRIVATE_NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def locate(config, upstream, matcher):
    found = []

    def walk(value, matched=False):
        if isinstance(value, list):
            for index, item in enumerate(value):
                if isinstance(item, dict) and matched and not item.get("match"):
                    proxies = [handler for handler in item.get("handle", [])
                               if handler.get("handler") == "reverse_proxy"
                               and handler.get("upstreams") == [{"dial": upstream}]]
                    if len(proxies) == 1:
                        if proxies[0].get("trusted_proxies"):
                            raise ValueError("Unexpected pre-existing proxy trust configuration")
                        found.append((value, index))
                walk(item, matched)
        elif isinstance(value, dict):
            matched = matched or value.get("match") == [matcher]
            for item in value.values():
                walk(item, matched)

    servers = config["apps"]["http"]["servers"]
    if any(s.get("trusted_proxies") for s in servers.values()):
        raise ValueError("Unexpected pre-existing Caddy proxy trust configuration")
    walk(servers)
    if len(found) != 1:
        raise ValueError("Expected exactly one matching proxy route")
    return found[0]


def login_route(config, upstream, matcher):
    routes, index = locate(config, upstream, matcher)
    candidate = deepcopy(routes[index])
    candidate["match"] = [{"method": ["POST"], "path": [LOGIN]}]
    routes.insert(index, candidate)
    proxy = next(h for h in candidate["handle"] if h.get("handler") == "reverse_proxy")
    return candidate["match"][0], proxy.setdefault("headers", {}).setdefault("request", {})


def private_ipv4(value):
    ip = IPv4Address(value)
    if not any(ip in network for network in PRIVATE_NETWORKS):
        raise ValueError("Expected the private IPv4 of a reserved proxy interface")
    return str(ip)


def prepare(outer, inner, host, edge_peer, gateway_peer):
    edge_peer, gateway_peer = map(private_ipv4, (edge_peer, gateway_peer))
    if edge_peer == gateway_peer:
        raise ValueError("Expected two distinct proxy interfaces")
    outer, inner = deepcopy(outer), deepcopy(inner)
    match, headers = login_route(outer, "socialmei-team-gateway:80", {"host": [host]})
    headers.setdefault("set", {})[ORIGIN] = ["{http.request.remote.host}"]
    match, headers = login_route(inner, "team-api:8000", {"path": ["/api/v1/*"]})
    match["remote_ip"] = {"ranges": [edge_peer]}
    headers.setdefault("set", {})["X-Forwarded-For"] = ["{http.request.header." + ORIGIN + "}"]
    headers.setdefault("delete", []).append(ORIGIN)
    return outer, inner, {"FORWARDED_ALLOW_IPS": gateway_peer}


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outer", type=Path)
    parser.add_argument("inner", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--host", required=True)
    parser.add_argument("--edge-peer", required=True)
    parser.add_argument("--gateway-peer", required=True)
    args = parser.parse_args()
    configs = prepare(json.loads(args.outer.read_bytes()), json.loads(args.inner.read_bytes()),
                      args.host, args.edge_peer, args.gateway_peer)
    args.output.mkdir(mode=0o700)
    for name, data in zip(("outer.private.json", "inner.private.json", "api-env.private.json"), configs):
        (args.output / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("Prepared login-origin configs. Run the isolated chain check before adoption.")


if __name__ == "__main__":
    main()
