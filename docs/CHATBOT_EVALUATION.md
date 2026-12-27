# Chatbot routing and validation

## 120-question source-selection catalog

The question catalog is in [`backend/tests/fixtures/chatbot_question_catalog.json`](../backend/tests/fixtures/chatbot_question_catalog.json). Each question has an expected evidence source and missing-data behavior. The source router was run against all 120 entries, including Tamil and common misspellings; all expected sources were selected.

| Category | Cases | Pass |
|---|---:|---:|
| Road intelligence | 10 | 10 |
| Traffic analytics | 10 | 10 |
| Distance and travel | 10 | 10 |
| Traffic prediction | 10 | 10 |
| Accident and safety | 10 | 10 |
| Weather and traffic | 10 | 10 |
| Vehicle intelligence | 10 | 10 |
| Traffic rules and knowledge | 10 | 10 |
| Traffic management | 10 | 10 |
| Data science | 10 | 10 |
| Tamil source routing | 10 | 10 |
| Common misspellings | 10 | 10 |
| **Total** | **120** | **120** |

This verifies evidence-source selection, not 120 live LLM generations. The regression test is `test_chat_source_router_covers_question_catalog` in `backend/tests/test_09_ai.py`.

## Live 422 regression check

Sent a real chat request containing nested route-card metadata in conversation history, which previously failed schema validation with HTTP 422.

- **Expected:** HTTP 200; route-card metadata is removed from LLM history, the follow-up retains the prior origin/destination, and no distance is invented when routing is unavailable.
- **Actual:** HTTP 200; `route_info.status` was `unavailable`; the response said Google Routes was not configured and gave no distance or ETA.
- **Result:** PASS.
- **Actual answer:** "Route lookup is unavailable because Google Routes is not configured in the backend environment, so I cannot provide alternative routes, distances, or ETAs for Coimbatore to Chennai."

The UI now sends only each message's `role` and `content`. The backend also accepts and strips extra history metadata. Unsupported image MIME types are rejected in the UI before submitting a request. FastAPI 422 validation details are rendered as field-specific messages.

Live traffic/weather APIs and an official government regulations source are not configured. The chatbot reports those limits instead of presenting historical data or curated general knowledge as current official facts. A live routing-provider request was not made.

