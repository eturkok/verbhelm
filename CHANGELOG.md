# Verbhelm 1.1.0

**Check reported facts against the source before accepting an agent's answer.**

- Verify missing values for each CSV column, including zeroes. The host, CLI and model use the same final check. An incorrect judge vector blocks the run even with a perfect score.
- Generate extractive summaries by selecting whole sentences. Check bullet count, source order, duplicates and exact wording. Keep transient input out of run receipts except for its digest.
- Freeze an explicit output contract in the generated agent and export semantic probes alongside structural checks. Inspect the trace to see when local ranking recovered an invalid model selection.
- Run the offline regression tests or the opt-in model exercise with synthetic English and Turkish inputs.

## Upgrade

```sh
python3 -m pip install --upgrade https://github.com/eturkok/verbhelm/releases/download/v1.1.0/verbhelm-1.1.0-py3-none-any.whl
```

Restart the connected assistant. The two published 1.0 agent archives remain importable. The inventory agent now returns a JSON string with the source and exact missing counts. Clients that parsed a text profile should switch to these fields. CSV tasks outside the supported contract now require review. Finish existing runs before upgrading. For a newly generated package with a changed plan, review the staged revision before activation.

A grounded summary preserves selected source sentences. Human review is still needed for relevance, omitted context and the reliability of the source. File-free drafts remain in `needs_review`.

## Downloads

Use `shasum -a 256 -c SHA256SUMS` and `gh attestation verify FILE --repo eturkok/verbhelm`. The Linux image is `ghcr.io/eturkok/verbhelm:1.1.0` for amd64 and arm64.

[Output contracts](https://github.com/eturkok/verbhelm/blob/v1.1.0/RUNBOOK.md#source-grounded-outputs) · [Türkçe](https://github.com/eturkok/verbhelm/blob/v1.1.0/README.tr.md) · [Previous release](https://github.com/eturkok/verbhelm/releases/tag/v1.0.0) · [Apache 2.0](https://github.com/eturkok/verbhelm/blob/v1.1.0/LICENSE)
