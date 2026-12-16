---
name: blast-radius
description: "Investigate \"what could this change break?\" for a symbol, proposed change or diff."
---

# Blast radius

## Impact questions

A direct impact question skips the two axes. Follow [BLAST-RADIUS.md](BLAST-RADIUS.md) alone: no two-axis review, report only, no edits and no task records.

During planning return the safety assumptions and checks to the caller. During review prove each against the actual diff, including combined worker changes. Reopen invalid assumptions. If the boundary is local, show the trace. Leave unsupported claims unproven.
