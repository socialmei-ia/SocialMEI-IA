"""Publish only the session modules atop the effective schema 046 API image."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import runpy
import time

gateway = runpy.run_path(str(Path(__file__).with_name("publish-premium-v7911.py")))
API, run, inspect, wiring, require, digest, read, write, compose, public, database_ready = (
    gateway[name] for name in ("API", "run", "inspect", "wiring", "require", "digest",
                               "read", "write", "compose", "public", "database_ready")
)
SERVICE = "team-api"
BASE = "sha256:7a7c28818bf671af7d91de8fa00a200614abe649bd1e8cd1f49bb9e1dfc0be77"
SOURCE_BEFORE = {
    "account_auth.py": "9023881fa52bb0cb1f8a1a4409e475608954152ca8c74502a55939014e9bbc66",
    "report_collaboration.py": "ee81c3799545300f5eedb798c45bd1df60087d964e06f3985140c06fdb0c5cfc",
}


def other_containers():
    return sorted(row for row in run("docker", "ps", "-a", "--no-trunc", "--format",
                                     "{{.Names}} {{.ID}}").decode().splitlines()
                  if row.split()[0] != API)


def api_wiring():
    result = wiring(inspect(API))
    result["config"]["Env"] = sorted(result["config"]["Env"])
    return result


def runtime_source():
    return {name: digest(run("docker", "exec", API, "cat", "/app/" + name))
            for name in SOURCE_BEFORE}


def health():
    database_ready()
    public("/api/v1/auth/session")


def verify_schema():
    expected = "046_inbox_pin_and_snooze.sql"
    code = (
        "from database import connect\n"
        "with connect() as conn:\n"
        " conn.execute('SET TRANSACTION READ ONLY')\n"
        " conn.execute(\"SET LOCAL statement_timeout='4s'\")\n"
        " print(conn.execute('SELECT version FROM socialmei.schema_migrations "
        "ORDER BY version DESC LIMIT 1').fetchone()[0])\n"
    )
    require(run("docker", "exec", API, "python", "-c", code).decode().strip() == expected,
            "Production ledger differs from 046")


def freeze(folder, source_hash):
    manifest = folder / "sources.json"
    require(digest(manifest.read_bytes()) == source_hash, "Candidate manifest hash mismatch")
    sources = read(manifest)
    require(sources.keys() == SOURCE_BEFORE.keys()
            and all(digest((folder / name).read_bytes()) == expected for name, expected in sources.items()),
            "Candidate source hash mismatch")
    old = inspect(API)
    before = api_wiring()
    require(before["image"] == BASE and runtime_source() == SOURCE_BEFORE, "API baseline changed")
    require(not any("/app/" + name == mount[2] or ("/app/" + name).startswith(mount[2].rstrip("/") + "/")
                    for mount in before["mounts"] for name in sources), "Active mount shadows a session module")
    verify_schema()
    health()
    others = other_containers()
    labels = old["Config"]["Labels"]
    current = Path(labels["com.docker.compose.project.config_files"])
    require(current.is_absolute() and current.is_file() and "," not in str(current),
            "Expected one existing production composition")
    require(labels["com.docker.compose.project"] == "socialmei-team", "Wrong compose project")
    frozen = json.loads(compose(current, "config", "--format", "json"))
    require(SERVICE in frozen["services"], "Missing API service")
    write(folder / "api.inspect.private.json", old)
    suffix = folder.name.rsplit(".", 1)[-1].lower()
    rollback_tag = "socialmei-login-p0:rollback-" + suffix
    candidate_tag = "socialmei-login-p0:candidate-" + suffix
    run("docker", "tag", BASE, rollback_tag)
    (folder / "Dockerfile").write_text(
        f"FROM {rollback_tag}\nCOPY account_auth.py report_collaboration.py /app/\n", encoding="ascii",
    )
    (folder / ".dockerignore").write_text("*\n!account_auth.py\n!report_collaboration.py\n!Dockerfile\n", encoding="ascii")
    run("docker", "build", "--pull=false", "--network=none", "-t", candidate_tag, str(folder))
    base_image, new_image = (json.loads(run("docker", "image", "inspect", tag))[0]
                             for tag in (rollback_tag, candidate_tag))
    require(base_image["Id"] == BASE and new_image["RootFS"]["Layers"][:-1] == base_image["RootFS"]["Layers"],
            "Candidate must add one layer to the original image")
    require(all(new_image["Config"][key] == base_image["Config"][key]
                for key in ("Entrypoint", "Cmd", "Env", "User", "WorkingDir", "Healthcheck")
                if key in base_image["Config"]), "Image runtime config changed")
    for tag, expected_sources in ((rollback_tag, SOURCE_BEFORE), (candidate_tag, sources)):
        for name, expected in expected_sources.items():
            result = run("docker", "run", "--rm", "--pull", "never", "--network", "none",
                         "--memory", "128m", "--entrypoint", "python", tag, "-c",
                         "import ast,hashlib,sys; from pathlib import Path; "
                         "b=Path('/app', sys.argv[1]).read_bytes(); ast.parse(b); "
                         "print(hashlib.sha256(b).hexdigest())", name)
            require(result.decode().strip() == expected, "Isolated session module check failed")
    paths = {}
    for role, tag in (("rollback", rollback_tag), ("candidate", candidate_tag)):
        frozen["services"][SERVICE]["image"] = tag
        frozen["services"][SERVICE].pop("build", None)
        path = folder / f"{role}.compose.private.json"
        write(path, frozen)
        compose(path, "config", "--quiet")
        paths[role] = digest(path.read_bytes())
    require(others == other_containers() and inspect(API)["Id"] == old["Id"], "Live topology changed")
    plan = folder / "plan.private.json"
    write(plan, dict(before=before, old_id=old["Id"], source=sources, image=new_image["Id"],
                     others=others, compose=paths, tags={"candidate": candidate_tag, "rollback": rollback_tag},
                     drivers={name: digest((folder / name).read_bytes())
                              for name in ("publish-schema046-login.py", "publish-premium-v7911.py")}))
    print("LOGIN_PREFLIGHT_OK", digest(plan.read_bytes()))


def switch(folder, approved, action):
    path = folder / "plan.private.json"
    require(digest(path.read_bytes()) == approved, "Plan hash changed")
    plan = read(path)
    require(all(digest((folder / name).read_bytes()) == sha for name, sha in plan["drivers"].items()),
            "Publication drivers changed")
    require(other_containers() == plan["others"], "Other containers changed")
    require(all(digest((folder / f"{role}.compose.private.json").read_bytes()) == value
                for role, value in plan["compose"].items()), "Composition changed")
    require(all(json.loads(run("docker", "image", "inspect", tag))[0]["Id"]
                == (plan["image"] if role == "candidate" else BASE)
                for role, tag in plan["tags"].items()), "Image tag changed")

    def recreate(role):
        compose(folder / f"{role}.compose.private.json", "up", "-d", "--no-deps",
                "--no-build", "--pull", "never", "--force-recreate", SERVICE)
        expected = {**plan["before"], "image": plan["image"] if role == "candidate" else BASE}
        for attempt in range(15):
            try:
                require(api_wiring() == expected, "API wiring changed")
                require(runtime_source() == (plan["source"] if role == "candidate" else SOURCE_BEFORE),
                        "Runtime source changed")
                verify_schema()
                health()
                require(other_containers() == plan["others"], "Other containers changed")
                return
            except (OSError, RuntimeError):
                if attempt == 14:
                    raise
                time.sleep(2)

    if action == "rollback":
        require(api_wiring() == {**plan["before"], "image": plan["image"]}, "Current API is different")
        recreate("rollback")
        print("LOGIN_ROLLBACK_OK")
        return
    require(inspect(API)["Id"] == plan["old_id"] and api_wiring() == plan["before"], "API changed after preflight")
    try:
        recreate("candidate")
    except Exception:
        recreate("rollback")
        print("LOGIN_ROLLBACK_OK")
        raise
    write(folder / "result.json", {"status": "published", "plan_sha256": approved, "image": plan["image"]})
    print("LOGIN_PUBLISHED", approved, plan["image"])


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "publish", "rollback"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("sha256")
    args = parser.parse_args()
    folder = args.folder.resolve(strict=True)
    require(os.geteuid() == 0 and folder.parent == Path("/var/lib/socialmei")
            and re.fullmatch(r"login-p0\.[a-zA-Z0-9]+", folder.name)
            and re.fullmatch(r"[0-9a-f]{64}", args.sha256), "Private server context required")
    with Path("/var/lib/socialmei/.premium7911.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "freeze":
            freeze(folder, args.sha256)
        else:
            switch(folder, args.sha256, args.action)


if __name__ == "__main__":
    main()
