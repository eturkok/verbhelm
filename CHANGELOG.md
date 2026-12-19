# Verbhelm 0.2.0

**Review agent behavior in a browser, then run the same policy as a portable Python bundle.**

- Compare catalog decisions against the 24-hour baseline. Inspect the test and exclusion reason for each rule.
- Try a second workflow that drafts refund replies from dated procedures. Conflicting sources and sensitive requests go to review. No messages are sent.
- Resume or cancel a pending clarification through MCP, CLI or HTTP.
- Save custom catalog limits and require a separate reviewer to rebuild, activate or restore a policy.
- Run the optional FastAPI service on SQLite or PostgreSQL. Load tenant-specific snapshots, record audit events and opt into structured model proposals.
- Use English by default or select Turkish. The offline Studio page contains 13 tested ZIP packages and requires no installation.

## Choose a download

| File | Use |
| --- | --- |
| `Verbhelm-Studio-0.2.0.html` | Download and open locally to explore the synthetic examples |
| `verbhelm-0.2.0-py3-none-any.whl` | Install with `python -m pip install ./verbhelm-0.2.0-py3-none-any.whl`, then run `verbhelm demo` |
| `verbhelm-0.2.0.tar.gz` | Source distribution, examples, tests and operations guide |
| `catalog-0.2.0.zip` and `refund-0.2.0.zip` | Extract separately and run `python runner.py` inside either directory |
| `SHA256SUMS` | Verify the five downloads with `sha256sum -c SHA256SUMS` or `shasum -a 256 -c SHA256SUMS` |

The container image is `ghcr.io/eturkok/verbhelm:0.2.0`. Use the [operations guide](https://github.com/eturkok/verbhelm/blob/v0.2.0/OPERATIONS.md) to configure identities and storage. Verify a downloaded file with `gh attestation verify <file> --repo eturkok/verbhelm`. GitHub's automatically generated source archives are separate from the five build outputs.

**Pilot boundaries** · The fixtures are synthetic. The snapshot reader is read-only. Model inference is optional and requires a trusted endpoint. Independent holdout results and live production measurements are unavailable.

[Apache-2.0](https://github.com/eturkok/verbhelm/blob/v0.2.0/LICENSE) · [Türkçe](https://github.com/eturkok/verbhelm/blob/v0.2.0/README.tr.md)
