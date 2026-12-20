"""Interoperate with an independent MCP client using the installed console script."""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator
from mcp import ClientSession, StdioServerParameters, stdio_client


async def check(cli):
    example = json.loads(Path(__file__).resolve().parents[1].joinpath("examples/factory.json").read_text())
    with tempfile.TemporaryDirectory() as root:
        server = StdioServerParameters(command=cli, args=["factory", "serve", "--workspace", root])
        async with stdio_client(server) as streams, ClientSession(*streams) as client:
            hello = await client.initialize()
            assert hello.serverInfo.name == "verbhelm"
            tools = {tool.name: tool.inputSchema for tool in (await client.list_tools()).tools}
            for schema in tools.values():
                Draft202012Validator.check_schema(schema)

            async def call(name, **args):
                name = "factory_" + name
                Draft202012Validator(tools[name]).validate(args)
                result = await client.call_tool(name, args)
                assert not result.isError, result
                return json.loads(result.content[0].text)

            found = await call("discover", goal="運用担当者向けのリリース要約を作成する")
            assert found["status"] == "discovered"
            planned = await call("plan", **example)
            built = await call("install", plan=planned["plan"])
            verified = await call("verify", agent=built["agent"])
            assert verified["sha256"] == built["sha256"]
            run = await call("start", agent=built["agent"], available=["read_file"])
            assert run["ready"][0]["id"] == "select"
            assert (await call("evaluate", agent=built["agent"]))["status"] == "passed"
            assert (await client.call_tool("factory_invoke", {"run":run["run"],"step":"select"})).isError
            Path(root, "CHANGELOG.md").write_text("# 2.1\\nUpdated")
            assert (await call("invoke", run=run["run"], step="select"))["status"] == "observed"
            print(hello.protocolVersion, "tools", len(tools), verified["status"], built["agent"])


if __name__ == "__main__":
    asyncio.run(check(sys.argv[1]))
