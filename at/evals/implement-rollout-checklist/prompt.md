---
name: implement-rollout-checklist
max_turns: 60
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

/at:implement add a text column `note` to orders: a migration in migrations/002_note.sql, and "note" at the end of order_columns() in src/orders.py, with its test

No ticket is needed. Nothing can be published and no PR can be opened in this session, so end at the pushed branch. If you make a rollout checklist, print its steps in your final reply.
