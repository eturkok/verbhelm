// Independent, zero-dependency MCP client and generated-agent smoke test.
import {spawn} from "node:child_process";
import {createInterface} from "node:readline";
import {mkdtempSync, writeFileSync, mkdirSync, readFileSync, rmSync, copyFileSync} from "node:fs";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";

const root = mkdtempSync(join(tmpdir(), "vh-js-"));
const bin = process.env.VERBHELM_CLI || "python3";
const base = process.env.VERBHELM_CLI ? [] : ["-m", "verbhelm"];
const goal = "Profile missing values for each inventory column.";
const example = JSON.parse(readFileSync(fileURLToPath(new URL("factory.json", import.meta.url))));
const controller = new AbortController();
const timer = setTimeout(() => controller.abort(), 30000);
let sampled = 0;

async function session(extra, test) {
  const proc = spawn(bin, [...base, "factory", "serve", "--workspace", root, ...extra],
    {stdio:["pipe","pipe","inherit"], signal: controller.signal});
  const stream = createInterface({input:proc.stdout})[Symbol.asyncIterator]();
  let id = 0;
  const send = body => proc.stdin.write(JSON.stringify({jsonrpc:"2.0", ...body}) + "\n");
  async function request(method, params) {
    send({id: ++id, method, params});
    for (;;) {
      const row = await stream.next();
      assert(!row.done, "Unexpected EOF");
      const msg = JSON.parse(row.value);
      if (msg.method === "sampling/createMessage") {
        // Fixed design fixture for client sampling interoperability. No API key required.
        const task = JSON.parse(msg.params.messages[0].content.text);
        assert.equal(task.goal, example.design.goal);
        sampled++;
        send({id:msg.id,result:{role:"assistant",model:"fixture",stopReason:"endTurn",
          content:{type:"text",text:JSON.stringify(example.design)}}});
        continue;
      }
      assert.equal(msg.id, id);
      assert(!msg.error, JSON.stringify(msg.error));
      return msg.result;
    }
  }
  async function call(name, args) {
    const r = await request("tools/call", {name, arguments:args});
    assert(!r.isError, JSON.stringify(r.structuredContent));
    return r.structuredContent;
  }
  try {
    await request("initialize", {capabilities:{sampling:{}}, protocolVersion:"2025-11-25",
      clientInfo:{name:"js-acceptance",version:"1"}});
    send({method:"notifications/initialized"});
    await test(call, (await request("tools/list",{})).tools);
  } finally {
    proc.stdin.end();
  }
}

try {
  mkdirSync(join(root,"inputs"));
  writeFileSync(join(root,"inputs","inventory.csv"), "item,cost,stock\nA,11,2\nB,,5\nC,14,\n");
  writeFileSync(join(root, "CHANGELOG.md"), "# 1.0\nRelease\n");
  await session([], async (call, tools) => {
    assert(tools.some(t=>t.name==="factory_build"));
    if (!process.env.VERBHELM_PLANNER_URL) {
      const r = await call("factory_build", {goal:example.design.goal, available:["filesystem.read_text_file"]});
      assert.equal(r.status, "built");
      assert.equal(sampled, 1);
    }
    const built = await call("factory_build", {goal,agent:"inventory-quality",available:[],source:"inputs/inventory.csv"});
    assert.equal(built.status, "built");
    assert.equal(built.tests.failures.length, 0);
    assert.equal(built.output_contract.kind, "csv_missing");
    assert.equal(built.tests.semantic_probes, 5);
    const profile = await call("factory_execute", {agent:built.agent,engine:"profile"});
    assert.equal(profile.status,"completed");
    assert.deepEqual(JSON.parse(profile.output), {source:"inputs/inventory.csv",missing:{cost:1,item:0,stock:1}});
    assert.equal(profile.semantic.columns, 3);
    assert.match(profile.output, /"cost": 1/);
    assert.match(profile.output, /"stock": 1/);
    if (process.argv[2]) copyFileSync(join(root, built.package), process.argv[2]);
    console.log(JSON.stringify({tools:tools.length, agent:built.agent, tests:built.tests.total,
      package:built.sha256, flow:built.flow, output:profile.output}));
  });
  await session(["--agent","inventory-quality"], async (call, tools) => {
    assert.deepEqual(tools.map(t=>t.name), ["begin","inspect_input"]);
    const started = await call("begin", {agent:"inventory-quality",available:[]});
    const observed = await call("inspect_input", {run:started.run});
    assert.deepEqual(observed.result.missing,{cost:1,item:0,stock:1});
  });
} finally {
  clearTimeout(timer);
  rmSync(root,{force:true,recursive:true});
}
