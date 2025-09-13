import argparse, asyncio, json, os, subprocess, textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from maestro.cli_wrappers import CodexCLI, ClaudeCLI, GeminiCLI, CursorCLI
from maestro.utils import apply_unified_patch, get_last_commit_files
from maestro import gates
from context_engine import core as ctx


REPO = Path(os.environ.get("REPO_DIR", ".")).resolve()
WORKTREES = REPO / ".worktrees"
WORKTREES.mkdir(exist_ok=True)
VISION = REPO / "VISION.md"
PLAN_JSON = REPO / "plan.json"

# Weighted synth (your GPT‑5 High is unlimited → highest weight)
COUNCIL_WEIGHTS = {"codex": 0.45, "claude": 0.25, "gemini": 0.20, "cursor": 0.10}


async def _git(cmd: str, cwd: Path = REPO) -> Tuple[int, str, str]:
    p = subprocess.run(["bash", "-lc", cmd], cwd=str(cwd), capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def _branch_dir(branch: str) -> Path:
    return WORKTREES / branch.replace("/", "-")


async def _worktree(branch: str) -> Path:
    wt = _branch_dir(branch)
    wt.mkdir(exist_ok=True)
    await _git(f"git worktree add {wt} -B {branch}", REPO)  # idempotent  :contentReference[oaicite:10]{index=10}
    return wt


async def council(vision: str) -> Dict:
    agents = [CodexCLI(), ClaudeCLI(), GeminiCLI(), CursorCLI()]
    prompts = {
        "codex": f"Plan milestones/tasks for:\n{vision}\nReturn JSON with milestones:[{{title, tasks:[{{id,title,service}}]}}], risks, accept.",
        "claude": f"Architectural & test strategy for:\n{vision}\nReturn the same JSON schema.",
        "gemini": f"Cross-service risks & security for:\n{vision}\nReturn the same JSON schema.",
        "cursor": f"Repo-aware edit plan per service for:\n{vision}\nReturn the same JSON schema.",
    }
    proposals = []
    for a in agents:
        r = await a.call(prompts[a.name])
        if r.ok and not r.rate_limited:
            proposals.append((a.name, r.data))
    merged = {"sources": [n for n, _ in proposals], "milestones": []}
    # Simple weighted merge on milestone titles
    scores, bucket = {}, {}
    for name, plan in proposals:
        for m in (plan.get("milestones") or []):
            key = (m.get("title") or "").strip().lower()
            scores[key] = scores.get(key, 0.0) + COUNCIL_WEIGHTS.get(name, 0.0)
            bucket.setdefault(key, m)
    merged["milestones"] = [bucket[k] for k, _ in sorted(scores.items(), key=lambda kv: kv[1], reverse=True)]
    PLAN_JSON.write_text(json.dumps(merged, indent=2))
    return merged


EXEC_PROMPT = """You are a careful coder. Apply **small** safe changes.

TASK:
{task_json}

Before editing, use the snippets below (from a local RAG) as context.

CONTEXT:
{context}

Now produce a valid unified diff between lines:
BEGIN_PATCH
*** your diff ***
END_PATCH
"""


async def _lmstudio_chat(prompt: str) -> str:
    import requests

    url = "http://localhost:1234/v1/chat/completions"
    body = {"model": "qwen3-coder", "messages": [{"role": "user", "content": prompt}], "temperature": 0.2}
    r = requests.post(url, json=body, timeout=180)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _context_for(service: str, title: str) -> str:
    hits = ctx.retrieve(f"{title}", top_k=8, service_filter=service)
    buf = []
    for h in hits:
        p = h["meta"]["path"]
        buf += [f"[{p}]\n```", h["text"], "```"]
    return "\n".join(buf)[:8000]


async def implement(open_pr: bool = False):
    plan = json.loads(PLAN_JSON.read_text())
    for ms in plan.get("milestones", []):
        for t in (ms.get("tasks") or []):
            service = t.get("service") or "unknown"
            branch = f"feat/{t.get('id','task')}"
            wt = await _worktree(branch)

            # context (local RAG)  :contentReference[oaicite:11]{index=11}
            context_md = _context_for(service, t.get("title", ""))

            # ask local executor (LM Studio / Qwen) for a patch
            content = await _lmstudio_chat(
                EXEC_PROMPT.format(
                    task_json=json.dumps(t, indent=2),
                    context=context_md,
                )
            )
            if not apply_unified_patch(content, wt):
                # retry once with an explicit failure notice
                content2 = await _lmstudio_chat(
                    EXEC_PROMPT.format(task_json=json.dumps(t, indent=2), context=context_md)
                    + "\nPatch failed to apply — output a valid unified diff only."
                )
                if not apply_unified_patch(content2, wt):
                    print(f"[{branch}] could not apply patch; skipping")
                    continue

            # stage & commit (before running gates we commit to capture files cleanly)
            await _git("git add -A", wt)
            await _git(f"git commit -m 'feat({service}): {t.get('title','task')}'", wt)

            # determine impacted services from last commit
            changed = get_last_commit_files(wt)
            impacted = gates.impacted_services(changed)
            all_ok, results = gates.gate_services(impacted)
            sec = gates.secret_scan(changed)

            if not all_ok or not sec.ok:
                print(f"[{branch}] gates failed; leaving worktree for manual fix")
                # Optionally consult experts via CLIs here (Claude/Gemini) using the failing logs
                continue

            # push & PR if asked
            if open_pr:
                await _git("git push -u origin HEAD", wt)
                # Create PR with gh CLI (prints URL)  :contentReference[oaicite:12]{index=12}
                body = textwrap.dedent(
                    f"""
                ## Task
                {t.get('title')}

                ## Services
                {', '.join(impacted) or service}

                ## Gates
                All green.
                """
                )
                subprocess.run(
                    [
                        "gh",
                        "pr",
                        "create",
                        "--title",
                        f"{branch}",
                        "--body",
                        body,
                        "--head",
                        branch,
                        "--base",
                        "main",
                    ],
                    cwd=str(wt),
                )
            # Incremental RAG reindex for changed files
            ctx.update_index_for_files(changed, wt)
    print("Implementation complete.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "implement"])
    ap.add_argument("--vision")
    ap.add_argument("--open-pr", action="store_true")
    args = ap.parse_args()

    if args.cmd == "plan":
        vision = args.vision or (VISION.read_text() if VISION.exists() else "Fill VISION.md")
        asyncio.run(council(vision))
        print(f"Wrote {PLAN_JSON}")
    elif args.cmd == "implement":
        asyncio.run(implement(open_pr=args.open_pr))


if __name__ == "__main__":
    main()


