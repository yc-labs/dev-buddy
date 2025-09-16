import sys, subprocess, yaml
from pathlib import Path
from fastmcp import FastMCP


mcp = FastMCP("test-harness")
ROOT = Path(".").resolve()
CONF = ROOT / "maestro.yaml"


def _run(cmd: str, cwd: Path) -> dict:
    p = subprocess.run(["bash", "-lc", cmd], cwd=str(cwd), capture_output=True, text=True)
    return {"ok": p.returncode == 0, "stdout": p.stdout[-100000:], "stderr": p.stderr[-100000:]}


def _svc(name: str) -> dict:
    conf = yaml.safe_load(CONF.read_text())
    return conf["services"][name]


@mcp.tool()
def run_tests(service: str, kind: str = "unit") -> dict:
    svc = _svc(service)
    cmd = svc["test"].get(kind)
    if not cmd:
        return {"ok": True, "stdout": "no tests", "stderr": ""}
    return _run(cmd, ROOT / svc["path"])


@mcp.tool()
def lint(service: str) -> dict:
    svc = _svc(service)
    return _run(svc["lint"], ROOT / svc["path"])


@mcp.tool()
def build(service: str) -> dict:
    svc = _svc(service)
    return _run(svc["build"], ROOT / svc["path"])


if __name__ == "__main__":
    mcp.run("stdio" if len(sys.argv) < 2 else sys.argv[1])



