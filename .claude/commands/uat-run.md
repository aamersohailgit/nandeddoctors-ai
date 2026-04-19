---
description: "Run the UAT agent team. Scope: full (default) | smoke | backbone | no-fix. Produces docs/uat/<ts>/report.md."
argument-hint: "[scope]"
---

# /uat-run — Execute the UAT agent team

Scope argument: `$ARGUMENTS` (defaults to `full` if empty).

Dispatch the `uat-orchestrator` subagent with this exact prompt, substituting `<scope>`:

```
You are being invoked via /uat-run. Execute the full UAT workflow described
in your agent definition with these inputs:

- scope: <scope>
- run_id: (generate yourself from current UTC timestamp)

Create docs/uat/<run_id>/ immediately, then proceed through Phases 0-5.
Return the 6-10 line summary to the invoker when you're done.
```

Parse `$ARGUMENTS` as the scope. Valid values:

- (empty) → `full`
- `full`, `smoke`, `backbone`, `no-fix`

If the user passed anything else, tell them the valid options and stop.

After dispatch, print the orchestrator's summary to the user without modification.
