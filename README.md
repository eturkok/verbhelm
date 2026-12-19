<p align="center">
  <img src="verbhelm/verbhelm.png" width="128" height="128" alt="Verbhelm">
</p>
<h1 align="center">Verbhelm</h1>
<p align="center"><strong>Describe a task. See which decisions change. Export the tested Python code.</strong></p>
<p align="center"><a href="#try-it-offline">Quick start</a> · <a href="#run-studio-with-postgresql">Studio</a> · <a href="#use-it-from-an-agent">MCP</a> · <a href="OPERATIONS.md">Operations</a> · <a href="README.tr.md">Türkçe</a></p>

[![Verbhelm CI](https://github.com/eturkok/verbhelm/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/eturkok/verbhelm/actions/workflows/test.yml) [![License](https://img.shields.io/badge/license-Apache_2.0-1745be)](LICENSE) [![Release](https://img.shields.io/github/v/release/eturkok/verbhelm?color=08795d)](https://github.com/eturkok/verbhelm/releases/latest) &nbsp; **0.2.0** · Python 3.9+ for offline use · Self-hosted pilot

Verbhelm turns a task description into a small, inspectable **agent harness**. The harness specifies which tools an agent may call, which evidence it must collect and when it must stop. An exact policy match reuses an approved harness. A new policy stays in draft until a second person reviews it.

> **“Suggest up to 3 sourced tables verified in the last 12 hours using only the catalog.”**
>
> One table qualifies. Open `channel_sales` in Studio to see why it dropped out. Its source was verified 18 hours ago. Switch to 24 hours and the table returns.

## Try it offline

**[Download Studio](https://github.com/eturkok/verbhelm/releases/download/v0.2.0/Verbhelm-Studio-0.2.0.html)** · [Python wheel, source and bundles](https://github.com/eturkok/verbhelm/releases/tag/v0.2.0) · [Container image](https://github.com/eturkok/verbhelm/pkgs/container/verbhelm)

Install the CLI directly from the versioned wheel.

```sh
python3 -m pip install https://github.com/eturkok/verbhelm/releases/download/v0.2.0/verbhelm-0.2.0-py3-none-any.whl
verbhelm demo
```

To build Studio locally, run these commands from a fresh checkout.

```sh
git clone https://github.com/eturkok/verbhelm.git
cd verbhelm
python3 -m verbhelm demo
python3 -m verbhelm studio -o studio.html
```

Open **studio.html** in your browser. No server, account or model is required. Select **Describe a task** to edit the example, **Checks** to inspect the tests or **Download bundle** to get the code. Studio embeds 12 catalog configurations and one refund package. Previews and verification results are computed when the page is built. The file is self-contained and uses synthetic records.

| Sales by channel | Last verified | 24 h baseline | 12 h policy |
| --- | ---: | --- | --- |
| `sales_summary` | 3 h | Included | Included |
| `channel_sales` | 18 h | Included | Expired |
| `credit_daily` | 30 h | Expired | Expired |
| `no_source` | 6 h | Missing source | Missing source |

Switch to **Refunds** and try conflicting procedures, an unverified source or a sensitive case. A dated, verified procedure can produce a reply draft. Ambiguity requires review, missing fields prompt a question, and delivery attempts are blocked before dispatch.

## What can run?

| Harness | Behavior | Scope | Verification per export |
| --- | --- | --- | --- |
| `catalog@1` and `catalog@2` | Return up to three ranked, distinct, sourced tables within 24 or 12 hours | `catalog.read` | 19 cases and 4 mutations |
| Custom catalog | Choose 1–168 hours and 1–3 tables. Activate one custom policy per tenant | `catalog.read` | Same checks against the chosen limits |
| `refund@1` | Apply the procedure in force on the transaction date. No sending or money movement | `procedures.read` | 13 cases and 4 mutations |

The local parser accepts [specific English and Turkish phrases](verbhelm/request.py) and structured JSON. The optional model integration can propose a contract for review. It cannot generate executable code, add tools or activate a draft. A harness runs a deterministic workflow with at most one read. Catalog order comes from the source. The refund procedures are examples.

## Run Studio with PostgreSQL

Use Python 3.12 and Docker Compose for a local pilot. The first command **prints two private, 24-hour tokens once**. Keep them out of logs and source control. The sample identities are for testing both roles on a single machine.

```sh
python3 -m verbhelm.bootstrap
docker compose --env-file .verbhelm/compose.env up -d --build --wait
```

1. Open [Studio on localhost](http://127.0.0.1:8000) with the author token. Change the maximum age to **36 hours**, select **2 tables** and save a draft.
2. Sign out. Use the reviewer token to open **Bundles**, inspect the limits and checksum, then choose **Verify and activate**. The server reruns the package tests before switching versions.
3. Open the policy, run it and inspect **Activity**. Activate a second version to try **Restore** on the first.

Stop with `docker compose --env-file .verbhelm/compose.env down`. The database volume persists. Keep the generated env file for subsequent starts. See the [operations guide](OPERATIONS.md) for native FastAPI setup, key rotation, catalog snapshots, API routes and deployment boundaries.

## Use it from an agent

The stdio server exposes five MCP tools. Launch with `python3 -m verbhelm --demo mcp` from this checkout. The local demo grants access to synthetic fixtures. Without `--demo`, tool access is denied. The [example client](examples/mcp_client.py) performs the handshake and calls the tools.

| Tool | Input | Outcome |
| --- | --- | --- |
| `harness_resolve` | [Goal and limits](examples/resolve.json) | Reuse, draft, request one missing field or block |
| `harness_resume` | `ticket` and one-field `answer` | Continue a pending clarification within five minutes |
| `harness_cancel` | `ticket` | Close the clarification |
| `harness_run` | [Bundle, input and request key](examples/run.json) | Return a job ID, output and observed tool calls |
| `harness_status` | `job_id` or `evidence_ref` and optional `requirement_id` | Retrieve an authorized result or inspect tests by rule |

```sh
python3 -m verbhelm --demo resolve examples/resolve.json
python3 -m verbhelm --demo run examples/run.json
python3 -m verbhelm --demo resolve examples/refund.json
python3 -m verbhelm --demo run examples/refund-run.json
python3 -m verbhelm diff
```

Use a fresh `request_key` for each new observation. Reusing the same key and payload returns the stored result after authorization checks. Changing the payload while keeping the key causes a conflict.

## Take the Python bundle with you

```sh
python3 -m verbhelm build examples/resolve.json -o catalog.zip
python3 -m zipfile -e catalog.zip catalog-bundle
cd catalog-bundle
python3 runner.py
python3 -m unittest discover -s tests -v
```

Each ZIP includes `harness.json`, input and output schemas, tool policy, Python source, fixtures, a skill description, tests, verification evidence and a file hash manifest. Inspect `evidence/verification.json` to see which test caught each deliberately broken rule. Export fails if an expected violation escapes detection. Catalog packages also include a behavior diff. File hashes detect changes. Verify the origin of any package before running it.

## Verify the project

```sh
python3 -m unittest discover -v
python3 -m evaluation.check
python3 examples/mcp_client.py
```

The [development set](evaluation/development.jsonl) contains ten catalog and ten refund scenarios. Hidden tasks must stay outside the repository. `python3 -m evaluation.check --holdout /private/tasks.jsonl` checks separation only. The project makes no claim about unseen tasks or production performance. [CI](.github/workflows/test.yml) also tests PostgreSQL, HTTP, the installed wheel and the browser workflow.

English is the default in the UI, CLI, MCP descriptions and guides. Select **TR** in Studio or use `--lang tr` before a CLI command. Machine identifiers and status codes stay stable. [Türkçe kılavuz](README.tr.md) · [Logo](BRAND.md)

## License

Verbhelm is distributed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and the [release notes](CHANGELOG.md).
