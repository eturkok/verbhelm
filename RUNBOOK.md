# Running and evaluating a project agent

[Overview](README.md) · [Protocol](FACTORY.md) · [Release notes](CHANGELOG.md)

## Three-minute local exercise

Use a disposable project with the CLI on PATH. The following command creates a new directory, writes synthetic data and uses a fixed reader. You can also run [the JavaScript client](examples/agent.mjs) from a checkout.

```sh
mkdir verbhelm-demo && cd verbhelm-demo
mkdir inputs
printf 'item,cost,stock\nA,11,2\nB,,5\nC,14,\n' > inputs/inventory.csv

echo '{"agent":"inventory-quality","goal":"Profile missing values for each inventory column.","source":"inputs/inventory.csv","available":[]}' | verbhelm factory build
echo '{"agent":"inventory-quality","engine":"profile"}' | verbhelm factory execute
echo '{"agent":"inventory-quality"}' | verbhelm factory evaluate
echo '{"agent":"inventory-quality"}' | verbhelm factory metrics
```

Expect zero missing values in `item` and one each in `cost` and `stock`. Look in `.agents/skills/inventory-quality/` for methods, roles, acceptance probes, bindings, the workflow and the agent's tool manifest. The generated agent can serve its own MCP surface via `verbhelm factory serve --agent inventory-quality`. Use the same `--host` and `--workspace` on all commands if you change either default. The isolated server provides `begin` and one read tool per source step. It cannot change other agents. Submit evidence to the main factory.

A request with a fixed `source` builds a deterministic source workflow. Use the general design route for a bespoke process involving other tools. `profile` returns deterministic metrics and observed references. Narrative analysis needs the host or `model` engine. Inputs are restricted to `CHANGELOG.md`, `README.md` or supported data files below `inputs/`. Keep only data you authorize the assistant to read there. No links, executable files, credential files or arbitrary shell commands. Source size is capped at 256 KiB and adapter output at 64 KiB. Text, Markdown heading, CSV completeness and JSON structure adapters are built in.

## Source-grounded outputs

Supply an `output_contract` to `factory_create` or `factory_build`, or include it in the design for `factory_plan`. The contract applies to a final text step with no tool calls. Use a single source, or supply transient input for a summary. The factory recognizes common English and Turkish requests for missing counts and numbered bullet summaries. Inspect the returned contract. For other languages or ambiguous wording set it explicitly. Each ready final step includes submission instructions.

| Contract | Accepted evidence | Failure behavior |
| --- | --- | --- |
| `{"kind":"csv_missing"}` | A serialized JSON object with only `source` and `missing`. Include every original column name with an integer count of blank or whitespace-only cells. | Unknown, omitted, repeated, swapped or non-integer counts block completion. A CSV run without a matching contract requires review. |
| `{"kind":"extractive_bullets","count":2}` | Two distinct intact source sentences, each on a line starting with `- `, in original order. With a file, append a blank line and its exact path. | Duplicates, edits, wrong counts and full-input copies fail. If there are too few distinct sentences, supply a longer input or request fewer bullets. |

The CSV reader computes counts even in model mode. An optional judge must agree on the entire count vector in sorted column order. Its verdict is a veto, never proof. A mismatched vector returns `JUDGE_COLUMN_MISMATCH`. Inspect the source before retrying. Use `engine=profile` for a local calculation without a model.

For a summary, try this in a workspace with the CLI available.

```sh
mkdir -p inputs
printf '%s\n' 'The meeting started. Latency fell by 40 percent. Errors dropped from 14 to 3. The session ended.' > inputs/notes.txt
echo '{"agent":"brief","goal":"Summarize in two bullets","source":"inputs/notes.txt","available":[],"output_contract":{"kind":"extractive_bullets","count":2}}' | verbhelm factory build
echo '{"agent":"brief","engine":"profile"}' | verbhelm factory execute
```

The profile engine ranks sentences locally. The model engine selects IDs from up to 48 candidates. An invalid selection can use ranked extraction within the repair budget. Inspect `trace[].attempts[].method` and `semantic`. The count can be 1–12 and the source must contain more distinct statements than requested, up to 1,024. Segmentation uses punctuation and line breaks. Abbreviations, ambiguous references and context across sentences can still affect meaning. Review coverage and relevance separately.

For a tool-free agent send `input` on `factory_execute`. Hosts performing the steps directly supply the same input on `factory_start` and final `factory_advance`. The run records its digest. Avoid copying private data into notes. A source-free result stays in `needs_review`. Use `factory_evaluate` with a case targeting the final step to test an answer against the current file, or provide `input` in the case for a tool-free summary. The built-in probes use synthetic examples.

Run `python -m unittest tests.test_semantics` offline. For an opt-in test with synthetic prompts, configure the three chat roles below, set `VERBHELM_PLANNER_COMPACT=1` and `VERBHELM_JUDGE_STRICT=1`, then run `python -m evaluation.semantic_smoke`. It checks three tables and compares English and Turkish summaries to two expected findings. Another model may choose different valid sentences. A failure in this test warrants a relevance review.

## Model and retrieval controls

The default planner is the coding assistant. Clients that declare [MCP sampling](https://modelcontextprotocol.io/specification/2025-11-25/client/sampling) can return a design directly to the synchronous server. Other hosts receive a structured `needs_design` request and finish it using their own model. A third option is to set operator-managed environment variables. The server never takes a model URL or API key from a tool request.

| Role | Settings | What leaves the local process when configured |
| --- | --- | --- |
| Planner | `VERBHELM_PLANNER_URL`, `VERBHELM_PLANNER_MODEL` | Goal, requested schema, capability and candidate metadata, or an existing design with review findings |
| Worker | `VERBHELM_WORKER_URL`, `VERBHELM_WORKER_MODEL` | Goal, step, scoped notes, predecessor answers and relevant observed input |
| Judge | `VERBHELM_JUDGE_URL`, `VERBHELM_JUDGE_MODEL` | Requested task, acceptance condition, source observations and answer |
| Embeddings | `VERBHELM_EMBED_URL`, `VERBHELM_EMBED_MODEL` | Goals, candidate descriptions, notes and retrieval queries |

Use full OpenAI-compatible endpoints such as `http://127.0.0.1:8000/v1/chat/completions` or `https://model.example.org/v1/embeddings`. For each role optionally set `VERBHELM_<ROLE>_KEY` via your secret manager. Use HTTPS outside loopback. Redirects are rejected. The chat endpoint must accept JSON object output. Set `VERBHELM_JUDGE_STRICT=1` for servers with JSON Schema output. Test endpoint capabilities in your deployment. Use separate worker and judge models when independent assessment matters.

```sh
echo '{"agent":"inventory-quality","engine":"model","judge":true,"repairs":2,"max_tokens":8192}' | verbhelm factory execute
```

A judge returns boolean `pass`, integer `score` and either an ordered `counts` array for CSV completeness or a short `reason` for other tasks. A positive verdict below 80, malformed output or missing judge does not pass. Two additional attempts are the maximum. Repairs can correct an answer or add verified source references. They cannot edit the source or enlarge privileges. Review the returned attempt records. A model judge can be wrong. Keep independent business benchmarks and human review for consequential use.

Pass task-specific text in the optional `input` field of `factory_execute`. The model engine receives that text for the current run. It is omitted from receipts and metrics. An external endpoint can still retain requests under its own policy.

For smaller models that cannot reliably emit a complete design, set `VERBHELM_PLANNER_COMPACT=1` with a planner supporting JSON Schema. This explicit mode accepts only an empty tool inventory. The model supplies domain methods, input, output and acceptance instructions. The compiler constructs a prepare, produce and review graph with no permissions. A generated tool-free agent can return a draft, but remains in `needs_review` without independently observed evidence.

Map a binding to its capability ID, argument names, effect, provider and scope. Provide `inventory` beside `available` in build, plan, start and execute. The schema is in `verbhelm factory schema`. Known read-only file aliases have a small built-in mapping. A specific provider, scope and declared argument set must match an inventory entry. An ambiguous alias stops the run. Compare input types and tool semantics in the actual host before accepting a mapping. The host remains responsible for executing external tools. A missing capability is a handoff, never a silent install.

## Memory and context

Default to `none`. Use `run` for working notes. When a user authorizes persistence, set `persist` to true for build or create and choose `memory.mode` of `project`. In direct plan calls the explicit design is the memory selection. Project memory stores only submitted notes from accepted runs. Default retention is 30 days, with 12 entries and a 2,000-character context budget. Override these with `ttl` in seconds, `limit` and `budget`. Expired records are excluded and pruned on access. Incomplete runs can retain notes in their state until completed or removed.

| Memory kind | Retrieval |
| --- | --- |
| `episodic` | Recent distinct notes for this version |
| `procedural` | A separate namespace for reusable methods, available through recall |
| `semantic` or `vector` | Goal-based cosine ranking over bounded note vectors |
| `shared` | A workspace group matching `VERBHELM_SHARED_GROUP` exactly |

Without a configured embedding model, ranking uses local lexical features. Vector data is projected to 256 dimensions. Similarity is calculated in the factory over the bounded collection. Use the same encoder for a collection's lifetime. A new plan gets its own namespace unless shared memory is explicitly granted.

| `VERBHELM_MEMORY_BACKEND` | Provisioning |
| --- | --- |
| `sqlite` | Default. The local file is `.verbhelm/context.sqlite`. |
| `postgres` | Install the memory extra and set `VERBHELM_POSTGRES` to a PostgreSQL DSN. |
| `pgvector` | Install the memory extra and set `VERBHELM_PGVECTOR`. Provision the vector extension first. |
| `redis` | Install the memory extra and set `VERBHELM_REDIS`. Use an isolated database with access controls. |
| `milvus` | Install the milvus extra and set `VERBHELM_MILVUS` to a URI or Lite database path. The token is `VERBHELM_MILVUS_TOKEN`. |
| `auto` | Choose a configured vector store for semantic notes, Redis for shared notes, then PostgreSQL or SQLite. |

For example, from a checkout use `python -m pip install '.[memory]'`. Use one trusted workspace and a local lock-capable filesystem. External note stores do not turn local run state into a distributed scheduler. Set retention policies for backups and operational files. The `forget` command clears the current store for the installed plan or its shared group. It does not purge external backups or prior versions.

## Roles and budgets

`team` accepts `auto`, `single`, `parallel`, `planner-executor`, `supervisor-worker`, `researcher-critic` or `hierarchical`. Auto uses graph depth, independent branches, tool effects and research breadth. Inspect alternatives in the plan. Specify a dependency graph with real independent work before requesting parallel mode. `max_workers` defaults to four with a maximum of eight. The model engine makes a separate role call per reasoning step. Bound readers execute deterministically. Roles share an endpoint and process. They are not security boundaries.

`max_tokens` budgets a model run against returned usage and output allowances. It cannot prevent a provider charging for a prompt or an interrupted call. Set `VERBHELM_USD_PER_MILLION` for a blended rate estimate. Compare against provider billing. The SQLite telemetry store keeps the last 20,000 operations. Feedback suggestions are plaintext and visible to workspace operators. They are submitted for revision only when improvement is requested.

## Revision and incident procedure

1. Obtain the active digest with `verbhelm manage history AGENT`. Record a rating of 1–5 via `factory_feedback`. Use `factory_metrics` and `factory_improve` to propose a revision. Inspect evidence, permissions and the resulting plan ID. Host-generated proposals also work through `factory_plan`.
2. Test a candidate in a separate workspace. In the target workspace, `verbhelm manage sync AGENT --plan NEW --expected CURRENT` applies an approved digest after preflight and generated checks. This command is suitable for automation. It refuses changes in declared tool, memory or source scope. Use `promote` for an explicitly reviewed scope change.
3. Use `verbhelm manage rollback AGENT --expected CURRENT` to reactivate the previous revision. Runs remain bound to their plan. A changed plan cannot silently resume an older run.
4. Inspect `factory_health`. Use `verbhelm manage repair AGENT --expected CURRENT` to restore generated files and archives from the frozen plan. Inspect the preserved copy in `.verbhelm/backups`. For a reviewed, changed dependency, `verbhelm manage restore-pin AGENT --expected CURRENT --dependency PATH` backs up the current skill and restores the locally pinned bytes. Missing user inputs must be supplied by their owner.

Use `VERBHELM_ALLOWED_PROVIDERS` and `VERBHELM_DENY_EFFECTS` with comma-separated names to narrow policy. Keep approval commands outside the agent's shell authority. Files, hashes and local receipts are useful for detecting drift, but do not authenticate a hostile local process with the same OS permissions.

## Validation

Run `python -m unittest discover -v`, `node examples/agent.mjs` and `python -m evaluation.benchmark --runs 100 --parallel 8`. The CSV benchmark measures local integrity, coordination and file work. It excludes inference and remote API latency. Use `factory_evaluate` with named regression cases for additional structural requirements. Review model quality on representative data before deployment.
