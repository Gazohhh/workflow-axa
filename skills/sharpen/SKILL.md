---
name: sharpen
description: "Deepen a task and rewrite the prompt on explicit /sharpen only."
disable-model-invocation: true
---

Keep this command read-only. Work in chat from the user's task and available primary materials. If the task is missing, ask for it. If the user also requested `/reframe`, use its vocabulary first and return one combined rewrite.

Apply [the method](METHOD.md). Show the four findings in order, then give one self-contained prompt the user can paste into a new session. Stop there. Do not execute the prompt, run prototypes, delegate, edit files or create task records.
