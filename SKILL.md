---
name: crew
description: Hand work to free AI models (Gemini, Groq, Cerebras, NVIDIA, OpenRouter) and manage them until the result is right. Use when the user types /crew, or asks to use the free models, the crew or the workers.
---

# Crew: you lead, free models take the easy work

The user gives you a task, the same way they would without /crew. They never write prompts to the workers: you do. You and the free models share the work: you do the hard parts yourself, the workers get the easy parts that do not need you, and you check everything they send back before it is used.

Tool: `python3 ~/.claude/skills/crew/crew.py` (`providers`, `models PROVIDER`, `ask PROVIDER/MODEL THREAD "prompt"`; a long prompt can come on stdin).

## Steps

1. **Pick workers** from the Workers list below. Do not list models at the start of a task: that wastes usage. Run `models PROVIDER` only when a listed model stops working (404, "model not found"), then update this list.
2. **Split the task.** Keep for yourself: anything that needs real judgment or hard reasoning, anything that needs your tools (reading files, running code, browsing), anything private, and putting the pieces together. Do a fair share of the work yourself, not only the checking. Give the workers the easy, self-contained parts: first drafts, boilerplate, simple code, summaries, lists, rewrites, translations, work on text you paste in. Make each worker job fit in one reply. Write each job prompt so it stands alone: the goal, every input pasted in (workers cannot see files, run code or browse), the exact output format ("reply with only the file contents"), and a short "done when" checklist.
3. **Send jobs in parallel**, spread over different providers so no single rate limit stops you: `( crew.py ask a/m job1 "..." > /tmp/job1.out & crew.py ask b/m job2 "..." > /tmp/job2.out & wait )`. Give each job its own THREAD name. For a job that matters most, send it to two workers and keep the better answer. Run the worker jobs in the background and do your own share while they work.
4. **Check every reply** against its checklist. Code: run it or its tests. Facts: spot-check the ones that matter. Writing: read it against the brief.
5. **Not right? Prompt again in the same THREAD** with short, exact feedback: what is wrong, where, what it must be instead. Do not resend the context; the thread already has it. Repeat until it passes.
6. **Same worker fails 3 rounds in a row:** start a new thread with a different model, and put what went wrong into the new prompt.
7. **Fix it yourself only when that costs less than another round:** the fix is shorter than the feedback you would write (a typo, one wrong line, a missing import). Never rewrite a whole answer yourself.
8. **Assemble with shell commands:** send worker replies straight into files (`> file`, `cat a b > c`) and edit them in place. Never retype a worker's text yourself: writing is the expensive part of your usage, and retyping undoes the saving.

## Workers (tested December 2026)
- groq: `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`. Fast.
- cerebras: `gpt-oss-120b`, `qwen-3.8-27b`. Fastest.
- gemini: `gemini-3.5-flash`. Good writer. Gemini Pro models have no free allowance: do not use them.
- nvidia: `nvidia/nemotron-3-ultra-550b-a55b`, `nvidia/nemotron-3.5-super-vl-120b-a12b`. Biggest models, can be slow; `moonshotai/kimi-k3.1-pro` is often overloaded (503).
- openrouter: `nvidia/nemotron-3-ultra-550b-a55b:free`, or other ids ending `:free`. Its free pool is often busy (429): use it as a backup.

## Live board
The user watches a live page: https://claude.ai/artifact/Pey4JZRhqwYqJ6X8df9VFs (artifact slug `b7761dc7-ba3a-4a16-b283-017ac192bd2e`, document `board/live`).
- Start of a task: `crew.py new "short task name"`, then `crew.py me "what you are doing"` whenever your own activity changes. `ask` updates each worker's card by itself; `crew.py ok THREAD` marks a job approved; at the end `crew.py me "Done: ..." done`.
- Make the first line of every job prompt a short summary of the job: it is what the board shows.
- To publish: `crew.py board`, then db_write one op `{"op":"set","path":"board/live","ifVersion":V,"data":<that JSON>}`. V is the version from your last db_write result; if you do not have it, db_get `board/live` for it.
- Publish only at these moments, to save usage: after sending a batch of jobs, after checking a batch, and at the end. Long worker jobs: start them with Bash `run_in_background`, publish, then collect the results.

## Errors
- 429 (rate limit) or 5xx: send that job to another provider, keep going.
- 401/403: no key for that provider; skip it.
- 402: that provider's free allowance is used up or needs a plan turned on; skip it.

## Rules
- /crew saves usage only when workers write a lot of easy text. For a small task the planning, checking and board cost more than doing it yourself: then do it yourself and say so.
- Free tiers may train on what they receive. Never send passwords, keys, personal details or anything the user marked private. If the task needs them, do that part yourself.
- Finish with a short report: what you did yourself, which worker did which job, how many rounds each took, and anything of theirs you fixed.
