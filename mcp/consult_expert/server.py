import sys, asyncio
from typing import Optional
from fastmcp import FastMCP
from maestro.cli_wrappers import CodexCLI, ClaudeCLI, GeminiCLI, CursorCLI


mcp = FastMCP("consult-expert")
agents = {"codex": CodexCLI(), "claude": ClaudeCLI(), "gemini": GeminiCLI(), "cursor": CursorCLI()}


@mcp.tool()
def list_experts() -> list[str]:
    """Available experts."""
    return list(agents.keys())


@mcp.tool()
def consult(role: str, question: str, target: Optional[str] = None) -> dict:
    """Ask an expert model in a specific role; auto‑pick if target is None."""

    async def _go():
        prompt = f"You are a {role}.\nAnswer concisely and propose a patch plan if relevant.\n\nQuestion:\n{question}"
        order = [target] if target in agents else ["codex", "claude", "gemini", "cursor"]
        for name in order:
            res = await agents[name].call(prompt)
            if res.ok and not res.rate_limited:
                return {"expert": name, "data": res.data}
        return {"expert": None, "data": {"text": "all experts busy"}}

    return asyncio.run(_go())


if __name__ == "__main__":
    mcp.run("stdio" if len(sys.argv) < 2 else sys.argv[1])


