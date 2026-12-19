# Verbhelm pilot operations

[Quick start](README.md) · [Türkçe](README.tr.md)

## Native server

Use a supported Python 3.12 environment. The CLI, stdio server and exported runners have no third-party runtime dependencies. Only the HTTP server needs the optional extras.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[server,test]'
python -m verbhelm.bootstrap
export VERBHELM_DATABASE="$PWD/.verbhelm/studio.sqlite"
export VERBHELM_KEYS_FILE="$PWD/.verbhelm/access/keys.json"
uvicorn verbhelm.api:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Skip bootstrap if access is already provisioned. Open [Studio](http://127.0.0.1:8000). Use SQLite for one local process. Set `VERBHELM_DATABASE` to a PostgreSQL connection URI for a shared service. Give the application its own schema and permission to create its tables and indexes. The first transaction initializes them. The Compose example creates a non-superuser role on the first initialization of a new volume.

## Identity and secrets

Every API operation checks the bearer token against a file of SHA-256 digests, including the token expiration in Unix seconds. The server reads the file on each call. Tenant and subject come from that mapping. A client cannot set them in a request. Store the raw tokens separately from that file. Assign a stable subject per person across rotations and distinct subjects to independent people.

| Scope | Access |
| --- | --- |
| `catalog.read` | Resolve, preview and run catalog policies. Read the tenant registry |
| `procedures.read` | Use the example refund workflow |
| `harness.design` | Export a permitted workflow or save a custom catalog policy |
| `harness.review` | With catalog access, approve or restore another author's version |
| `audit.read` | See the latest 100 events for this tenant |
| `model.propose` | Send an explicitly submitted description to the configured model |

Bootstrap is for evaluation on a trusted computer. Both credentials appear in that shell. For a shared environment, provision individual random credentials with a secret manager and mount only the mapped JSON list. Every row must contain `tenant`, `subject`, `sha256`, `scopes` and `expires_at`. Use at least 32 random bytes per token encoded as URL-safe text. The HTTP adapter accepts 32–512 characters. Expired credentials are rejected. Keep access files out of Git.

To renew the local example, stop Studio, move the existing `.verbhelm/access` directory to a secure backup, run bootstrap again and recreate the Studio container. Keep `.verbhelm/compose.env` paired with the database volume. A single-file Docker bind mount may keep the old inode across an atomic file replacement. Recreate the container after rotation and confirm the old credentials fail.

## Portability and upgrades

Use [stable intent IDs](PORTABILITY.md) in new integrations. Responses include a machine contract when a request is complete. Existing shorthand goals still work. The compiler, hosted service and CLI require Python. An exported bundle can run with Node.js alone. The data-only kit is independent of both runtimes.

The runtime fingerprint changed in 0.3.0. Re-save and independently approve custom policies after upgrading. Preserve a backup and verify status lookups. The built-in identifiers are unchanged.

## HTTP contract

`GET /` serves Studio. `GET /healthz` checks liveness. `GET /readyz` checks identity configuration and database access. The readiness probe does not check individual catalogs, credentials or model availability. `GET /openapi.json` exposes the route list.

POST JSON objects to `/api/v1/<operation>` using `Authorization: Bearer <token>`. Requests are capped at 64 KiB. Duplicate fields and nonstandard JSON constants are rejected.

| Operation | Body | Result |
| --- | --- | --- |
| `session` | `{}` | Tenant, subject, scopes, source type and model availability |
| `resolve`, `run`, `status`, `resume`, `cancel` | Same fields as the [MCP tools](verbhelm/mcp.py) | Match, result, evidence or clarification |
| `preview` | `{"request": …, "input": …}` | Baseline comparison or refund preview, calls and synthetic checks |
| `export` | A complete resolve request | Portable ZIP as base64, SHA-256 and mutation evidence |
| `save` | A custom catalog request | Verified reference and checksum |
| `registry` | `{}` | Current and recent custom versions, up to 100 |
| `activate` | `{"ref": …, "sha256": …, "previous": null}` | First activation. For replacement or restore supply the current reference in `previous` |
| `audit` | `{}` | Tenant events without prompt bodies or bearer values |
| `propose` | `{"prompt": …, "lang": "en"}` | A constrained proposal requiring review or a missing-field question |

Branches of the API use stable machine codes. Handle `401` by signing in again, `403` by checking scopes and approval, `409` by refreshing state, and `422` by correcting input. Respect capacity limits on `429` or temporary failure on `503`. Do not continually retry rejected actions. Preserve the request key when retrying a run. A replay returns the saved observation, including its original age. Use a new key for a fresh lookup.

A reviewer must verify a new draft within 24 hours. Re-save an expired draft as its original author. Activation rebuilds and compares the checksum, checks the expected previous version and switches a single custom policy within a transaction. Built-ins remain available. Changes to bundled runtime files can invalidate custom approvals. Rebuild and review after an upgrade. Keep a consistent application version across replicas.

## Data and model boundaries

* For read-only catalog snapshots, set `VERBHELM_CATALOG_DIR` to a trusted directory on the server. Mount it read-only and supply one `<tenant>.json` per tenant using [this schema example](examples/snapshot.json). Substitute real timestamped records. Upstream ordering determines rank. The server computes ages from timezone-aware `verified_at` values. It excludes future, stale and unsourced records. Missing or invalid configured snapshots do not fall back to sample data. Changed snapshot bytes invalidate old result lookups and idempotent replays. Use a new key.
* Previews can show rejected candidates and their sources to authorized readers. Filter the snapshot upstream to the tenant's permitted metadata. ZIP exports include synthetic fixtures only. Refund procedures are fixed examples. Do not use them as customer policy.
* For optional text proposals, set `VERBHELM_MODEL_URL` to a trusted HTTPS endpoint ending in `/chat/completions`, set `VERBHELM_MODEL`, and inject `VERBHELM_MODEL_TOKEN` if needed. Grant `model.propose` separately. Only the description is sent with the fixed system instruction and inference parameters. Approve the destination and data handling first. The response must fit the supported contract. Tool requests are rejected. Model output cannot grant access or invoke a tool.
* The Compose sample has no model or catalog mount. The browser keeps tokens in memory. Log out after use. Avoid entering personal data in examples.

## Before a shared pilot

Use a TLS ingress and private database network. Apply per-identity rate limits, timeouts and an egress allowlist. Capture structured request IDs, response codes and durations. Disable body and authorization logging upstream. Two concurrent compile or proposal operations per application process are allowed. A build executes fixed, repository-owned Python files in a temporary subprocess with a limited environment. It has no independent OS sandbox. Never load arbitrary uploaded code into that worker.

Back up the database, verify recovery and set a retention policy for jobs and audit data. Stored results can contain table and source names. There is no automatic deletion schedule. An operator can schedule `Store(database).prune(tenant, days)` from `verbhelm.storage` after validating retention and backups. It removes expired questions and old timestamped jobs and events. Legacy jobs without metadata and registered versions remain. Export audit records to managed storage if long-term or tamper-evident retention is required.

Run the [CI checks](.github/workflows/test.yml) against disposable infrastructure before upgrading. Evaluate unseen tasks and measure latency and capacity with your own workload before exposing a service to real users.
