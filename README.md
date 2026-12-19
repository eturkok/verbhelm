# Verbhelm

**Describe the work. Ship the harness.** · [Türkçe](README.tr.md)

Verbhelm turns a constrained KPI lookup into an inspectable Python package. It first looks for an exact match in a local registry. A new combination of rules produces a draft. Each export carries its policy, executable tests and a report showing which tests caught four deliberately broken versions.

**0.1.0 · Local developer preview** · Python 3.9+ · Standard library only

## See a rule change

From this checkout, run the offline demo.

```sh
python3 -m verbhelm demo
```

The synthetic catalog supplies ranked candidates for *sales by channel*. Reducing the age limit removes one table without adding any permissions.

| Candidate | Age | catalog@1 · 24 h | catalog@2 · 12 h |
| --- | ---: | --- | --- |
| sales_summary | 3 h | Kept | Kept |
| channel_sales | 18 h | Kept | Excluded by R2 |
| credit_daily | 30 h | Excluded by R2 | Excluded by R2 |
| no_source | 6 h | Missing source | Missing source |

`python3 -m verbhelm diff` returns both outputs and row-level changes. The data is [a local fixture](verbhelm/fixtures/catalog.json). The lookup uses exact KPI keys (with Turkish aliases for the two sample KPIs) and preserves the supplied ranking.

## Language

English is the default across the CLI, MCP server, examples and exported guides. To opt into Turkish, put `--lang tr` before the CLI command or pass `"lang": "tr"` in a resolve request. The example MCP client and standalone runner also accept `--lang tr`. The [Turkish guide](README.tr.md) includes translated inputs. Identifiers, status codes and JSON field names stay the same.

## Resolve and run

```sh
python3 -m verbhelm --demo resolve examples/resolve.json
python3 -m verbhelm --demo run examples/run.json
echo '{"evidence_ref":"ev:catalog@2","requirement_id":"R2"}' | python3 -m verbhelm --demo status -
```

The [resolve request](examples/resolve.json) specifies the output contract, constraints and time budget. The [run request](examples/run.json) uses the returned reference. Both commands also accept JSON on stdin via `-`. Only the explicit `--demo` profile grants access to synthetic catalog reads. The self-contained demo, diff and offline builds use synthetic examples directly.

Try a supported English phrase.

```sh
python3 -m verbhelm --demo resolve --goal 'Suggest up to 3 sourced tables verified in the last 12 hours using only the catalog.'
python3 -m verbhelm --demo resolve --goal 'Suggest up to 3 sourced tables verified in the last 8 hours using only the catalog.'
```

| Decision | Meaning | Next step |
| --- | --- | --- |
| `reuse` | An approved local profile matches every fixed constraint | Call `harness_run` |
| `build` | A valid policy has no exact match | Inspect the draft and build it offline |
| `ask` | An input is missing | Answer the one question and resolve again |
| `blocked` | Access, goal, binding or policy is incompatible | Inspect the reason before retrying |

Only the [listed sentence patterns](verbhelm/request.py) and structured goals are recognized. The profile fixes `tables/v1`, read-only access and mandatory sources. The supported window is 1–168 hours and the result cap is 1–3. Demo requests allow 10–60,000 ms, with a default of 4,000 ms. The local deadline is cooperative. No external services are contacted.

## Export a standalone bundle

```sh
python3 -m verbhelm build examples/resolve.json -o catalog.zip
python3 -m zipfile -e catalog.zip catalog-bundle
cd catalog-bundle
python3 runner.py
python3 -m unittest discover -s tests -v
```

The archive is reproducible for the same sources and request. The compiler refuses to overwrite an existing file. Use a new output name for each change. The runner accepts a separate synthetic JSON file via `--catalog` and a key via `--kpi`.

| Rule | Runtime behavior | Deliberate fault caught by the suite |
| --- | --- | --- |
| R1 · access | Only `catalog.search` with `catalog.read` | A forbidden tool reaches the adapter even though the response says blocked |
| R2 · freshness | Both endpoints of the age window are inclusive | An extra hour is accepted |
| R3 · provenance | Each table needs a nonblank source. Empty results yield `NO_EVIDENCE` | Blank sources pass |
| R4 · cardinality | Keep the first eligible occurrence of each table in rank order | One extra table is returned |

[The offline compiler](verbhelm/bundle.py) stages a fixed allowlist of files. A test-side observer records dispatches. The compiler reruns the suite against temporary mutations and requires a failure from the corresponding rule. Inspect `harness.json`, `schemas/`, `policy/access.json`, `evidence/verification.json`, `evidence/diff.json` and `lock.json` before running the package. File digests detect edits. They do not authenticate the publisher. Only run packages you trust.

## Call from an agent

```sh
python3 examples/mcp_client.py
```

The [example client](examples/mcp_client.py) starts a separate stdio process, initializes MCP, discovers tools and makes two calls on the reuse path. For another client, set the working directory to the checkout and the command to `python3 -m verbhelm --demo mcp`. The endpoint implements a synchronous subset of [MCP 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/server/tools).

| Tool | Input | Result |
| --- | --- | --- |
| `harness_resolve` | Goal and constraints | Reuse, draft, single clarification or denial |
| `harness_run` | Approved reference, KPI, optional request key and budget | Synchronous result and observed calls |
| `harness_status` | Job ID or evidence reference with optional rule ID | Saved job or freshly evaluated checks |

Request keys are scoped to the local principal. A retry returns the same job. A changed body with the same key returns `IDEMPOTENCY_CONFLICT`. Scope and binding checks run before replay. SQLite stores result rows and request fingerprints under `.verbhelm/jobs.sqlite` until the local database is removed. Use `--state PATH` before the subcommand to select a different database.

## Verify the preview

```sh
python3 -m unittest discover -v
python3 -m evaluation.check
```

[Development tasks](evaluation/development.jsonl) contain ten runnable catalog tasks and ten descriptive operations cases reserved for the next domain. A reviewer can use `python3 -m evaluation.check --holdout /outside/checkout/private.jsonl` to validate ten independently supplied tasks. The checker verifies sizes, both domains and duplicate IDs or inputs. It never runs the private cases or adds them to a bundle. Human review is still needed to detect paraphrases.

**Scope** · The local registry has two fixed fixture profiles. The demo principal and SQLite job store are for a single developer. There is no live catalog, SQL executor, model, hosted API, production identity provider, publishing workflow, worker isolation or write capability. A draft cannot authorize itself. Multi-user deployments and the operations workflow remain outside this preview.
