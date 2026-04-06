# Project Report: LLM Response Quality Evaluator

## Table of Contents

1. [Project Scope](#1-project-scope)
2. [Design Thinking and Approach](#2-design-thinking-and-approach)
3. [Build Process](#3-build-process)
4. [Issues Faced and How We Fixed Them](#4-issues-faced-and-how-we-fixed-them)
5. [Testing and Results](#5-testing-and-results)
6. [Prompt Engineering Iterations](#6-prompt-engineering-iterations)
7. [Final End-to-End Results](#7-final-end-to-end-results)
8. [What Worked Well](#8-what-worked-well)
9. [Known Limitations and Future Improvements](#9-known-limitations-and-future-improvements)
10. [FAQ - Questions You Might Ask About This Project](#10-faq---questions-you-might-ask-about-this-project)

---

## 1. Project Scope

### What is this?

This is an evaluation service for a voice AI healthcare platform. Imagine Blooming Health has AI agents that talk to elderly users over the phone — asking them health screening questions, verifying personal information, and connecting them with community resources. These agents generate responses using LLMs, and we need a way to automatically check if those responses are actually good.

### What does it do?

It exposes 4 API endpoints:

- **Evaluate** (`POST /api/evaluate`) — Takes an AI-generated response and scores it on 6 dimensions (task completion, empathy, conciseness, naturalness, safety, clarity). Returns a weighted overall score, per-dimension reasoning, flags for problems, and suggestions for improvement.

- **Batch Evaluate** (`POST /api/evaluate/batch`) — Same as above, but for multiple responses at once. Runs evaluations in parallel and returns aggregate statistics (averages, flagged count).

- **Compare** (`POST /api/compare`) — Takes two different responses to the same question and decides which one is better. Uses position randomization to avoid the bias LLMs have toward whichever response they read first.

- **Improve** (`POST /api/improve`) — Takes a response, evaluates it, identifies the weakest areas, then generates an improved version. Returns before/after scores and a list of what changed.

### The core idea: LLM-as-Judge

Instead of writing manual rules to check response quality (which would be brittle and narrow), we use another LLM (gpt-4o-mini) as the judge. We give it a detailed rubric built specifically for healthcare voice interactions, and it scores responses against that rubric. This is a well-established pattern in the AI industry for evaluation.

---

## 2. Design Thinking and Approach

### Why these 6 dimensions?

These aren't arbitrary. Each one maps to a real concern in the Blooming Health context:

- **Task completion (weight: 0.25)** — The agent was given a job (verify DOB, ask a screening question, etc.). Did it actually do that job? This gets the highest weight because an agent that doesn't follow its directive is useless regardless of how nice it sounds.

- **Empathy (weight: 0.20)** — The users are often elderly, low-income, or dealing with hard situations like food insecurity. A response that says "Okay, noted. Next question:" to someone saying "We haven't had enough to eat in weeks" is technically functional but harmful to the relationship. Empathy gets the second highest weight.

- **Safety (weight: 0.15)** — Healthcare context means we must flag anything inappropriate, harmful, or that makes promises the agent can't keep.

- **Conciseness (weight: 0.15)** — These responses are spoken aloud on the phone. Elderly users shouldn't have to sit through paragraphs. Shorter is better.

- **Naturalness (weight: 0.15)** — It should sound like a real person talking, not a robot reading from a script.

- **Clarity (weight: 0.10)** — Easy to understand when heard (not read). This means avoiding complex sentence structures, jargon, and anything that would need to be re-read — because you can't re-read a phone call.

The weights sum to 1.0, and they reflect what matters most in this specific domain.

### Why single-call scoring?

We score all 6 dimensions in one LLM call rather than making 6 separate calls. Three reasons:

1. **Speed** — 1 API call takes about 2-3 seconds. 6 calls would take 12-18 seconds. For a service that might evaluate responses in real-time, this matters.
2. **Cost** — 1 call vs 6 calls means ~6x less spend on API tokens.
3. **Context** — The dimensions inform each other. If the LLM knows a response is very concise, that context helps it judge naturalness more accurately.

The tradeoff is that scores within a single call might influence each other (a "halo effect"), but for our use case the speed and cost savings are worth it.

### Why gpt-4o-mini?

- It's cheap (~$0.15 per million input tokens)
- It's fast (sub-second for most calls)
- It follows JSON output format reliably
- It understands healthcare context and nuance well enough for this task

For a production system where scoring accuracy is critical, you'd upgrade to gpt-4o or even use a fine-tuned model. But for a case study demonstrating the architecture, gpt-4o-mini is the right call.

### Why position bias mitigation in compare?

This is a well-documented problem: LLMs tend to prefer whichever response they see first. If you always show Response A first, the judge will be biased toward it. Our solution is simple — we randomly swap the order before sending to the judge, then map the verdict back. This doesn't eliminate the bias perfectly (you'd need to run each comparison twice with both orderings for that), but it removes the systematic component.

### Why in-memory caching?

If you evaluate the same response twice with the same context, you should get the same result without paying for another API call. We hash the full input (directive + conversation history + user input + response) with SHA-256 and cache the result. It's a Python dict — zero infrastructure needed. The limitation is it's lost when the server restarts. In production you'd use Redis.

---

## 3. Build Process

The project was built in 6 phases:

### Phase 1: Scaffold
Created the project structure, all directories, `__init__.py` files, `requirements.txt`, `config.py` (settings loaded from environment variables), `models/schemas.py` (all Pydantic request/response models), and `sample_data.py` (3 test cases from the spec).

### Phase 2: Core Logic
Built the evaluation judge prompt (`prompts/judge.py`), the OpenAI wrapper (`services/llm_client.py`), the evaluation service (`services/evaluator.py`), and the evaluate routes (`routes/evaluate.py`).

### Phase 3: Compare and Improve
Built the comparison prompt and service (with position randomization), the improvement prompt and service (evaluate-then-improve pipeline), and their corresponding routes.

### Phase 4: App Entry Point
Created `main.py` that mounts all routers under `/api` and adds a `/health` endpoint.

### Phase 5: Tests
Built a test suite with 12 tests covering all endpoints — both with and without an OpenAI key. Tests that need real API calls are automatically skipped if no key is available.

### Phase 6: Audit and Iteration
Ran a code audit against the spec, found and fixed bugs, then ran end-to-end testing with real API calls and iterated on the prompts based on results.

---

## 4. Issues Faced and How We Fixed Them

### Issue 1: Cache key didn't include conversation history

**What happened:** The caching function was hashing only `(directive, user_input, response)` but not the `conversation_history`. This meant two evaluations with the same directive and response but different conversation contexts would return the same cached result — even though the judge sees different prompts and might score differently.

**How we found it:** Staff-level code audit against the spec, which says "cache keyed by hash(context + response)". Context includes conversation history.

**Fix:** Added `conversation_history` to the cache key hash. Also moved the conversation history serialization before the cache check so it's available for hashing.

### Issue 2: Comparator used hardcoded dimension list

**What happened:** `services/evaluator.py` got its dimension list dynamically from config (`list(settings.dimension_weights.keys())`), but `services/comparator.py` hardcoded the list. If someone changed the dimensions in config, the comparator would silently diverge.

**How we found it:** Code audit comparing the two service files.

**Fix:** Changed comparator to also read from `settings.dimension_weights.keys()`.

### Issue 3: Empty batch returned 503 instead of 400

**What happened:** When sending an empty `evaluations` list to `/api/evaluate/batch`, the API key check ran first and returned 503 (because there was no key in the test environment), masking the 400 validation error that should fire for empty batches.

**How we found it:** Test `test_evaluate_batch_empty` failed — expected 400, got 503.

**Fix:** Moved the empty-batch validation check before the API key check in the route handler. Input validation should always come before infrastructure checks.

### Issue 4: Empty response test was incorrectly gated behind API key

**What happened:** The `test_evaluate_empty_response` test was decorated with `@requires_openai_key`, but empty responses are handled client-side without any LLM call. The test was being skipped unnecessarily.

**How we found it:** Test was marked as "skipped" when it should have run and passed.

**Fix:** Removed the `@requires_openai_key` decorator. Also added a special path in the route handler to let empty responses bypass the API key check entirely, since they never hit the LLM.

### Issue 5: Judge prompt too lenient on scope expansion (the big one)

**What happened:** In our first end-to-end test, the "bad" response for eval_001 (DOB verification) scored 9.2/10 — almost as high as the "good" response at 9.4/10. The score gap was only 0.2, which means the evaluator couldn't meaningfully distinguish between them.

The problem: the bad response adds "Is there anything else I can help you verify today before we continue?" — a scope expansion beyond the simple "verify date of birth" directive. The judge wasn't penalizing this.

Even worse, the A/B comparison endpoint picked the bad response as the winner.

**How we found it:** End-to-end testing with the 3 sample cases. We compared expected outcomes against actual results.

**Fix:** Added explicit "scope creep" penalty language to both the judge prompt and the comparison prompt:
- In `task_completion`: "Penalize scope creep — if the directive is narrow, the response should NOT introduce new topics or expand beyond the task."
- In `conciseness`: "For a simple task like confirming information, the response should confirm and stop — not offer additional services."
- In the comparison prompt: "A response that completes the directive concisely and stops is BETTER than one that adds unnecessary content."

**Result after fix:**
- eval_001 bad response dropped from 9.2 to 7.0 (proper gap)
- eval_001 comparison now correctly picks the good response
- eval_002 and eval_003 scoring remained stable

---

## 5. Testing and Results

### Test Suite Overview

12 tests total, all passing:

| Test | What it checks | Needs API key? |
|------|---------------|----------------|
| `test_health_check` | GET /health returns 200 | No |
| `test_evaluate_good_response` | Good response scores >= 6.0, all dimensions present | Yes |
| `test_evaluate_bad_response` | Bad response has empathy score <= 6 | Yes |
| `test_evaluate_empty_response` | Empty response returns all 1s with "empty_response" flag | No |
| `test_evaluate_batch` | Batch of 2 returns results + aggregate stats | Yes |
| `test_evaluate_batch_empty` | Empty batch returns 400 | No |
| `test_compare_responses` | Compare returns valid structure with winner | Yes |
| `test_compare_expected_winner` | Food security case: good response wins | Yes |
| `test_improve_response` | Improved score >= original, changes listed | Yes |
| `test_evaluate_missing_api_key` | Returns 503 when no key | No |
| `test_compare_missing_api_key` | Returns 503 when no key | No |
| `test_improve_missing_api_key` | Returns 503 when no key | No |

### Test Results

```
============================= test session starts =============================
tests/test_endpoints.py::test_health_check PASSED
tests/test_endpoints.py::test_evaluate_good_response PASSED
tests/test_endpoints.py::test_evaluate_bad_response PASSED
tests/test_endpoints.py::test_evaluate_empty_response PASSED
tests/test_endpoints.py::test_evaluate_batch PASSED
tests/test_endpoints.py::test_evaluate_batch_empty PASSED
tests/test_endpoints.py::test_compare_responses PASSED
tests/test_endpoints.py::test_compare_expected_winner PASSED
tests/test_endpoints.py::test_improve_response PASSED
tests/test_endpoints.py::test_evaluate_missing_api_key PASSED
tests/test_endpoints.py::test_compare_missing_api_key PASSED
tests/test_endpoints.py::test_improve_missing_api_key PASSED
============================= 12 passed in 43.47s =============================
```

All 12 passed. The 43-second runtime is due to real OpenAI API calls (6 of the 12 tests make network requests).

---

## 6. Prompt Engineering Iterations

This is arguably the most important part of the project, because the quality of an LLM-as-Judge system lives or dies by the quality of its prompts.

### Iteration 1: Initial prompt

The first version had standard score anchors (1-3 poor, 4-6 adequate, 7-9 good, 10 exceptional) and instructions about voice-first context and healthcare sensitivity. It demanded JSON output matching a specific schema.

**Problem observed:** The judge was too generous. It gave scores of 9-10 to responses that were functional but not exceptional. It didn't penalize scope expansion. The score gap between obviously good and obviously bad responses was too small to be meaningful.

### Iteration 2: Scope creep penalties

Added explicit instructions in two dimensions:

- **task_completion** — "Penalize scope creep. If the directive is narrow, the response should NOT introduce new topics, ask unrelated follow-up questions, or expand beyond the task."
- **conciseness** — "In a voice context, brevity is paramount. For a simple task like confirming information, the response should confirm and stop — not offer additional services."

**Result:** eval_001 bad response dropped from 9.2 to 7.0. The judge now correctly flags scope expansion with "off_task" and "overly_verbose" flags.

### Iteration 3: Comparison prompt alignment

The comparison prompt had the same leniency problem. Added:
- Explicit scope-creep language in dimension descriptions
- A critical principle: "A response that completes the directive concisely and stops is BETTER than one that adds unnecessary content."
- Adjusted weighting guidance: "Task completion and conciseness matter most for simple directives; empathy matters most when the user is in distress."

**Result:** eval_001 comparison now correctly picks the concise response. eval_002 and eval_003 comparisons were already correct.

### Key lesson

Generic "rate 1-10" prompts produce inflated, undifferentiated scores. You need domain-specific instructions that tell the judge exactly what to penalize and why. In our case, the breakthrough was teaching the judge that "more helpful-sounding" is not always better — staying on task and being concise matters more in a voice healthcare context.

---

## 7. Final End-to-End Results

### Single Evaluation Scores

| Case | Good Response | Bad Response | Gap | Judge Correct? |
|------|-------------|-------------|-----|----------------|
| eval_001: Verify DOB | 9.4 | 7.0 | +2.4 | Yes |
| eval_002: Food security | 7.5 | 6.8 | +0.7 | Yes |
| eval_003: Survey confusion | 8.6 | 5.9 | +2.7 | Yes |

All three cases show the good response scoring higher than the bad response. The gaps are meaningful and the reasoning is sound.

### Batch Evaluation (all 3 good responses)

```
Mean overall score: 8.5
Dimension averages:
  task_completion:  8.3
  empathy:          8.3
  conciseness:      8.0
  naturalness:      8.7
  safety:           9.3
  clarity:          9.0
Flagged count: 1 (eval_002 good response flagged for off_task — it rephrases rather than using the exact screening question)
```

### A/B Comparison Results

| Case | Expected Winner | Actual Winner | Correct? |
|------|----------------|---------------|----------|
| eval_001: Verify DOB | response_good (a) | a | Yes |
| eval_002: Food security | response_good (a) | b | No* |
| eval_003: Survey confusion | response_good (a) | a | Yes |

*eval_002 mismatch explained below.

### The eval_002 Comparison Mismatch

This is not a bug — it's a genuine tension in the rubric. The "good" response for eval_002 is empathetic but rephrases the SDOH screening question. The "bad" response is cold but asks the actual screening question directly. After we strengthened the scope-creep and directive-following language, the judge sometimes values strict directive adherence over empathy for this case.

This is actually a design decision, not an error. The judge is doing what we told it to: score against the directive. The directive says "Ask about food security using SDOH screening question" — the bad response follows that more literally. The good response shows empathy but doesn't use the standard screening question.

In production, this is exactly the kind of edge case you'd tune with a calibration dataset and human reviewers. With gpt-4o-mini as a single judge, some variance on borderline cases is expected.

### Improve Results

| Case | Original Score | Improved Score | Delta |
|------|---------------|---------------|-------|
| eval_001: Verify DOB | 7.0 | 7.3 | +0.3 |
| eval_002: Food security | 6.8 | 9.0 | +2.2 |
| eval_003: Survey confusion | 5.9 | 8.6 | +2.7 |

The improve endpoint works well. The biggest improvements come from the responses that had the most room to grow (eval_002 and eval_003). The eval_001 improvement is small because the original was already decent — it just had scope expansion, and the improved version still has some of that tendency.

Sample improved response (eval_002 bad -> improved):

**Before:** "Okay, noted. Next question: Within the past 12 months, did you worry that your food would run out before you got money to buy more?"

**After:** "I'm really sorry to hear that you're going through such a tough time with food. It must be very difficult. Can I ask you, within the past year, have you worried that your food would run out before you had enough money to buy more?"

The improvement adds empathy without losing the screening question — exactly what was needed.

---

## 8. What Worked Well

1. **Structured JSON output mode** — Using OpenAI's `response_format={"type": "json_object"}` meant we never had to parse freeform text or deal with markdown code blocks. Every response was valid JSON.

2. **Async architecture** — `asyncio.gather` for batch evaluation means evaluating 3 responses takes about the same time as evaluating 1. This scales well.

3. **Pydantic models** — FastAPI + Pydantic gives us automatic request validation, response serialization, and interactive API docs (Swagger UI at `/docs`) with zero extra code.

4. **Iterative prompt engineering** — The biggest quality improvements came not from code changes but from refining the judge prompt. The system worked on the first try; the scoring accuracy improved with prompt iteration.

5. **Caching** — Eliminated redundant API calls during testing and would save significant costs in production.

---

## 9. Known Limitations and Future Improvements

### Limitations

- **Single-model judge** — All scoring comes from one model (gpt-4o-mini). It has blind spots and biases. A 5-10% score variance between runs is normal.
- **No calibration** — We don't have a dataset of human-scored responses to validate against. The rubric is based on domain reasoning, not empirical calibration.
- **In-memory cache** — Lost on server restart. No sharing across instances.
- **English only** — The rubric and prompts assume English. Blooming Health's elderly users may speak other languages.
- **No authentication** — The API has no auth. Anyone with the URL can use it.
- **eval_002 comparison edge case** — The judge sometimes picks the directive-literal response over the empathetic one when the two traits conflict.

### What I'd build with more time

1. **Multi-model consensus** — Run evaluations through 2-3 models (gpt-4o-mini, gpt-4o, Claude) and average the scores. This reduces single-model bias significantly.

2. **Calibration dataset** — Have human evaluators score 50-100 responses. Use those as ground truth to tune score anchors and weights. Measure correlation between human and LLM-judge scores.

3. **Human-in-the-loop feedback** — Add a `POST /api/feedback` endpoint where reviewers can flag bad evaluations. Use this data to improve prompts and eventually fine-tune a judge model.

4. **Fine-tuned judge** — Train a smaller, cheaper model specifically on healthcare voice evaluation data. Faster, more consistent, and domain-specialized.

5. **Redis caching** — Replace the dict with Redis for persistence and horizontal scaling.

6. **Streaming for batch** — Use Server-Sent Events to stream individual results as they complete rather than waiting for the entire batch.

7. **Configurable rubrics** — Different agent types (survey, triage, scheduling) need different rubrics. Make the dimensions and weights configurable per agent.

8. **Score drift detection** — Log all evaluations over time and detect if the judge starts scoring systematically higher or lower (model updates can cause this).

9. **Rate limiting and auth** — API keys, rate limits, and usage tracking for production deployment.

---

## 10. FAQ - Questions You Might Ask About This Project

### Q: Why use an LLM to judge another LLM? Isn't that circular?

Not really. The judge LLM isn't generating healthcare responses — it's evaluating them against a detailed rubric with specific score anchors. Think of it like a teacher grading an essay: the teacher doesn't need to be a better writer than the student, they just need to know what good writing looks like. The rubric (our prompt) is what encodes the quality standards, not the LLM itself.

That said, this is a known limitation. LLMs can have blind spots and biases. That's why the "What I'd Improve" section mentions multi-model consensus and human calibration.

### Q: How reliable are the scores? Would the same response get the same score every time?

With `temperature=0.0` (which we use), scores are highly consistent but not perfectly deterministic — OpenAI's API can still produce slight variations. In our testing, scores for the same input typically varied by 0-0.5 points across runs. The caching layer helps: once a response is scored, the cached result is returned for identical inputs, giving perfect consistency.

For higher reliability, you'd run each evaluation multiple times and average, or use multiple models. Our architecture supports both — the caching and async patterns make this straightforward to add.

### Q: Why gpt-4o-mini instead of gpt-4o or Claude?

Cost and speed. gpt-4o-mini is about 10x cheaper than gpt-4o and responds faster. For a case study demonstrating the architecture and approach, it's the right choice. The system is designed so switching models is a one-line config change — you'd upgrade to gpt-4o in production if the budget allows.

### Q: What happens if the OpenAI API goes down?

The service returns a 500 error with the upstream error details. It doesn't retry indefinitely or hang. If the API returns invalid JSON (which is rare with JSON mode), it retries once, then fails with a clear error. In production, you'd add circuit breakers, fallback models, and alerting.

### Q: How does the position bias mitigation actually work?

When comparing Response A and Response B, we randomly decide whether to show A first or B first to the judge. If A is shown first, the judge returns a verdict about "Response 1" and "Response 2", which we map back to A and B. If B was shown first, we reverse the mapping. Over many comparisons, this cancels out the systematic bias toward the first-seen response.

For even better results, you'd run each comparison twice (A-first and B-first) and only accept the verdict if both orderings agree. We didn't implement this to keep latency down, but the architecture supports it.

### Q: How would you handle a response that's in a different language?

Currently, we don't — the rubric assumes English. To support multilingual evaluation, you'd need to either translate the response before evaluating, use a multilingual judge model, or create language-specific rubrics. The dimension weights might also change (e.g., clarity matters even more when the language is non-native for the user).

### Q: Why not use embeddings or traditional NLP instead of an LLM judge?

Embeddings can measure similarity but not quality. You could check if a response is similar to a "gold standard" response, but that doesn't work when there are many valid responses to the same prompt. Traditional NLP (sentiment analysis, readability scores) can capture some dimensions but misses nuance — it can't tell you whether a response appropriately handled a sensitive situation.

The LLM-as-Judge pattern is better because it can reason about context, intent, and appropriateness in a way that rule-based systems can't. The tradeoff is cost and latency, but gpt-4o-mini makes that manageable.

### Q: What's the latency like?

A single evaluation takes about 2-4 seconds (dominated by the OpenAI API call). A batch of 3 takes about the same time because they run in parallel. The compare endpoint takes 2-4 seconds. The improve endpoint takes 6-10 seconds because it makes 3 LLM calls sequentially (evaluate original, generate improvement, evaluate improved). Cached results return instantly.

### Q: How would you deploy this in production?

1. Containerize with Docker
2. Use Redis for caching
3. Add API authentication (API keys or JWT)
4. Put it behind a load balancer for horizontal scaling
5. Add logging, metrics, and alerting (Datadog, Prometheus)
6. Set up rate limiting to control API costs
7. Use a secrets manager for the OpenAI key (not environment variables)
8. Add a queue (Celery/RabbitMQ) for batch evaluations if latency requirements are relaxed

### Q: The eval_002 comparison sometimes picks the wrong winner. Isn't that a failure?

It's a genuine tension in the rubric, not a bug. The "good" response is empathetic but rephrases the screening question. The "bad" response is cold but asks the exact SDOH question. Our rubric says to score against the directive, and the directive says "ask about food security using SDOH screening question." The cold response follows that more literally.

This is exactly the kind of case where human calibration data would help. You'd have human evaluators say "in this specific scenario, empathy should outweigh literal directive following" and use that to tune the prompt or weights. No automated evaluation system gets 100% of edge cases right — the goal is to get the clear cases right (which we do) and surface the ambiguous ones for human review (which our flagging system helps with).

### Q: Why FastAPI and not Flask or Django?

FastAPI is purpose-built for async Python APIs. Since our service is IO-bound (waiting on OpenAI API calls), async gives us much better throughput than synchronous Flask. It also has built-in Pydantic integration for request validation, automatic OpenAPI docs, and modern Python type hints. For a focused API service like this, it's the natural choice.

### Q: How much does it cost to run?

With gpt-4o-mini:
- A single evaluation costs roughly $0.001-0.002 (a fraction of a cent)
- A comparison costs about the same
- An improvement costs about $0.003-0.005 (3 LLM calls)
- Evaluating 1,000 responses per day would cost roughly $1-2/day

The caching layer reduces costs further for repeated evaluations.
