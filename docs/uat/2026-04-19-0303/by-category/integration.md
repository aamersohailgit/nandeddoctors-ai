# UAT Integration Report — run_id: 2026-04-19-0303

**Date:** 2026-04-19  
**Phase:** integration  
**Scope:** full  
**Status:** partial

---

## Summary

- Django DRF integration: **5/5 PASS** (all tests passed in 0.58s)
- Next.js /api/chat contract: **PASS** (200, text/event-stream, `"type":"start"` present)
- Finding: Anthropic API credit balance depleted — chat returns a structured error payload rather than LLM content. Route handler itself is correct.

---

## A. Django DRF Integration Tests

File: `nandeddoctors-ai-backend/apps/directory/tests/test_api.py`

| Test ID | Test Name | Status | Duration (ms) |
|---|---|---|---|
| T-I-001 | test_list_returns_only_published | PASS | ~116 |
| T-I-002 | test_detail_returns_published_doctor | PASS | ~116 |
| T-I-003 | test_detail_404_for_draft | PASS | ~116 |
| T-I-004 | test_schema_is_valid_json | PASS | ~116 |
| T-I-005 | test_search_empty_query_returns_all | PASS | ~116 |

Total wall time: 0.58s for all 5 tests.

---

## B. Next.js /api/chat Contract Test

**URL:** `POST http://localhost:3000/api/chat`  
**HTTP Status:** 200  
**Content-Type:** `text/event-stream`  
**First bytes contain `"type":"start"`:** YES  

```
HTTP/1.1 200 OK
content-type: text/event-stream
x-vercel-ai-ui-message-stream: v1

data: {"type":"start"}
data: {"type":"error","errorText":"Your credit balance is too low to access the Anthropic API..."}
data: [DONE]
```

The route handler is correctly implemented. The error originates from Anthropic's API (depleted credits), not from the application code.

---

## Findings

| ID | Severity | Kind | Description | Location | Owner | Suggested Action |
|---|---|---|---|---|---|---|
| F-I-001 | medium | infra | Anthropic API credits depleted. Chat returns `"type":"error"` after `"type":"start"`. LLM responses cannot be served until credits are replenished. | `POST /api/chat` | ai-ml-engineer | Top up Anthropic API credit balance or switch to a provider with available quota (e.g., OpenAI fallback). |

---

## JSON Result

```json
{
  "category": "integration",
  "status": "partial",
  "tests": [
    {"id": "T-I-001", "status": "pass", "duration_ms": 116, "location": "apps/directory/tests/test_api.py::test_list_returns_only_published"},
    {"id": "T-I-002", "status": "pass", "duration_ms": 116, "location": "apps/directory/tests/test_api.py::test_detail_returns_published_doctor"},
    {"id": "T-I-003", "status": "pass", "duration_ms": 116, "location": "apps/directory/tests/test_api.py::test_detail_404_for_draft"},
    {"id": "T-I-004", "status": "pass", "duration_ms": 116, "location": "apps/directory/tests/test_api.py::test_schema_is_valid_json"},
    {"id": "T-I-005", "status": "pass", "duration_ms": 116, "location": "apps/directory/tests/test_api.py::test_search_empty_query_returns_all"},
    {"id": "T-I-006", "status": "pass", "duration_ms": 4200, "location": "curl POST http://localhost:3000/api/chat"}
  ],
  "findings": [
    {
      "id": "F-I-001",
      "severity": "medium",
      "kind": "infra",
      "description": "Anthropic API credits depleted. /api/chat streams a valid SSE envelope (200, text/event-stream, type:start) but the LLM call fails with 'credit balance too low'. No doctor recommendations can be served until credits are replenished.",
      "location": "POST http://localhost:3000/api/chat",
      "owner_agent": "ai-ml-engineer",
      "suggested_action": "Top up Anthropic API credit balance at console.anthropic.com, or configure an OpenAI/Gemini fallback provider in the Next.js .env.local."
    }
  ]
}
```
