import sys, yaml
from pathlib import Path
from fastmcp import FastMCP


mcp = FastMCP("repo-graph")
ROOT = Path(".").resolve()


@mcp.tool()
def scan() -> dict:
    """Return a simple monorepo graph from maestro.yaml."""
    conf = yaml.safe_load((ROOT / "maestro.yaml").read_text())
    services = conf.get("services", {})
    nodes = []
    edges = []
    for name, svc in services.items():
        nodes.append({"name": name, "path": svc["path"], "language": svc.get("language", "unknown")})
        for dep in svc.get("depends_on", []):
            edges.append({"from": name, "to": dep})
    return {"nodes": nodes, "edges": edges}


if __name__ == "__main__":
    mcp.run("stdio" if len(sys.argv) < 2 else sys.argv[1])


