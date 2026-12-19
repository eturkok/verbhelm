/**
 * Standalone reference implementation for verbhelm.contract/v1.
 * Node.js 20+ with built-in modules only. No network or subprocess access.
 */
import { readFileSync, realpathSync } from "node:fs";
import { createHash } from "node:crypto";
import { isDeepStrictEqual } from "node:util";
import { fileURLToPath } from "node:url";

const own = (obj, field) => Object.hasOwn(obj, field);
const object = x => x !== null && typeof x === "object" && !Array.isArray(x);
const valid = (condition, code = "INVALID_INPUT") => {
  if (!condition) throw new Error(code);
};
const label = (s, limit = 200) => typeof s === "string" && s.trim().length > 0 &&
  [...s].length <= limit && !/[\p{C}\p{Z}]/u.test(s.replaceAll(" ", ""));
const between = (n, max) => Number.isInteger(n) && n >= 1 && n <= max;
const locale = lang => {
  valid(typeof lang === "string" && lang.length <= 63 &&
    /^[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*$/.test(lang), "INVALID_LANGUAGE_TAG");
  return lang.split("-")[0].toLowerCase() === "tr" ? "tr" : "en";
};
function parse(bytes) {
  const text = new TextDecoder("utf-8", {fatal: true, ignoreBOM: true}).decode(bytes);
  const result = JSON.parse(text);
  // JSON.parse keeps the last value of duplicate keys. Reject ambiguous inputs.
  const stack = [];
  for (const [token, key, colon] of text.matchAll(/("(?:[^"\\]|\\.)*")\s*(:?)|[{}]/g)) {
    if (token === "{") stack.push(new Set());
    else if (token === "}") stack.pop();
    else if (colon) {
      const name = JSON.parse(key);
      valid(!stack.at(-1).has(name), "DUPLICATE_FIELD");
      stack.at(-1).add(name);
    }
  }
  return result;
}
function validDate(value) {
  if (typeof value !== "string" || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value) ||
      value.startsWith("0000-")) return false;
  const date = new Date(value + "T00:00:00Z");
  return Number.isFinite(+date) && date.toISOString().slice(0, 10) === value;
}

function contractKind(contract) {
  const refund = contract.intent === "refund.draft";
  const policy = contract.constraints;
  const binding = {tool: refund ? "procedure.search" : "catalog.search", version: "1",
    effect: "read", scope: refund ? "procedures.read" : "catalog.read"};
  const rules = refund
    ? [{id:"P1",op:"allow_scoped_read"}, {id:"P2",op:"review_sensitive_before_read"},
       {id:"P3",op:"match_product_and_inclusive_date"}, {id:"P4",op:"draft_from_one_verified_source"}]
    : [{id:"R1",op:"allow_scoped_read"}, {id:"R2",op:"age_inclusive",min:0,max:"max_age_h"},
       {id:"R3",op:"require_source",field:"source_id"},
       {id:"R4",op:"first_distinct",field:"table",limit:"max_items"}];
  valid(contract.format === "verbhelm.contract/v1" && (refund || contract.intent === "catalog.search") &&
    isDeepStrictEqual(binding, contract.binding) &&
    isDeepStrictEqual(contract.execution, {default:"deny", max_calls:1, max_retries:0, external_effects:[]}) &&
    isDeepStrictEqual(contract.rules, rules) &&
    contract.input?.type === (refund ? "refund-ticket/v1" : "catalog-query/v1") &&
    contract.output?.type === (refund ? "refund-draft/v1" : "tables/v1") &&
    object(policy) && policy.read_only === true && (refund
      ? policy.send === false && Object.keys(policy).length === 2
      : between(policy.max_items, 3) && between(policy.max_age_h, 168) && Object.keys(policy).length === 3),
    "UNSUPPORTED_CONTRACT");
  return refund;
}

// Scopes and fixtures come from the trusted host, never from the user's input.
export function evaluate(contract, fixtures, input, scopes = [], expired = false) {
  const refund = contractKind(contract);
  const {tool, scope} = contract.binding;
  const calls = [];
  const done = output => ({output, calls});
  const fields = refund ? ["product","transaction_date","sensitive","tool","lang"] : ["kpi","tool"];
  valid(object(input) && Object.keys(input).every(k => fields.includes(k)));
  valid(!own(input, "tool") || label(input.tool, 100));
  if (refund) {
    valid(label(input.product, 80) && (!own(input, "sensitive") || typeof input.sensitive === "boolean"));
    if (own(input, "lang")) locale(input.lang);
    valid(!own(input, "transaction_date") || validDate(input.transaction_date), "INVALID_DATE");
  } else valid(label(input.kpi));
  if (!Array.isArray(scopes) || !scopes.includes(scope) || (input.tool ?? tool) !== tool)
    return done(refund ? {status:"blocked", reason:"TOOL_DENIED", sources:[]} : {status:"BLOCKED", tables:[]});
  if (!refund) {
    if (expired) return done({status:"BUDGET_EXCEEDED", tables:[]});
    calls.push(tool);
    const kpi = input.kpi.trim();
    const rows = own(fixtures.records, kpi) ? fixtures.records[kpi] : [];
    const seen = new Set(), tables = [];
    for (const row of rows) {
      if (!object(row) || !label(row.table) || !label(row.source_id) ||
          !Number.isFinite(row.age_h) || row.age_h < 0 || row.age_h > contract.constraints.max_age_h) continue;
      const table = row.table.trim();
      if (seen.has(table)) continue;
      seen.add(table);
      tables.push({table, source_id:row.source_id.trim(), age_h:row.age_h});
      if (tables.length === contract.constraints.max_items) break;
    }
    return done({status:tables.length ? "OK" : "NO_EVIDENCE", tables});
  }
  const review = reason => done({status:"review", reason, sources:[]});
  const ask = field => done({status:"needs_input", field, sources:[]});
  if (!own(input, "sensitive")) return ask("sensitivity_rule");
  if (input.sensitive) return review("SENSITIVE");
  if (!input.transaction_date) return ask("transaction_date");
  valid(!expired, "BUDGET_EXCEEDED");
  calls.push(tool);
  const matches = fixtures.procedures.filter(p => p.product === input.product &&
    p.from <= input.transaction_date && input.transaction_date <= p.until);
  if (matches.length !== 1) return review(matches.length ? "CONFLICT" : "NO_PROCEDURE");
  const {source_id:source, verified} = matches[0];
  if (!verified || !own(fixtures.templates, source)) return review("UNVERIFIED_SOURCE");
  return done({status:"draft", draft:fixtures.templates[source][locale(input.lang ?? "en")], sources:[source]});
}

function main(argv) {
  const read = name => readFileSync(new URL("./" + name, import.meta.url));
  const lock = parse(read("lock.json"));
  const checked = name => {
    const bytes = read(name);
    valid(createHash("sha256").update(bytes).digest("hex") === lock.files[name], "BUNDLE_CHANGED");
    return bytes;
  };
  checked("runner.mjs");
  const contract = parse(checked("contract.json"));
  const fixtures = parse(checked("fixtures/runtime.json"));
  if (argv.length === 1 && argv[0] === "--verify") {
    const vectors = parse(checked("conformance.json"));
    valid(vectors.length === (contractKind(contract) ? 13 : 19), "INCOMPLETE_SUITE");
    for (const v of vectors) {
      const sample = v.records ? {records:{test:v.records}} : fixtures;
      const actual = evaluate(contract, sample, v.input, v.scopes, v.expired);
      valid(isDeepStrictEqual(actual, v.expected), "CONFORMANCE_FAILED");
    }
    console.log(JSON.stringify({status:"passed", cases:vectors.length}));
    return;
  }
  valid(!argv.length || (argv.length === 2 && argv[0] === "--input"), "INVALID_ARGUMENTS");
  let input = fixtures.sample;
  if (argv.length) {
    const bytes = readFileSync(argv[1] === "-" ? 0 : argv[1]);
    valid(bytes.length <= 65536, "REQUEST_TOO_LARGE");
    input = parse(bytes);
  }
  const {output} = evaluate(contract, fixtures, input, [contract.binding.scope]);
  console.log(JSON.stringify(output));
  if (output.status.toLowerCase() === "blocked") process.exitCode = 2;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === realpathSync(process.argv[1])) {
  try { main(process.argv.slice(2)); }
  catch (error) {
    const reason = /^[A-Z_]+$/.test(error.message) ? error.message : "INVALID_INPUT";
    console.error(JSON.stringify({status:"blocked", reason}));
    process.exitCode = 2;
  }
}
