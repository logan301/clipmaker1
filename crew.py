#!/usr/bin/env python3
"""Hand work to free AI models. Claude uses this from the /crew skill.

  crew.py providers                           list providers and where to get a free key
  crew.py models PROVIDER                     list that provider's model ids
  crew.py ask PROVIDER/MODEL THREAD [PROMPT]  send PROMPT (or stdin) in conversation THREAD, print the reply
  crew.py new "TASK"                          start a fresh board for a new task
  crew.py me "WHAT I'M DOING" [done]          show Claude's own work on the board
  crew.py ok THREAD                           mark a worker's job as approved
  crew.py board                               print the board as JSON (Claude copies it to the live page)

A THREAD keeps the whole conversation, so a follow-up prompt only needs the feedback, not the context again.
"""
import json, os, shutil, sys, time, urllib.error, urllib.request
from pathlib import Path

# name: (OpenAI-compatible base URL, env var with the key, where to get a free key)
PROVIDERS = {
    "gemini":      ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY", "aistudio.google.com/apikey"),
    "groq":        ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "console.groq.com/keys"),
    "cerebras":    ("https://api.cerebras.ai/v1", "CEREBRAS_API_KEY", "cloud.cerebras.ai"),
    "openrouter":  ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "openrouter.ai/keys (free models end in :free)"),
    "mistral":     ("https://api.mistral.ai/v1", "MISTRAL_API_KEY", "console.mistral.ai/api-keys"),
    "github":      ("https://models.github.ai/inference", "GITHUB_MODELS_TOKEN", "github.com/settings/personal-access-tokens (models: read)"),
    "huggingface": ("https://router.huggingface.co/v1", "HF_TOKEN", "huggingface.co/settings/tokens"),
    "nvidia":      ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY", "build.nvidia.com"),
}
MODELS_URL = {"github": "https://models.github.ai/catalog/models"}  # GitHub lists models outside its API base
THREADS = Path.home() / ".crew"
BOARD = THREADS / "board"  # one file per job, so workers running in parallel never overwrite each other


def mark(job, **fields):
    BOARD.mkdir(parents=True, exist_ok=True)
    f = BOARD / f"{job}.json"
    rec = json.loads(f.read_text()) if f.exists() else {"job": job}
    rec.update(fields, at=int(time.time()))
    f.write_text(json.dumps(rec))


def board():
    recs = [json.loads(f.read_text()) for f in sorted(BOARD.glob("*.json"))] if BOARD.exists() else []
    task = BOARD / "task.txt"
    return {"task": task.read_text() if task.exists() else "",
            "agents": sorted(recs, key=lambda r: r["job"] != "claude")}  # Claude first


def call(provider, url, body=None):
    key = os.environ.get(PROVIDERS[provider][1]) or "placeholder"  # in a Claude cloud session the network proxy swaps in the saved key
    req = urllib.request.Request(url, data=body and json.dumps(body).encode(), headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "User-Agent": "crew/1.0"})  # some providers block Python's default user agent
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"{provider} error {e.code}: {e.read().decode(errors='replace')[:500]}")
    except urllib.error.URLError as e:
        sys.exit(f"{provider} unreachable: {e.reason}")


def ask(target, thread, prompt):
    provider, model = target.split("/", 1)
    f = THREADS / f"{thread}.json"
    msgs = json.loads(f.read_text()) if f.exists() else []
    msgs.append({"role": "user", "content": prompt})
    mark(thread, agent=target, status="working", round=sum(m["role"] == "user" for m in msgs),
         doing=msgs[0]["content"].strip().split("\n")[0][:100], note="")
    try:
        r = call(provider, PROVIDERS[provider][0] + "/chat/completions", {"model": model, "messages": msgs})
    except SystemExit as e:
        mark(thread, status="error", note=str(e)[:120])
        raise
    reply = r["choices"][0]["message"].get("content") or ""
    msgs.append({"role": "assistant", "content": reply})
    THREADS.mkdir(exist_ok=True)
    f.write_text(json.dumps(msgs, indent=1))  # saved only after a reply, so a failed call leaves the thread as it was
    mark(thread, status="check", note=f"replied ({len(reply)} characters)")
    print(reply)


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["help"]
    if cmd == "providers":
        for name, (_, env, signup) in PROVIDERS.items():
            print(f"{name:12} key: {env:20} get one: {signup}")
    elif cmd == "models":
        r = call(args[0], MODELS_URL.get(args[0], PROVIDERS[args[0]][0] + "/models"))
        for m in r["data"] if isinstance(r, dict) else r:
            print(m["id"])
    elif cmd == "new":
        shutil.rmtree(BOARD, ignore_errors=True)
        BOARD.mkdir(parents=True)
        (BOARD / "task.txt").write_text(args[0])
    elif cmd == "me":
        mark("claude", agent="claude", status=args[1] if len(args) > 1 else "working", doing=args[0])
    elif cmd == "ok":
        mark(args[0], status="approved")
    elif cmd == "board":
        print(json.dumps(board()))
    elif cmd == "ask":
        ask(args[0], args[1], args[2] if len(args) > 2 else sys.stdin.read())
    else:
        print(__doc__)
