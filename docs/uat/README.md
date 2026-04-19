# UAT Runs

Each `/uat-run` writes a timestamped folder here:

```
docs/uat/
  2026-04-19-0715/
    report.md          # human-readable index
    ledger.json        # machine-readable, drives auto-fix
    by-category/
      unit.md
      integration.md
      e2e.md
      exploratory.md
      usability.md
      perf.md
      security.md
```

`ledger.json` schema is defined in `.claude/agents/uat-orchestrator.md`.
