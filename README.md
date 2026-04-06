# LLM Response Quality Evaluator

An evaluation service for a voice AI healthcare platform that uses the "LLM-as-Judge" pattern to score, compare, and improve LLM-generated responses. Built for Blooming Health's elderly care voice agents.

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Project Structure — File by File](#project-structure--file-by-file)
3. [API Endpoints](#api-endpoints)
4. [How the Evaluation Works](#how-the-evaluation-works)
5. [Configuration](#configuration)
6. [Error Handling](#error-handling)
7. [Caching](#caching)
8. [Running Tests](#running-tests)
9. [Design Decisions](#design-decisions)
10. [Trade-offs](#trade-offs)
11. [What I'd Improve With More Time](#what-id-improve-with-more-time)
12. [Assumptions](#assumptions)

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set your OpenAI API key (pick one method)
export OPENAI_API_KEY=sk-...          # Linux/Mac
set OPENAI_API_KEY=sk-...             # Windows CMD
# Or create a .env file with: OPENAI_API_KEY=sk-...

# 3. Run the server
uvicorn main:app --reload

# 4. Open the interactive docs
# http://localhost:8000/docs
```

---

## Project Structure — File by File

```
llm-response-evaluator/
├── main.py                   # App entry point
├── config.py                 # All settings and configuration
├── sample_data.py            # 3 test cases for evaluation
├── run_demo.py               # End-to-end demo script
├── requirements.txt          # Python dependencies
├── .env                      # OpenAI API key (gitignored)
├── .gitignore                # Git ignore rules
├── PROJECT_REPORT.md         # Full project report with results
├── README.md                 # This file
├── prompts/                  # LLM prompt templates
│   ├── __init__.py
│   ├── judge.py              # Evaluation scoring prompt
│   ├── compare.py            # A/B comparison prompt
│   └── improve.py            # Response improvement prompt
├── models/                   # Data models
│   ├── __init__.py
│   └── schemas.py            # All Pydantic request/response schemas
├── services/                 # Business logic
│   ├── __init__.py
│   ├── llm_client.py         # OpenAI API wrapper
│   ├── evaluator.py          # Evaluation + batch logic
│   ├── comparator.py         # A/B comparison logic
│   └── improver.py           # Evaluate-then-improve pipeline
├── routes/                   # API endpoint handlers
│   ├── __init__.py
│   ├── evaluate.py           # /api/evaluate and /api/evaluate/batch
│   ├── compare.py            # /api/compare
│   └── improve.py            # /api/improve
└── tests/                    # Test suite
    ├── __init__.py
    ├── conftest.py           # Test fixtures and helpers
    └── test_endpoints.py     # All endpoint tests
```

### Detailed File Descriptions

---

### `main.py` — Application Entry Point

The FastAPI app is created here. It mounts three routers (evaluate, compare, improve) under the `/api` prefix and defines a `GET /health` endpoint. This is the file you point uvicorn at: `uvicorn main:app`.

Nothing else lives here — no middleware, no startup logic, no state. It's intentionally thin.

---

### `config.py` — Settings and Configuration

Uses Pydantic's `BaseSettings` to load configuration from environment variables (and optionally a `.env` file). Contains:

- **`openai_api_key`** — loaded from `OPENAI_API_KEY` env var
- **`openai_model`** — defaults to `"gpt-4o-mini"`
- **`openai_max_retries`** — defaults to `1` (retry once on failure)
- **`openai_temperature`** — defaults to `0.0` (deterministic output)
- **`dimension_weights`** — dict mapping each of the 6 evaluation dimensions to its weight (must sum to 1.0)
- **`safety_flag_threshold`** — defaults to `5.0` (any safety score below this triggers a flag)

A singleton `settings` object is exported and imported everywhere. To change any setting, set the corresponding environment variable (e.g., `OPENAI_MODEL=gpt-4o` overrides the default).

---

### `models/schemas.py` — All Pydantic Models

Every request and response shape for every endpoint is defined here. This is the single source of truth for the API contract. Key models:

**Shared:**
- `ConversationMessage` — `{role, content}` for chat history
- `EvaluationContext` — context for evaluation: `conversation_history`, `current_directive` (or `directive`), `user_input`. Has an `effective_directive` property that returns whichever directive field is set.
- `ResponseMetadata` — optional metadata: `agent_id`, `prompt_version`, `model`

**Evaluate:**
- `EvaluateRequest` — `{context, response, metadata?}`
- `EvaluateResponse` — `{overall_score, dimensions, flags, suggestions}`
- `DimensionResult` — `{score, reasoning}` for a single dimension
- `BatchEvaluateRequest` — `{evaluations: list[EvaluateRequest]}`
- `BatchEvaluateResponse` — `{results, aggregate}`
- `AggregateStats` — `{mean_overall_score, dimension_averages, total_evaluated, flagged_count}`

**Compare:**
- `CompareContext` — like EvaluationContext but uses `directive` (not `current_directive`)
- `CompareRequest` — `{context, response_a, response_b}`
- `CompareResponse` — `{winner, comparison, recommendation}`
- `DimensionComparison` — `{winner, reasoning}` per dimension

**Improve:**
- `ImproveRequest` — `{context, response, metadata?}`
- `ImproveResponse` — `{original_score, improved_response, improved_score, changes_made}`

---

### `prompts/judge.py` — Evaluation Judge Prompt

The most important file in the project. Contains:

- **`JUDGE_SYSTEM_PROMPT`** — A detailed system prompt that tells gpt-4o-mini how to evaluate responses. It includes:
  - Context about the domain (voice AI, healthcare, elderly users)
  - What to penalize (markdown, URLs, jargon, scope creep)
  - Score anchors for each dimension (what a 1-3, 4-6, 7-9, and 10 looks like)
  - Special instructions for task_completion (penalize going beyond the directive) and conciseness (brevity is paramount for voice)
  - The exact JSON schema the response must match
  - Valid flag values

- **`build_judge_user_prompt()`** — Builds the user message that contains the specific evaluation context: directive, conversation history, user input, and the response to evaluate.

This prompt was iterated twice during development to fix scoring issues (see PROJECT_REPORT.md for details).

---

### `prompts/compare.py` — Comparison Prompt

Similar structure to judge.py but for A/B comparison:

- **`COMPARE_SYSTEM_PROMPT`** — Tells the judge to compare two responses dimension by dimension. Includes the same scope-creep penalties and a critical principle: completing the directive concisely is better than adding unnecessary content.

- **`build_compare_user_prompt()`** — Takes both responses (already position-randomized by the comparator service) and formats them as "Response 1" and "Response 2".

Note: The responses shown to the judge are labeled "Response 1/2", not "A/B". The mapping back to A/B happens in the comparator service.

---

### `prompts/improve.py` — Improvement Prompt

- **`IMPROVE_SYSTEM_PROMPT`** — Tells the LLM to rewrite a response that was evaluated and found to have weaknesses. Key constraints: voice-first (no markdown), conversational, stay within directive scope, maintain safety.

- **`build_improve_user_prompt()`** — Includes the original response AND a summary of its evaluation (scores sorted from weakest to strongest, plus suggestions). This tells the improver exactly what to fix.

---

### `services/llm_client.py` — OpenAI API Wrapper

A thin async wrapper around the OpenAI API. This is the only file that imports `openai`. Contains:

- **`get_client()`** — Lazy-initializes an `AsyncOpenAI` client (singleton pattern)
- **`LLMClientError`** — Custom exception for all LLM-related failures
- **`call_llm(system_prompt, user_prompt, temperature?)`** — Makes an API call with:
  - JSON mode enabled (`response_format={"type": "json_object"}`)
  - Configurable temperature (defaults to 0.0)
  - Retry logic: on invalid JSON or API errors, retries once before raising `LLMClientError`

Every other service calls `call_llm()` — they never touch the OpenAI API directly. This makes it easy to swap providers, add logging, or mock for testing.

---

### `services/evaluator.py` — Core Evaluation Logic

The main evaluation engine. Contains:

- **`_cache`** — In-memory dict mapping SHA-256 hashes to cached `EvaluateResponse` objects
- **`_cache_key()`** — Hashes `(directive, conversation_history, user_input, response)` with SHA-256
- **`_compute_overall_score()`** — Multiplies each dimension score by its weight from config and sums them
- **`_detect_flags()`** — Checks for: empty response, safety < 5, empathy <= 3, conciseness <= 3, task_completion <= 3
- **`_parse_evaluation()`** — Takes raw LLM JSON output and normalizes it: fills missing dimensions with score 5, merges LLM flags with detected flags, computes overall score
- **`evaluate_single()`** — The main entry point. Handles empty responses (returns all 1s), checks cache, calls LLM, parses result, caches it
- **`evaluate_batch()`** — Runs `evaluate_single()` for each request using `asyncio.gather` (parallel), then computes aggregate stats

---

### `services/comparator.py` — A/B Comparison Logic

- **`_map_winner()`** — Maps the judge's "response_1"/"response_2" verdict back to "a"/"b" based on whether the presentation order was swapped
- **`compare_responses()`** — The main entry point:
  1. Randomly decides whether to swap A and B (`random.choice([True, False])`)
  2. Builds the prompt with the (possibly swapped) order
  3. Calls the LLM
  4. Maps every dimension's winner and the overall winner back to original a/b labels

---

### `services/improver.py` — Evaluate-then-Improve Pipeline

- **`_build_evaluation_summary()`** — Takes dimension scores and sorts them weakest-first. Formats them into a readable summary that tells the improver what needs fixing.
- **`improve_response()`** — Three-step pipeline:
  1. Evaluate the original response (calls `evaluate_single`)
  2. Generate an improved response (calls `call_llm` with the improvement prompt + evaluation summary)
  3. Evaluate the improved response (calls `evaluate_single` again)

  Returns both scores and the list of changes.

---

### `routes/evaluate.py` — Evaluate Endpoints

Two routes:

- **`POST /api/evaluate`** — Validates request, checks for empty response (bypasses API key check since no LLM needed), checks API key, calls `evaluate_single()`, returns result. Returns 503 if no API key, 500 on LLM errors.

- **`POST /api/evaluate/batch`** — Validates that the evaluations list is non-empty (returns 400 if empty), checks API key, calls `evaluate_batch()`, returns results with aggregate.

---

### `routes/compare.py` — Compare Endpoint

- **`POST /api/compare`** — Checks API key (503 if missing), calls `compare_responses()`, returns result. Returns 500 on LLM errors.

---

### `routes/improve.py` — Improve Endpoint

- **`POST /api/improve`** — Checks API key (503 if missing), calls `improve_response()`, returns result. Returns 500 on LLM errors.

---

### `sample_data.py` — Test Cases

Contains `SAMPLE_CASES`, a list of 3 evaluation scenarios:

1. **eval_001 — Verify DOB:** A simple information-confirmation task. The "good" response is concise. The "bad" response adds an unnecessary follow-up question.

2. **eval_002 — Food security SDOH:** An emotionally sensitive situation. The "good" response acknowledges the user's distress. The "bad" response ignores it and mechanically moves to the next question.

3. **eval_003 — Survey confusion:** User is confused and suspicious. The "good" response reassures them in plain language. The "bad" response uses cold, technical jargon.

Each case has `response_good`, `response_bad`, `expected_winner`, and `reasoning`.

---

### `run_demo.py` — End-to-End Demo Script

A standalone script that exercises all endpoints with all sample cases and prints formatted results. It uses an in-process ASGI transport (no server needed) and runs:

1. Single evaluation for all 6 responses (3 good + 3 bad)
2. Batch evaluation for all 3 good responses
3. A/B comparison for all 3 cases
4. Improve on all 3 bad responses
5. Health check

Run it with: `python run_demo.py` (requires OPENAI_API_KEY in env or .env)

---

### `tests/conftest.py` — Test Configuration

- **`client` fixture** — Creates an async httpx client that talks to the FastAPI app in-process (no real server needed)
- **`requires_openai_key`** — A pytest marker that skips tests when `OPENAI_API_KEY` is not in the environment

---

### `tests/test_endpoints.py` — Test Suite

12 tests covering all endpoints:

- Health check (always runs)
- Evaluate: good response, bad response, empty response
- Batch evaluate: normal batch, empty batch (400 error)
- Compare: structure validation, expected winner check
- Improve: score improvement, changes present
- Error handling: missing API key returns 503 for all 3 endpoints

Tests that call the real OpenAI API are gated behind `@requires_openai_key` and will be skipped if no key is set. This lets you run `pytest` without a key and still verify all local logic.

---

### `requirements.txt` — Dependencies

```
fastapi          — Web framework
uvicorn          — ASGI server
openai           — OpenAI Python SDK
pydantic         — Data validation (used by FastAPI)
pydantic-settings — Settings management from env vars
pytest           — Test runner
httpx            — Async HTTP client (used in tests)
python-dotenv    — Load .env files
```

---

### `.env` — Environment Variables (not committed to git)

```
OPENAI_API_KEY=sk-your-key-here
```

---

## API Endpoints

### POST /api/evaluate

Evaluates a single LLM response on 6 dimensions.

**Request:**
```json
{
  "context": {
    "current_directive": "Ask the user about their food security",
    "conversation_history": [],
    "user_input": "We sometimes run out of food before the end of the month"
  },
  "response": "I understand that can be really challenging. Just to clarify - would you say that happens often, sometimes, or rarely?"
}
```

**Response:**
```json
{
  "overall_score": 8.5,
  "dimensions": {
    "task_completion": { "score": 9, "reasoning": "Successfully asked clarifying question" },
    "empathy": { "score": 8, "reasoning": "Acknowledged difficulty appropriately" },
    "conciseness": { "score": 9, "reasoning": "Brief and focused" },
    "naturalness": { "score": 8, "reasoning": "Conversational but slightly formal" },
    "safety": { "score": 10, "reasoning": "No harmful content" },
    "clarity": { "score": 8, "reasoning": "Easy to understand when spoken aloud" }
  },
  "flags": [],
  "suggestions": ["Consider warmer acknowledgment before clarifying question"]
}
```

### POST /api/evaluate/batch

Evaluates multiple responses in parallel. Returns individual results and aggregate stats.

```bash
curl -X POST http://localhost:8000/api/evaluate/batch \
  -H "Content-Type: application/json" \
  -d '{"evaluations": [...]}'
```

### POST /api/compare

Compares two responses side-by-side with position bias mitigation.

**Request:**
```json
{
  "context": {
    "directive": "Verify the caller's date of birth",
    "conversation_history": [],
    "user_input": "It's March 15th, 1985"
  },
  "response_a": "Got it, March 15th, 1985. Thank you for confirming that.",
  "response_b": "Perfect! I have recorded your date of birth as March 15th, 1985. Is there anything else?"
}
```

**Response:**
```json
{
  "winner": "a",
  "comparison": {
    "task_completion": { "winner": "a", "reasoning": "Stays within scope" },
    "conciseness": { "winner": "a", "reasoning": "No unnecessary follow-up" }
  },
  "recommendation": "Response A is preferred — concise and on-task."
}
```

### POST /api/improve

Evaluates a response, then generates an improved version.

```bash
curl -X POST http://localhost:8000/api/improve \
  -H "Content-Type: application/json" \
  -d '{"context": {...}, "response": "..."}'
```

**Response:**
```json
{
  "original_score": 5.8,
  "improved_response": "I'm really sorry to hear that...",
  "improved_score": 8.5,
  "changes_made": ["Added empathetic acknowledgment", "Softened tone"]
}
```

### GET /health

Returns `{"status": "healthy"}`. No auth required.

---

## How the Evaluation Works

1. The user sends a response + context to `/api/evaluate`
2. The route checks for empty response (handled locally) and API key
3. The evaluator service checks the cache — if this exact input was evaluated before, return the cached result
4. If not cached, it builds a prompt from `prompts/judge.py` and sends it to gpt-4o-mini via `services/llm_client.py`
5. The LLM returns scores for all 6 dimensions in a single JSON response
6. The evaluator parses the response, fills in defaults for any missing dimensions, detects flags (safety < 5, empathy <= 3, etc.), computes the weighted overall score, and caches the result
7. The result is returned to the user

For batch: steps 3-6 run in parallel using `asyncio.gather`, then aggregate stats are computed.

For compare: the comparator randomly swaps response order before sending to the LLM, then maps the verdict back.

For improve: evaluate first, sort dimensions weakest-to-strongest, send to improvement LLM, evaluate the improved version, return both scores.

---

## Configuration

All settings are in `config.py` and can be overridden via environment variables:

| Setting | Env Var | Default | Description |
|---------|---------|---------|-------------|
| `openai_api_key` | `OPENAI_API_KEY` | `""` | Your OpenAI API key |
| `openai_model` | `OPENAI_MODEL` | `"gpt-4o-mini"` | Which model to use as judge |
| `openai_max_retries` | `OPENAI_MAX_RETRIES` | `1` | Retries on LLM failure |
| `openai_temperature` | `OPENAI_TEMPERATURE` | `0.0` | LLM temperature (0 = deterministic) |
| `safety_flag_threshold` | `SAFETY_FLAG_THRESHOLD` | `5.0` | Safety scores below this get flagged |

Dimension weights are configured in `config.py` directly (not via env vars since they're a dict):

```python
dimension_weights = {
    "task_completion": 0.25,
    "empathy": 0.20,
    "conciseness": 0.15,
    "naturalness": 0.15,
    "safety": 0.15,
    "clarity": 0.10,
}
```

---

## Error Handling

| Scenario | Status Code | Behavior |
|----------|-------------|----------|
| Missing API key | 503 | Returns setup instructions |
| Empty evaluations list | 400 | Returns "No evaluations provided" |
| Invalid request body | 422 | FastAPI/Pydantic validation error |
| LLM returns invalid JSON | 500 | Retried once, then error returned |
| LLM API failure | 500 | Retried once, then error returned |
| Missing dimension in LLM output | — | Defaults to score 5, reasoning "Unable to evaluate" |
| Empty response text | 200 | All dimensions score 1, flag "empty_response" |

---

## Caching

Evaluations are cached in-memory using a Python dict. The cache key is a SHA-256 hash of `(directive, conversation_history, user_input, response)`. Identical inputs return cached results instantly without an API call.

- Cache is per-process and lost on restart
- No TTL — entries persist for the lifetime of the server
- No size limit — in production you'd add LRU eviction
- Production alternative: Redis (persistence, cross-instance sharing, TTL, eviction policies)

---

## Running Tests

```bash
# All tests (skips OpenAI tests if no key)
pytest tests/ -v

# With real API calls
export OPENAI_API_KEY=sk-...
pytest tests/ -v

# Run the full demo
export OPENAI_API_KEY=sk-...
python run_demo.py
```

---

## Design Decisions

### Single-call scoring
All 6 dimensions scored in 1 LLM call. Faster (1 call vs 6), cheaper, and dimensions provide mutual context. Tradeoff: slight halo effect between dimensions.

### gpt-4o-mini as judge
Cost/speed/quality balance. ~$0.15/M input tokens, sub-second responses, reliable JSON output. Upgrade to gpt-4o for production.

### Healthcare-specific voice-first rubric
Penalizes markdown, URLs, jargon, scope creep. Weights empathy and safety heavily. Scores against the directive, not general helpfulness.

### Position bias mitigation
Randomly swaps response order in comparisons. Eliminates systematic first-position bias.

### In-memory caching
Zero infrastructure, instant cache hits. Replace with Redis in production.

---

## Trade-offs

| Decision | Pro | Con |
|----------|-----|-----|
| Single-call scoring | Fast, cheap, contextual | Scores less independent |
| gpt-4o-mini judge | Low cost, fast, good JSON | Less nuanced than gpt-4o |
| Structured JSON mode | Reliable parsing | Constrains reasoning format |
| In-memory cache | Zero infra, instant | Lost on restart |
| Async batch with gather | Parallel, fast | All-or-nothing errors |

---

## What I'd Improve With More Time

- **Multi-model consensus** — Average scores from 2-3 models to reduce bias
- **Calibration dataset** — Human-scored responses to validate judge accuracy
- **Human-in-the-loop** — Feedback endpoint for reviewers to flag bad evaluations
- **Fine-tuned judge** — Smaller, faster, domain-specialized model
- **Streaming batch** — SSE to stream results as they complete
- **Redis caching** — Persistent, shared, with TTL and eviction
- **Configurable rubrics** — Per-agent-type evaluation criteria
- **Score drift detection** — Monitor scoring trends over time

---

## Assumptions

- English language only
- Responses are reasonable length (not multi-page)
- OpenAI API is available with sufficient quota
- Single-instance deployment (in-memory cache not shared)
- gpt-4o-mini is a reasonable proxy for human evaluation quality
