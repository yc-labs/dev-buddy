import asyncio, json, re, subprocess, time, shutil
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


def _run(cmd: List[str], stdin: Optional[str] = None, timeout: int = 900) -> Tuple[str, str, int]:
    try:
        p = subprocess.run(cmd, input=stdin, text=True, capture_output=True, timeout=timeout)
        return p.stdout, p.stderr, p.returncode
    except FileNotFoundError:
        return "", f"command not found: {cmd[0]}", 127


@dataclass
class Result:
    ok: bool
    data: Dict
    raw: str
    rate_limited: bool = False


class BaseCLI:
    name: str
    base_cmd: List[str]
    json_args: List[str]
    rate_re = re.compile(r"(rate limit|reset in|available again at|too many requests)", re.I)

    def __init__(self):
        self.available_at = 0.0

    async def call(
        self,
        prompt: str,
        extra: Optional[List[str]] = None,
        stdin: Optional[str] = None,
        timeout: int = 600,
    ) -> Result:
        if time.time() < self.available_at:
            return Result(False, {}, f"{self.name} cooling down", True)
        cmd = self.base_cmd + (extra or []) + self.json_args
        if shutil.which(cmd[0]) is None:
            return Result(False, {"text": f"{cmd[0]} not installed"}, f"{cmd[0]} not found", False)
        out, err, rc = await asyncio.to_thread(_run, cmd, stdin or prompt, timeout)
        raw = (out or "") + (err or "")
        if self.rate_re.search(raw):
            self.available_at = time.time() + 180
            return Result(False, {}, raw, True)
        try:
            data = json.loads(out) if out.strip().startswith(("{", "[")) else {"text": out or err}
            return Result(rc == 0 or bool(data), data, raw, False)
        except json.JSONDecodeError:
            return Result(rc == 0, {"text": out or err}, raw, False)


class CodexCLI(BaseCLI):
    """GPT‑5 High (your Codex CLI). If flags differ in your local CLI, set env MAESTRO_CODEX_ARGS."""

    name = "codex"
    base_cmd = ["codex", "-p"]
    json_args = ["--output-format", "json"]


class ClaudeCLI(BaseCLI):
    """Claude Code headless JSON. Docs: --output-format json, hooks, MCP.  :contentReference[oaicite:7]{index=7}"""

    name = "claude"
    base_cmd = ["claude", "-p"]
    json_args = ["--output-format", "json"]


class GeminiCLI(BaseCLI):
    """Gemini CLI (open‑source, ReAct, MCP).  :contentReference[oaicite:8]{index=8}"""

    name = "gemini"
    base_cmd = ["gemini", "-p"]
    json_args = ["--output-format", "json"]


class CursorCLI(BaseCLI):
    """Cursor Agent headless/print + JSON.  :contentReference[oaicite:9]{index=9}"""

    name = "cursor"
    base_cmd = ["cursor-agent", "-p", "--print"]
    json_args = ["--output-format", "json"]


