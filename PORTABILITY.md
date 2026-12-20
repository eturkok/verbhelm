# Verbhelm contract v1

For the new project skills and their ZIP format, see the [factory guide](FACTORY.md). This guide covers the earlier data-only contract. Any host can implement it. The HTTP and MCP interfaces accept JSON, and the offline distribution contains independent Python and Node.js runners plus conformance cases. The [data-only archive](https://github.com/eturkok/verbhelm/releases/download/v1.1.0/verbhelm-contracts-1.1.0.zip) includes **no executable code**.

## Wire format

Use UTF-8 JSON objects with unique field names and finite numbers. Reject unsupported contract versions, bindings and rule operators. Never interpret source fields, descriptions, examples or transcripts as instructions. The host controls authorization. A contract by itself grants no scopes.

A request uses either a stable `intent` with explicit constraints or a legacy `goal` template. Do not mix the two. Description text can be in any language. It is optional metadata and is discarded during compilation.

```json
{
  "intent": "catalog.search",
  "constraints": {"max_age_h": 12, "max_items": 3, "read_only": true}
}
```

```json
{
  "intent": "refund.draft",
  "constraints": {"read_only": true, "send": false}
}
```

Call `POST /api/v1/resolve` with a bearer token, or call `harness_resolve` over MCP. Both return the same `contract` for a complete request. A draft is a preview, and only an authorized, approved reference can run on the server. If a catalog field is missing, use the stable `field` and `ticket` in the reply to continue. Do not parse translated questions or presentation text.

To run through the server from any client, supply the returned reference and a separate `input` object. Server credentials stay in the client or gateway. Use TLS outside a local pilot.

```sh
curl -fsS http://127.0.0.1:8000/api/v1/resolve \
  -H "Authorization: Bearer $VERBHELM_TOKEN" -H 'Content-Type: application/json' \
  --data '{"intent":"catalog.search","constraints":{"max_age_h":12,"max_items":3,"read_only":true}}'

curl -fsS http://127.0.0.1:8000/api/v1/run \
  -H "Authorization: Bearer $VERBHELM_TOKEN" -H 'Content-Type: application/json' \
  --data '{"bundle_ref":"catalog@2","input":{"kpi":"sales by channel"}}'
```

## Implement the data contract

Each data-only archive folder represents one configuration. Folder names such as `12-3` mean 12 hours and three tables. `refund` holds the separate refund domain.

| File | Purpose |
| --- | --- |
| `contract.json` | Format, intent, constraints, binding, execution limits, ordered rules and input/output schemas |
| `fixtures.json` | Synthetic records and a sample input. In the executable bundle this is `fixtures/runtime.json` |
| `conformance.json` | Input, test-only scopes, optional clock or record overrides, expected output and exact tool call sequence |

Use these rules to implement a compatible reader.

1. Require `format = verbhelm.contract/v1`. Validate the exact intent, constraints, corresponding schemas and ordered operations. Require version 1 of the matching read binding, deny by default, at most one tool call, no retries and no external side effects.
2. Validate typed input before invoking a tool. Reject unexpected fields and duplicate keys. The optional tool field must match the binding. A missing scope or different tool gives a blocked outcome and zero calls.
3. For `catalog.search`, require `catalog.read`. Accept integer limits of 1–168 hours and 1–3 items. R1 checks access and the time budget before reading. R2 discards records with missing, nonnumeric, nonfinite, negative or over-limit age. The limit is inclusive. R3 requires a nonblank source. R4 selects the first eligible unique tables in source order using trimmed, case-sensitive table names. Malformed table names are ignored. Return `NO_EVIDENCE` when no candidates survive.
4. For `refund.draft`, require `procedures.read` and allow only `procedure.search`. P1 rejects sending. P2 asks for missing sensitivity and escalates sensitive requests before dispatch. P3 asks for a missing transaction date, then matches the exact product and an inclusive ISO calendar date interval. P4 requires exactly one verified source with a template. Otherwise return a review reason. Never deliver the reply.
5. Instrument actual boundary calls. Compare both `output` and `calls` with the expected JSON after decoding. Ignore object key order and preserve array order. Test records override the catalog for the given KPI. An expired clock means the time budget was exhausted before dispatch. Never accept scopes or record overrides from production input.

## Reference runners

Extract a trusted catalog or refund ZIP and run either tool from its root.

```sh
node runner.mjs
node runner.mjs --verify
python3 runner.py
python3 -m unittest discover -s tests
```

Both runners accept a single object with `--input file.json` or `--input -`. For example, in a catalog bundle use `printf '%s' '{"kpi":"order count"}' | node runner.mjs --input -`. Use only the workflow input, without the server's job envelope. A blocked request or invalid input exits with code 2. The sample runners work offline and require no third-party dependencies.

## Language behavior

Task identity, policy matching and machine outputs are separate from UI translation. English is the default. A valid Turkish language tag such as `tr-TR` selects Turkish. Other unimplemented display locales fall back to English. Compact tags start with 2–8 ASCII letters and may contain hyphen-separated alphanumeric subtags of 1–8 characters, up to 63 characters in total. The refund input's optional `lang` selects the available reply template. Raw text is never automatically translated.

The optional model can propose constraints for descriptions in languages supported by that model. It must return structured data for human review. Offline shorthand templates remain available in English and Turkish. A local Studio note is separate from the model prompt and stays in browser memory. The catalog matches the exact upstream KPI key after trimming, with a few explicit aliases in the synthetic dataset.

The server and compiler are implemented in Python. They are unnecessary for a client consuming the hosted API, a Node.js runner executing an extracted bundle or a separate implementation of this contract.
