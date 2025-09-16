import re, subprocess
from pathlib import Path
from typing import List


def apply_unified_patch(patch_text: str, cwd: Path) -> bool:
    m = re.search(r"BEGIN_PATCH(.*?)END_PATCH", patch_text, re.S)
    if not m:
        return False
    patch = m.group(1)
    p = subprocess.run(
        ["git", "apply", "-p0", "-v"],
        input=patch,
        text=True,
        cwd=str(cwd),
        capture_output=True,
    )
    return p.returncode == 0


def get_last_commit_files(repo_dir: Path) -> List[Path]:
    p = subprocess.run(
        ["bash", "-lc", "git diff-tree --no-commit-id --name-only -r HEAD"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
    )
    return [repo_dir / Path(line.strip()) for line in p.stdout.splitlines() if line.strip()]



