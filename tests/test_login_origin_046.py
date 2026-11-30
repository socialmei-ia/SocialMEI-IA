import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest
from uuid import uuid4


spec = importlib.util.spec_from_file_location(
    "login_origin", Path(__file__).parents[1] / "tools" / "prepare-login-origin-046.py")
origin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(origin)


def fixture(match, dial):
    leaf = {"handle": [{"handler": "reverse_proxy", "upstreams": [{"dial": dial}]}]}
    site = {"match": [match], "handle": [{"handler": "subroute", "routes": [leaf]}]}
    return {"admin": {"disabled": True}, "apps": {"http": {"servers": {
        "fixture": {"listen": [":80"], "routes": [site]},
    }}}}


def configs(edge="10.253.230.10", gateway="10.253.231.20"):
    return origin.prepare(
        fixture({"host": ["localhost"]}, "socialmei-team-gateway:80"),
        fixture({"path": ["/api/v1/*"]}, "team-api:8000"),
        "localhost", edge, gateway)


class LoginOrigin(unittest.TestCase):
    def test_exact_private_hops_and_login_match_only(self):
        outer, inner, env = configs()
        self.assertEqual(env, {"FORWARDED_ALLOW_IPS": "10.253.231.20"})
        for result in (outer, inner):
            routes = result["apps"]["http"]["servers"]["fixture"]["routes"][0]["handle"][0]["routes"]
            self.assertEqual(len(routes), 2)
            self.assertEqual(routes[0]["match"][0]["path"], [origin.LOGIN])
            self.assertEqual(routes[0]["match"][0]["method"], ["POST"])
            self.assertNotIn("headers", routes[1]["handle"][0])
        self.assertIn('10.253.230.10', json.dumps(inner))
        with self.assertRaises(ValueError):
            configs("10.253.230.0/24")
        with self.assertRaises(ValueError):
            configs("8.8.8.8")

    @unittest.skipUnless(os.environ.get("SOCIALMEI_TEST_PROXY_DOCKER") == "1", "isolated Docker gate")
    def test_isolated_caddy_and_uvicorn_chain(self):
        prefix = "smei-proxy-test-" + uuid4().hex[:8]
        nets = [prefix + suffix for suffix in ("-web", "-api")]
        containers = []
        api_image = os.environ["SOCIALMEI_PROXY_TEST_API_IMAGE"]
        caddy_image = os.environ.get("SOCIALMEI_PROXY_TEST_CADDY_IMAGE", "caddy:2-alpine")

        def cmd(*args):
            completed = subprocess.run(["docker", *args], check=True, capture_output=True,
                                       timeout=30, text=True)
            return completed.stdout

        def service(name, ip, network, image, entrypoint, arg, alias=None):
            name = f"{prefix}-{name}"
            args = ["--network-alias", alias] if alias else []
            cmd("create", "--pull", "never", "--name", name, "--network", network,
                "--ip", ip, *args, "--entrypoint", entrypoint, image, "-c", arg)
            containers.append(name)
            return name

        def caddy(config):
            return "printf '%s' '" + json.dumps(config) + "' >/tmp/site.json && caddy run --config /tmp/site.json"

        api = """import json, uvicorn
async def app(scope, receive, send):
    await receive()
    payload = json.dumps([scope['client'][0], any(k == b'x-socialmei-login-origin' for k, v in scope['headers'])]).encode()
    await send({'type':'http.response.start','status':200,'headers':[]})
    await send({'type':'http.response.body','body':payload})
uvicorn.run(app, host='0.0.0.0', port=8000, lifespan='off', proxy_headers=True, forwarded_allow_ips='10.253.231.20')
"""
        created_networks = []
        try:
            for name, subnet in zip(nets, ("10.253.230.0/24", "10.253.231.0/24")):
                cmd("network", "create", "--internal", "--subnet", subnet, name)
                created_networks.append(name)
            outer, inner, _ = configs()
            backend = service("backend", "10.253.231.30", nets[1], api_image, "python", api, "team-api")
            gateway = service("gateway", "10.253.230.20", nets[0], caddy_image, "sh", caddy(inner), "socialmei-team-gateway")
            cmd("network", "connect", "--ip", "10.253.231.20", nets[1], gateway)
            edge = service("edge", "10.253.230.10", nets[0], caddy_image, "sh", caddy(outer))
            for name in (backend, gateway, edge):
                cmd("start", name)
            probe = """for attempt in 1 2 3 4 5; do
                wget -qO- --header 'Host: localhost' --header 'X-Forwarded-For: 198.51.100.4' --header 'X-Socialmei-Login-Origin: 198.51.100.5' --post-data x http://10.253.230.10/api/v1/auth/login && exit 0
                sleep 1
            done
            exit 1"""
            web = ["run", "--rm", "--pull", "never", "--network", nets[0], "--ip", "10.253.230.40",
                   "--entrypoint", "sh", caddy_image, "-c"]
            self.assertEqual(json.loads(cmd(*web, probe)), ["10.253.230.40", False])
            direct = probe.replace("10.253.230.10", "10.253.230.20")
            self.assertEqual(json.loads(cmd(*web, direct))[0], "10.253.230.40")
            bypass = probe.replace("10.253.230.10", "10.253.231.30:8000")
            self.assertEqual(json.loads(cmd("run", "--rm", "--pull", "never", "--network", nets[1],
                "--ip", "10.253.231.40", "--entrypoint", "sh", caddy_image, "-c", bypass))[0], "10.253.231.40")
        finally:
            for name in reversed(containers):
                subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20)
            for name in reversed(created_networks):
                subprocess.run(["docker", "network", "rm", name], capture_output=True, timeout=20)
