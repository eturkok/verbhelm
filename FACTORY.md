# Verbhelm factory guide

[Home](README.md) · [Türkçe](README.tr.md) · [Working design](examples/factory.json) · [Minimal MCP client](examples/factory_client.py)

## Connections

The installed `verbhelm` executable must be on the coding host's PATH. In a remote workspace, install it where the host runs its tools. Start in a trusted repository. `verbhelm connect --host claude --preview` lists proposed paths without writing anything. Omit `--preview` to install. Pass `--lang tr` before the command for Turkish guidance. The skill defaults to following the request language. Machine fields remain stable.

| Host | Native discovery | Connection behavior |
| --- | --- | --- |
| [Codex skills](https://developers.openai.com/codex/skills/) | `.agents/skills` | [Project MCP](https://developers.openai.com/codex/mcp/) uses a TOML table in `.codex/config.toml`. Trust the project first. TOML editing needs Python 3.11+. |
| [Claude Code skills](https://code.claude.com/docs/en/skills) | `.claude/skills` | [Project MCP](https://code.claude.com/docs/en/mcp) uses `.mcp.json`. Review the server trust prompt. |
| [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) | `.github/skills` | Uses `.github/mcp.json` with local stdio. Check whether a higher-priority `.mcp.json` overrides it. |
| [VS Code with Copilot](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) | `.github/skills` | Uses [portable Copilot configuration](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) in `.mcp.json`. Older editor-managed hosts can copy the entry under `servers` in `.vscode/mcp.json`. |
| [Antigravity skills](https://antigravity.google/docs/skills/) | `.agents/skills` | Use the project skill with CLI, or import the generated `mcpServers.verbhelm` entry via [the MCP manager](https://antigravity.google/docs/mcp/?tab=ide). Check its absolute project path before enabling it. |
| Other clients | [Agent Skills](https://agentskills.io/specification) or explicit instructions | Add a local command `verbhelm` with arguments `["factory","serve","--host","generic","--workspace","/absolute/project"]` or send JSON over stdin. |

Installation preserves other strict JSON keys and appends a checked TOML section. Existing entries must match exactly. Review conflicts manually, including when two assistants share a file. JSON with comments is left untouched. Configurations contain an absolute workspace path. Keep machine-specific settings local, regenerate them when moving projects, and never point a global connection at unrelated workspaces. No user-level files are edited.

## From a brief to an installed agent

A capable host can use the project skill or follow MCP initialization instructions. The factory has 17 tools. See the [runtime and upgrade guide](RUNBOOK.md). The same actions work in any terminal with `verbhelm factory ACTION --host HOST` and a JSON object on stdin. `verbhelm factory schema` prints their input schemas. The server fixes the workspace and adapter at startup.

| MCP tool | Inputs | Result |
| --- | --- | --- |
| `factory_build` | Goal, available tools and optional source or reviewed design | Compilation, preflight, installation, tests and diagram |
| `factory_create` | Goal, available tools, optional source or search | Plan via sampling, a configured model, source adapter or host |
| `factory_invoke` | Run and step | Observed source and digest |
| `factory_execute` | Agent, engine, optional budget and judge | Execution or handoff for approval or host tools |
| `factory_evaluate` | Agent, optional regression cases | Adapter and evidence checks |
| `factory_health` | Agent and optional availability | Source and dependency preflight |
| `factory_recall` | Agent and query | Relevant permitted notes |
| `factory_feedback` | Run, rating and optional suggestion | Review |
| `factory_metrics` | Agent | Run metrics and feedback |
| `factory_improve` | Agent and available tools | Inactive revision or design handoff |
| `factory_discover` | `goal` and optional public `search` keyword | Project skill paths and hashes, configured server names, unavailable sources and research guidance |
| `factory_plan` | `design` and `available` | Immutable plan ID, levels, gates, tool bindings and Mermaid |
| `factory_install` | `plan` | Native project skill, its diagram and a ZIP with SHA-256 |
| `factory_verify` | `agent` | Recompiled plan, file and package integrity checks |
| `factory_start` | `agent` and `available` | Unique run, currently permitted steps, approved context and pending gates |
| `factory_status` | `run` | Resume after restart, including proof receipts |
| `factory_advance` | `run`, `step`, `evidence`, `passed`, `used` and optional `note` or `input` | Receipt or a blocked check, then the next ready steps |

Without a model the CLI accepts a resolved design or generates a source-specific review from an authorized file. Use the host's reasoning for free text. This keeps provider credentials and sensitive source material in the host. A client can implement the same protocol in any language. Stdio supports the [initialize handshake](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle) and [per-request discovery](https://modelcontextprotocol.io/specification/2026-07-28/server/discover). Send one JSON-RPC object per line, at most 256 KiB for factory traffic.

### Research and tool selection

Start with local evidence and the host's live callable tools. Config files tell you only that someone declared a server. Inspect the actual schema, publisher, permission scope, authentication, license and maintenance before selecting a dependency. Record the source, decision and rejected alternative for skills, tools and memory. The host can use its own browsing tools if permitted.

With `--registry` enabled, a discover request containing `search` also queries the [MCP registry](https://modelcontextprotocol.io/registry/quickstart) and lists [Anthropic skills](https://github.com/anthropics/skills/tree/main/skills) and [OpenAI skills](https://github.com/openai/skills/tree/main/skills/.curated). Only the single public search keyword goes to the registry. GitHub directory names are filtered locally. Requests have bounded response sizes, TLS verification and no redirects. An unavailable source is reported independently. Results are untrusted leads. No search result can execute code, configure an endpoint or grant access.

```sh
echo '{"goal":"Prepare a document reviewer","search":"pdf"}' | verbhelm factory discover --registry
verbhelm bind --host codex --server reviewed-docs --url https://example.org/mcp --preview
```

Replace the illustrative URL with an approved HTTPS endpoint before applying. Credentials, query strings and fragments are rejected. Authenticate in the host, reload and check the actual tool list. Use host-native installation for reviewed stdio packages. Never include a secret in designs, evidence, prompts, notes or source URLs. The built-in pattern filter covers common mistakes only.

### Design and execution

Use [the complete example](examples/factory.json) as the field reference. A design contains the goal, trigger, inputs, deliverable, research, skills, tools, memory and steps. Stable IDs use lowercase ASCII words separated by hyphens. Prose can use any script. A skill can specify `reuse` with an inventoried local `SKILL.md` path. Verbhelm pins its hash and requires the same reviewed file at execution and import. Generated methods live under `references/` for on-demand reading.

Every step names a method, predecessors, required tools, action, check, evidence type and fallback. Multiple branches converge on one final deliverable. Each binding has an exact callable name, provider, effect and purpose. Bind only necessary tools. A missing name, unused grant, cycle, changed dependency or extra installed file blocks progress. Plans support up to 24 steps, 12 methods and 24 tools.

| Evidence | Automatic check |
| --- | --- |
| `json` | Serialized nonempty object with unique keys. Optional `fields` lists mandatory nonempty keys. |
| `text` | Nonblank text. Optional `contains` lists required literal fragments. |
| `file` | Relative path to a nonempty workspace file of at most 8 MiB, without symlinks. The receipt hashes the file bytes. |
| `https` | A credential-free HTTPS reference. Content is not fetched. |

A failed output check keeps the step open. Consult the returned reason and the ready step's fallback. See [source-grounded outputs](RUNBOOK.md#source-grounded-outputs) for exact CSV counts and extractive bullet summaries. Repeating an identical accepted submission is safe. A different submission for the same step is rejected. Every `write` or `external` binding gates its step. Review the action and issue the exact `verbhelm approve RUN STEP --host HOST` command shown in the response before acting. There is no approval MCP tool. Host-level approval controls must also prevent agents from executing that CLI command on their own.

The host supplies tool availability, effect labels, actual calls and judgments beyond the declared output checks. Verbhelm checks recorded declarations and evidence. It cannot intercept an unrelated shell, verify the truth of research, authenticate an approver or enforce isolation against another process running as the same user. Use a trusted checkout, least-privilege credentials and host sandboxing. Run a representative success case and a failure case against the actual services before production use.

### Memory, storage and portability

- `none` rejects notes. `run` retains notes only through completion. `project` carries 12 distinct notes by default of at most 500 characters across completed runs of the same plan. Use project memory only with consent. `verbhelm forget AGENT --host HOST` clears the shared notes for the installed plan.
- Plans, runs, shared notes and ZIPs live in `.verbhelm/`. Run receipts store hashes and tool names. Incomplete runs retain permitted notes until completion or removal. Designs, research and explicitly saved notes are plaintext. Exclude local state from version control and back it up according to your retention policy.
- Changes are serialized for cooperating factory processes on a local filesystem. Reinstalling identical content is safe. Use staged revisions and guarded activation as described in the [runbook](RUNBOOK.md). A stale run cannot silently continue against a different plan.
- Transfer the ZIP and its digest independently. Inspect all instructions and dependencies before import. Run `verbhelm import-skill reviewed.zip --sha256 DIGEST --host claude`. The importer regenerates the contents from validated JSON and compares the entire archive. It never extracts archive paths. Matching bytes establish integrity, not publisher identity. Runtime tools are checked again at start.

## Engineering checks

```sh
python3 -m unittest discover -v
python3 examples/factory_client.py --export release-brief.zip
python3 -m evaluation.check
```

The [SDK smoke test](tests/sdk_smoke.py) runs against the installed console script in CI. Client-specific tests cover emitted files. Live client releases, trust policies, online catalog availability and model quality can vary.

[Spec Kit](https://github.com/github/spec-kit) is useful for comparing planning artifacts. [Superpowers](https://github.com/obra/superpowers) offers a skill-based development workflow. Verbhelm's scope is the generated agent itself. Its plan links reusable methods to tool effects, checked evidence, resumable runs and an exportable project skill.
