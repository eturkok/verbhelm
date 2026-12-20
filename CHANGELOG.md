# Verbhelm 0.4.0

**Build a reusable agent from a conversation in your coding assistant.**

- Connect Codex, Claude Code, GitHub Copilot CLI, VS Code with Copilot or Antigravity. Other clients can use MCP stdio, project skills or JSON over stdin.
- Inspect local skills and server names. Opt into public MCP and skill catalog searches. Review and register HTTPS server endpoints without embedding secrets.
- Compile a task-specific plan with dependencies, memory, references, acceptance checks and approval steps. Install it as a native project skill with a Mermaid flow and deterministic ZIP.
- Resume work after a restart, verify receipts and file integrity, and transfer reviewed skills between workspaces.
- Keep the earlier portable contract examples, service and optional Studio available independently.

## Get started

```sh
python3 -m pip install https://github.com/eturkok/verbhelm/releases/download/v0.4.0/verbhelm-0.4.0-py3-none-any.whl
verbhelm connect --host codex
```

Reload your coding assistant and ask it to use Verbhelm. The host provides the model and performs tool calls. Review trust settings and permissions. Antigravity and generic clients receive an importable MCP configuration. Registry lookup is opt-in.

## Release files

The wheel and source distribution include the factory. `verbhelm-release-brief-0.4.0.zip` is a generated skill tested through stdio. The contract kit, two runnable example bundles and standalone Studio remain for compatibility. Use `sha256sum -c SHA256SUMS` or `shasum -a 256 -c SHA256SUMS` to verify all seven files. Verify GitHub provenance with `gh attestation verify FILE --repo eturkok/verbhelm`.

The multi-platform container is `ghcr.io/eturkok/verbhelm:0.4.0`. Its default command still serves the optional HTTP stack. Install the wheel for local coding assistants.

[Factory guide](https://github.com/eturkok/verbhelm/blob/v0.4.0/FACTORY.md) · [Türkçe](https://github.com/eturkok/verbhelm/blob/v0.4.0/README.tr.md) · [Previous release](https://github.com/eturkok/verbhelm/releases/tag/v0.3.0) · [Apache 2.0](https://github.com/eturkok/verbhelm/blob/v0.4.0/LICENSE)
