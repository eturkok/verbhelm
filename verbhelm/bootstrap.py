"""Provision short-lived credentials for an isolated local evaluation."""
import hashlib
import json
import os
import secrets
import time
from pathlib import Path


def provision(directory):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    common = ["catalog.read", "procedures.read", "audit.read"]
    tokens, rows = {}, []
    for name, extra in (("author", "harness.design"), ("reviewer", "harness.review")):
        token = secrets.token_urlsafe(32)
        tokens[name] = token
        rows.append({"tenant": "pilot", "subject": name, "scopes": [*common, extra],
                     "expires_at": int(time.time()) + 86400,
                     "sha256": hashlib.sha256(token.encode()).hexdigest()})
    with (directory / "keys.json").open("x", encoding="utf-8") as out:
        json.dump(rows, out, indent=2)
    # Compose bind-mounts only the fingerprints into its non-root application container.
    (directory / "keys.json").chmod(0o644)
    return tokens


def compose_env(path):
    with open(path, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as out:
        for name in ("POSTGRES_PASSWORD", "APP_PASSWORD"):
            print(f"{name}={secrets.token_urlsafe(32)}", file=out)


def main():
    root = Path(".verbhelm")
    root.mkdir(mode=0o700, exist_ok=True)
    if not (root / "compose.env").exists():
        compose_env(root / "compose.env")
    try:
        tokens = provision(root / "access")
    except FileExistsError:
        raise SystemExit("Access directory exists. Move it to a secure backup before rotating tokens.")
    print("Local evaluation tokens expire in 24 hours. Store them privately. They appear once.")
    print(json.dumps(tokens, indent=2))


if __name__ == "__main__":
    main()
