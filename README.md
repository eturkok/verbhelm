<p align="center">
  <img src="verbhelm/verbhelm.png" width="128" height="128" alt="Verbhelm">
</p>
<h1 align="center">Verbhelm</h1>
<p align="center"><strong>Describe the job in your coding assistant. Get a reusable agent, its checks and a workflow diagram.</strong></p>
<p align="center"><a href="#connect-your-assistant">Quick start</a> · <a href="FACTORY.md">Factory guide</a> · <a href="examples/factory.json">Example design</a> · <a href="README.tr.md">Türkçe</a></p>

[![Verbhelm CI](https://github.com/eturkok/verbhelm/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/eturkok/verbhelm/actions/workflows/test.yml) [![License](https://img.shields.io/badge/license-Apache_2.0-1745be)](LICENSE) [![Release](https://img.shields.io/github/v/release/eturkok/verbhelm?color=08795d)](https://github.com/eturkok/verbhelm/releases/latest)

Verbhelm builds **agent harnesses inside coding assistants**. A harness gives an agent its instructions, tool permissions, memory policy, checkpoints and acceptance criteria. The host model interprets the request in any language and does the work. Verbhelm turns its design into a project skill, checks dependencies and tracks execution. No separate UI, model API key or database is required.

> Build me an agent for release reviews. Read the changelog, flag anything that might break an upgrade, and draft a brief with source lines. Keep notes only for this run. Never publish anything. Show me the workflow.

Here is the workflow produced by the [included example](examples/factory_client.py).

```mermaid
flowchart TD
    S1["S1 · Locate the requested release"]
    S2["S2 · Extract cited changes"]
    S1 --> S2
    S3["S3 · Review migration risks"]
    S1 --> S3
    S4["S4 · Return the reviewed brief"]
    S2 --> S4
    S3 --> S4
```

The agent reads one file. It can assess changes and risks independently. It cannot complete the brief until both checks have receipts. The example host reads a real fixture and returns a cited draft. [Download the resulting skill](https://github.com/eturkok/verbhelm/releases/download/v0.4.0/verbhelm-release-brief-0.4.0.zip).

## Connect your assistant

Install the CLI in an environment visible on your assistant's PATH. Use Python 3.11+ for all adapters. From a trusted project root, choose **one** host.

```sh
python3 -m pip install https://github.com/eturkok/verbhelm/releases/download/v0.4.0/verbhelm-0.4.0-py3-none-any.whl
verbhelm connect --host codex
```

Reload the workspace, review any trust prompt, then ask **“Use Verbhelm to build an agent that…”** in chat. You can also explicitly select the `verbhelm` skill. On clients without automatic skill selection, ask the assistant to call `factory_discover` first. Use `--preview` to inspect installation or `--registry` on the initial connection to enable public catalog queries.

| Assistant | Host flag | Project skill root | MCP configuration |
| --- | --- | --- | --- |
| Codex | `codex` | `.agents/skills` | `.codex/config.toml` |
| Claude Code | `claude` | `.claude/skills` | `.mcp.json` |
| GitHub Copilot CLI | `copilot` | `.github/skills` | `.github/mcp.json` |
| VS Code with Copilot | `vscode` | `.github/skills` | `.mcp.json` |
| Antigravity | `antigravity` | `.agents/skills` | Import `.verbhelm/antigravity/mcp_config.json` if you want MCP |
| Another MCP or terminal host | `generic` | `.agents/skills` | Import `.verbhelm/generic/mcp.json` or use JSON over stdin |

Antigravity can use the project skill through the CLI immediately. For MCP, merge the generated server entry into the client's configuration. Verbhelm never edits global settings. [Adapter details and troubleshooting](FACTORY.md#connections).

## What the assistant builds

1. **Research.** Inspect project skills and MCP configuration names. Check which tools the host can call. Optionally search public skill directories and the MCP registry. Record choices, rejected alternatives and references.
2. **Design.** Define inputs, methods, an ordered dependency graph, tool effects, memory and a fallback for every check. Catch missing tools, unused permissions, cycles and disconnected outputs before installation.
3. **Install.** Create the native `SKILL.md`, task-specific method files, research log, tool bindings, memory policy, acceptance checks and `FLOW.md`. Package the same files as a deterministic ZIP.
4. **Run.** The host follows ready steps and submits evidence. Verbhelm can validate required JSON fields, text fragments, workspace file hashes and URL shape. It records progress across restarts and blocks writes or external actions until an approval is recorded.

The factory has no domain list. For example, ask for a migration reviewer, a multilingual incident digest or a documentation maintenance agent. Generated instructions and tool names reflect the host and project. [The design format and trust boundaries](FACTORY.md) explain what is checked automatically and what still requires the host's judgment.

## Try it without a model

From a checkout, run the deterministic example and inspect the generated ZIP.

```sh
python3 examples/factory_client.py --export release-brief.zip
python3 -m verbhelm factory schema
python3 -m unittest discover -q
```

A client in any programming language can use newline-delimited MCP over stdio or the same [JSON inputs](examples/factory.json) through the CLI. The built-in factory uses the Python standard library. Host tools, optional registries and model access follow your environment's permissions.

## Releases and compatibility

[Release files and attestations](https://github.com/eturkok/verbhelm/releases/latest) · [Changelog](CHANGELOG.md) · [Apache 2.0](LICENSE) · [Logo](BRAND.md)

The earlier read-only catalog and refund examples remain available separately through `verbhelm --demo mcp`, the optional HTTP service and Studio. The [portable contract kit](PORTABILITY.md) includes Python and Node.js runners and data-only test vectors for other languages. See [service operations](OPERATIONS.md) for the legacy stack. The agent factory runs independently.
