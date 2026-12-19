# Verbhelm 0.3.0

**One JSON contract across languages and runtimes.**

- Use `catalog.search` or `refund.draft` directly in HTTP, MCP and CLI requests. Task descriptions are optional and may use any language.
- Inspect or download `verbhelm.contract/v1` from Studio. Use regional language tags with English fallback.
- Run a bundle with Python 3.9+ or Node.js 20+ independently. Both accept JSON on stdin.
- Build a compatible implementation with 13 data-only contract sets and 241 conformance cases. Each case specifies the expected output and the calls the adapter should observe.
- Retain the English and Turkish shorthand templates from 0.2.0. Open-ended text interpretation depends on a configured model and remains subject to manual review.

## Downloads

| Asset | Intended use |
| --- | --- |
| `Verbhelm-Studio-0.3.0.html` | Download and open locally to explore the synthetic examples |
| `verbhelm-contracts-0.3.0.zip` | Contracts, fixtures, expected behavior and implementation notes, with no executable code |
| `catalog-0.3.0.zip` and `refund-0.3.0.zip` | Standalone bundles with Python and JavaScript runners |
| `verbhelm-0.3.0-py3-none-any.whl` | Install the compiler with `python -m pip install ./verbhelm-0.3.0-py3-none-any.whl` |
| `verbhelm-0.3.0.tar.gz` | Source distribution, examples, tests and documentation |
| `SHA256SUMS` | Verify the six release files with `sha256sum -c SHA256SUMS` or `shasum -a 256 -c SHA256SUMS` |

Pull the container with `docker pull ghcr.io/eturkok/verbhelm:0.3.0`. Verify a release file with `gh attestation verify <file> --repo eturkok/verbhelm`.

**Upgrade from 0.2.0** · Back up the database. The bundled runtime changed. Rebuild and independently approve any active custom catalog version. Existing built-in references remain available. The hosted service is a pilot using synthetic fixtures by default. No production deployment or live model quality is implied.

[Portability guide](https://github.com/eturkok/verbhelm/blob/v0.3.0/PORTABILITY.md) · [Apache 2.0](https://github.com/eturkok/verbhelm/blob/v0.3.0/LICENSE) · [Türkçe](https://github.com/eturkok/verbhelm/blob/v0.3.0/README.tr.md)
