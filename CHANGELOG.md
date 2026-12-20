# Verbhelm 1.0.0

**Build and check reusable project agents from a coding assistant.**

This release brings the seven engineering milestones since 0.4.0 together in one distribution.

- Research local skills and public catalogs using Unicode search. Map compatible tools across hosts. Plan via the host, MCP sampling or an operator-selected model.
- Compile workspace-scoped skills and read-only MCP tools. Verify the bytes of observed inputs before accepting evidence.
- Retrieve bounded context with SQLite, Redis, PostgreSQL, pgvector or Milvus. Shared groups require an operator grant.
- Select one of six workflow structures. Execute independent branches with a bounded worker pool and pass only ancestor evidence to each role.
- Run generated acceptance probes, add regression cases and request a model judgment. Revise rejected answers within a fixed retry budget.
- Inspect completion, latency, cost and feedback. Stage revisions, check dependencies, promote, restore or roll back by digest.
- Exercise the installed wheel with Python, Node.js and the MCP Python SDK. CI verifies five memory backends and deterministic sample exports.

## Start here

```sh
python3 -m pip install https://github.com/eturkok/verbhelm/releases/download/v1.0.0/verbhelm-1.0.0-py3-none-any.whl
verbhelm connect --host codex
```

Reload your assistant and ask it to use Verbhelm to build an agent. Substitute `claude`, `copilot`, `vscode`, `antigravity` or `generic` for the host.

An opt-in compact planner supports small models on tool-free tasks. In a local smoke test, the generated agent passed the structural suite but the model copied the source instead of producing the requested bullet list. The run remained in `needs_review`. Validate model quality separately for your workloads.

## Upgrade and evidence

Existing unmodified 0.4 bootstrap skills can be upgraded by rerunning the original connection command. Finish active runs first. Back up your project and local state. Version 1.0 requires a real observation for source-bound steps. Workflows supported only by host declarations return `needs_review`. Rebuild older designs with a source adapter to obtain a verified source receipt. A passing contract suite is not evidence of model accuracy in a new domain.

## Downloads

The wheel, source archive, two generated project agents, portable contracts, two standalone example bundles and the compatibility Studio page have checksums in `SHA256SUMS`. Use `shasum -a 256 -c SHA256SUMS` and `gh attestation verify FILE --repo eturkok/verbhelm`. The container is `ghcr.io/eturkok/verbhelm:1.0.0` for Linux amd64 and arm64.

[Quick start](https://github.com/eturkok/verbhelm/blob/v1.0.0/README.md) · [Factory guide](https://github.com/eturkok/verbhelm/blob/v1.0.0/FACTORY.md) · [Türkçe](https://github.com/eturkok/verbhelm/blob/v1.0.0/README.tr.md) · [Apache 2.0](https://github.com/eturkok/verbhelm/blob/v1.0.0/LICENSE)
