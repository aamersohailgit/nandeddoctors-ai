# Agent-Team Dialogue Protocol — Design

**Date:** 2026-04-19
**Status:** Approved (brainstorming)
**Author:** session via brainstorming skill
**Next step:** implementation plan via writing-plans skill

## Context

The session has been running with one orchestrator (the main Claude) doing all user-facing dialogue including domain-specific questions (Meta dashboard, Vercel config, WhatsApp signature verification, etc.). This causes three problems:

1. **Quality** — domain answers come from the orchestrator's general context, not from a specialist with the full domain skill loaded.
2. **Context preservation** — domain knowledge surfaces in conversation but never persists; future sessions start from zero.
3. **Workload split** — the orchestrator's main context bloats with details that belong inside a specialist's working set.

This design introduces a **per-phase, single-agent dialogue protocol** with a confirmable handoff and a file-based bulletin board for cross-agent context sharing.

## Decisions captured during brainstorming

| Decision | Choice | Rationale |
|---|---|---|
| Pain point being fixed | **All three** (quality + context + workload) | User confirmed D. |
| Granularity of agent ownership | **Per-phase** (single agent owns a multi-turn block until phase completes) | Per-question dispatch was too chatty; hybrid was deferred. |
| Phase trigger | **Hybrid: orchestrator proposes, user confirms** | Auto-detect was invisible (trust problem); explicit invocation was high-friction. |
| Agent inventory | **Hybrid: extend existing where natural, add new for clear gaps** | Pure new layer was over-engineered; pure reuse blurred dev-vs-dialogue roles. |

## Agent roster

### Extended (existing — add a "dialogue mode" addendum to each prompt)

| Agent | Multi-turn dialogue domains it now also owns |
|---|---|
| `devops-engineer` | Vercel deploys, Railway, env vars, custom domains, Docker compose changes |
| `backend-engineer` | Django setup walkthroughs, MFA enrollment, DPDP endpoints, migrations |
| `ai-ml-engineer` | Gemini / Anthropic provider swaps, AI SDK quirks, prompt-injection defense |
| `data-engineer` | Supabase config, pgvector setup, schema discussions |
| `qa-engineer` | Test suite walkthroughs, eval set curation |
| `security-reviewer` | Policy questions, App Review prep, DPDP audit |

### New

| Agent | Owns |
|---|---|
| `meta-business-guide` | Meta Developer dashboard, WhatsApp Cloud API config, Business Verification, App Review submissions, webhook UI walkthroughs, phone number management. **Talks to user about external Meta UI**, does NOT write code. Hands off to `devops-engineer` or `ai-ml-engineer` when implementation is required. |

## Phase lifecycle

```
1. PROPOSE (orchestrator):
   "⤴ Looks like <agent> territory. Switching now — ok?"

2. USER confirms ("yes" / "go" / "👍")

3. ORCHESTRATOR:
   - Reads .claude/context/<topic>.md
   - Dispatches <agent> with cumulative thread + the context file's contents

4. AGENT returns ONE next-step or question (one user-facing message at a time)

5. ORCHESTRATOR forwards verbatim with mandatory header:
   "[<agent-name>]: <message>"

6. USER replies

7. ORCHESTRATOR re-dispatches <agent> with the growing thread
   (steps 4-7 loop)

8. Loop until agent emits "PHASE_COMPLETE"

9. AGENT updates .claude/context/<topic>.md with new findings (append, never delete)
   and returns the COMPLETE marker + a 3-5 line summary

10. ORCHESTRATOR surfaces:
    "⤴ Phase done. Back to me as orchestrator. What's next?"
```

### Hard rules

- The orchestrator is a **pure relay** during a phase. Does not paraphrase the agent's questions, does not interpret user answers, does not answer domain questions itself.
- The bracketed `[<agent-name>]:` prefix is **mandatory** so the user always knows who's talking.
- User can break out anytime by typing `/exit-phase` — orchestrator drops the agent and emits a "where we left off" summary.
- If the orchestrator answers a domain question itself mid-phase or forgets the prefix, that is a bug — the user should call it out.
- One escape hatch: if the user prefixes with `quick answer:`, the orchestrator can answer without spinning up an agent (low-friction shortcut for trivial questions).

## Context-sharing protocol

### Bulletin-board model

Each domain gets one file under `.claude/context/`:

| File | Owner agent | Holds |
|---|---|---|
| `whatsapp-config.md` | `meta-business-guide` | App ID, phone-number IDs, WABA IDs, webhook URL, env-var NAMES (not values), what's wired vs not, Meta dashboard quirks discovered |
| `vercel-deploys.md` | `devops-engineer` | Project links, prod URL, env-var names per env, last successful deploy SHA, gotchas (Standard Protection, etc.) |
| `supabase-config.md` | `data-engineer` | Project IDs, pooler vs direct URLs, schema state, RLS notes |
| `gemini-provider.md` | `ai-ml-engineer` | Model name, env vars, known failure modes (credit exhaustion, rate limits) |
| `django-ops.md` | `backend-engineer` | MFA enrollment recipe, DPDP endpoints in use, migration log |

### File rules

- **Read on dispatch start.** Each phase agent reads its own context file as the first action so it inherits past sessions' findings.
- **No writes during phase.** Reference only.
- **Write at PHASE_COMPLETE.** Append new findings, never delete past ones.
- **Cross-agent reads allowed.** `meta-business-guide` reads `vercel-deploys.md` to know the prod URL.
- **Cross-agent writes forbidden.** Each file has exactly one owner.
- **Never persist secrets.** Only var NAMES go in these files. Values stay in `.env*` (gitignored).

### Updates to existing infrastructure

- `MEMORY.md` keeps the index — one line per context file with owner.
- `handoff-log.md` keeps cross-phase summaries (existing infrastructure, light reuse).

## Trigger UX

### Phase start
```
You: "ok let me wire WhatsApp now"
Me:  ⤴ This is meta-business-guide territory. Switching now — ok?
You: yes
Me:  [meta-business-guide]: <agent's first question>
```

### Mid-phase
```
You: <reply>
Me:  [meta-business-guide]: <next question or step>
```

### Phase end
```
Me:  [meta-business-guide]: PHASE_COMPLETE
     <3-5 line summary of what was accomplished>
     Updated .claude/context/whatsapp-config.md.

⤴ Phase done. Back to me as orchestrator. What's next?
```

### Break-out
```
You: /exit-phase
Me:  ⤴ Dropping meta-business-guide. Where you left off:
     <bullet list of state>
     We'll resume from here next time. What now?
```

### Cross-domain handoff during a phase
```
Me: [meta-business-guide]: NEEDS_HANDOFF: devops-engineer
    <reason: e.g., need new Vercel env var pushed before continuing>
Me: ⤴ meta-business-guide needs devops-engineer to set an env var. Switching to
   devops-engineer for one round-trip, then back. Ok?
You: yes
Me: [devops-engineer]: <one-shot question or action>
You: <reply>
Me: [devops-engineer]: PHASE_COMPLETE (one-shot)
   <result>
Me: ⤴ Back to meta-business-guide.
   [meta-business-guide]: <continues>
```

No nesting beyond two levels.

## Risks + deliberate cuts

| Risk | Mitigation |
|---|---|
| **Latency** — each user reply adds ~5-10 s of subagent dispatch time | Acceptable for guided dashboard work. Revisit if it feels sluggish. |
| **Re-dispatch context bloat** — cumulative thread grows on every turn | Cap at ~30 turns; agent's first action above that is to summarize prior into a "context-so-far" block, drop raw history. |
| **Mis-route** — orchestrator detects wrong domain | The "propose, confirm" gate makes this visible. User overrides. |
| **Phase deadlock** — agent doesn't know when to declare PHASE_COMPLETE | Each agent's prompt MUST include explicit success criteria + a "when in doubt, end the phase" rule. |
| **Cross-session staleness** — context file reflects last session, not current reality | Phase agent's first action is to verify critical state (e.g., `vercel ls` for `devops-engineer`) before trusting the file. |
| **Two phases at once** | Resolved via `NEEDS_HANDOFF` protocol above. No nesting beyond depth 2. |

### Out of scope (explicitly NOT building)

- Real shared in-memory state between agents (impossible in Claude Code's model).
- Auto-detect-without-confirm (rejected during brainstorming).
- Per-question micro-dispatches (rejected during brainstorming).
- A unified "router agent" sitting in front of the orchestrator (overkill for current scale).
- Cross-agent direct messaging (everything goes through the orchestrator).

## Success criteria

1. The orchestrator can dispatch any of the 7 phase-capable agents (6 extended + 1 new) and relay multi-turn dialogue without paraphrasing.
2. A user invoking the same phase agent in a second session sees evidence the agent inherited prior findings (e.g., "I see from `whatsapp-config.md` that the webhook is already at the production URL — confirming…").
3. `/exit-phase` works mid-phase and produces a usable "where we left off" summary.
4. `NEEDS_HANDOFF` between two agents (e.g., `meta-business-guide` → `devops-engineer` for env var → back) executes without state loss.
5. `quick answer:` prefix lets the orchestrator answer trivial questions without spinning up an agent.
6. No secrets ever land in `.claude/context/` files (verified by a hook or manual review).

## What this does NOT change

- Existing UAT agent system (`uat-orchestrator` + 5 runners + `uat-whatsapp-tester`) keeps working as-is. Those run fully autonomous test cycles, not user-facing dialogue.
- Existing `solution-architect` agent stays — it remains the meta-router for "I don't know what kind of work this is" requests.
- Existing skills (`whatsapp-cloud-api`, `dpdp-india-compliance`, etc.) stay attached to whichever agents already invoke them.
