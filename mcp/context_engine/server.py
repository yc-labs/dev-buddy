import sys
from pathlib import Path
from typing import List, Optional
from fastmcp import FastMCP  # FastMCP server  :contentReference[oaicite:19]{index=19}
from context_engine import core


mcp = FastMCP("context-engine")


@mcp.tool()
def index_repo(include: Optional[List[str]] = None, exclude: Optional[List[str]] = None) -> dict:
    """(Re)index the repo into local Chroma."""
    return core.index_repo(Path("."), include=include, exclude=exclude)


@mcp.tool()
def update_index(paths: List[str]) -> dict:
    """Incrementally re-index given relative file paths."""
    abs_paths = [Path(p).resolve() for p in paths]
    return core.update_index_for_files(abs_paths, Path("."))


@mcp.tool()
def retrieve(semantic_query: str, service_filter: Optional[str] = None, top_k: int = 8) -> str:
    """Return top‑k snippets formatted as Markdown."""
    hits = core.retrieve(semantic_query, top_k=top_k, service_filter=service_filter)
    buf = [f"--- RELEVANT CONTEXT: '{semantic_query}' ---"]
    for h in hits:
        meta = h["meta"]
        path = meta.get("path", "?")
        svc = meta.get("service", "?")
        buf += [f"\n[File: {path} | Service: {svc}]\n```", h["text"], "```"]
    return "\n".join(buf)[:8000]


if __name__ == "__main__":
    mcp.run("stdio" if len(sys.argv) < 2 else sys.argv[1])



