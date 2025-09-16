import os, shutil, subprocess, yaml
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(os.environ.get("REPO_DIR", ".")).resolve()
CONF = ROOT / "maestro.yaml"


@dataclass
class StageResult:
    ok: bool
    cmd: str
    stdout: str
    stderr: str


def _run(cmd: str, cwd: Path) -> StageResult:
    p = subprocess.run(["bash", "-lc", cmd], cwd=str(cwd), capture_output=True, text=True)
    return StageResult(p.returncode == 0, cmd, p.stdout[-100000:], p.stderr[-100000:])


def _load() -> Dict:
    return yaml.safe_load(CONF.read_text())


def impacted_services(files: List[Path]) -> List[str]:
    conf = _load()["services"]
    names = set()
    for name, svc in conf.items():
        base = ROOT / svc["path"]
        for f in files:
            try:
                f.relative_to(base)
                names.add(name)
                break
            except ValueError:
                continue
    return list(names)


def run_lint(service: str) -> StageResult:
    svc = _load()["services"][service]
    return _run(svc["lint"], ROOT / svc["path"])


def run_build(service: str) -> StageResult:
    svc = _load()["services"][service]
    return _run(svc["build"], ROOT / svc["path"])


def run_tests(service: str, kind: str = "unit") -> StageResult:
    svc = _load()["services"][service]
    test_cmd = svc["test"].get(kind)
    if not test_cmd:
        return StageResult(True, f"echo 'no {kind} tests'", "no tests configured", "")
    return _run(test_cmd, ROOT / svc["path"])


def secret_scan(paths: List[Path]) -> StageResult:
    # Run if trufflehog or ggshield is installed
    changed = " ".join(f"'{str(p)}'" for p in paths)
    if shutil.which("trufflehog"):
        return _run(f"trufflehog filesystem --no-update {changed}", ROOT)
    if shutil.which("ggshield"):
        return _run(f"ggshield secret scan path {changed}", ROOT)
    return StageResult(True, "echo 'secret scan skipped'", "no scanner found", "")


def gate_services(services: List[str]) -> Tuple[bool, Dict[str, Dict[str, StageResult]]]:
    all_ok = True
    results: Dict[str, Dict[str, StageResult]] = {}
    for s in services:
        results[s] = {}
        for stage, fn in [
            ("lint", run_lint),
            ("build", run_build),
            ("test_unit", lambda x: run_tests(x, "unit")),
            ("test_integration", lambda x: run_tests(x, "integration")),
        ]:
            r = fn(s)
            results[s][stage] = r
            all_ok = all_ok and r.ok
    return all_ok, results



