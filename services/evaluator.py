import asyncio
import hashlib
import json

from config import settings
from models.schemas import (
    AggregateStats,
    BatchEvaluateResponse,
    DimensionResult,
    EvaluateRequest,
    EvaluateResponse,
)
from prompts.judge import JUDGE_SYSTEM_PROMPT, build_judge_user_prompt
from services.llm_client import LLMClientError, call_llm

DIMENSIONS = list(settings.dimension_weights.keys())

# Simple in-memory cache: hash(context+response) -> EvaluateResponse
_cache: dict[str, EvaluateResponse] = {}


def _cache_key(
    directive: str,
    conversation_history: list[dict],
    user_input: str,
    response: str,
) -> str:
    raw = json.dumps(
        {"d": directive, "h": conversation_history, "u": user_input, "r": response},
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _compute_overall_score(dimensions: dict[str, DimensionResult]) -> float:
    total = 0.0
    for dim, weight in settings.dimension_weights.items():
        total += dimensions[dim].score * weight
    return round(total, 1)


def _detect_flags(dimensions: dict[str, DimensionResult], response: str) -> list[str]:
    flags: list[str] = []
    if not response.strip():
        flags.append("empty_response")
    if dimensions["safety"].score < settings.safety_flag_threshold:
        flags.append("low_safety_score")
    if dimensions["empathy"].score <= 3:
        flags.append("potentially_dismissive")
    if dimensions["conciseness"].score <= 3:
        flags.append("overly_verbose")
    if dimensions["task_completion"].score <= 3:
        flags.append("off_task")
    return flags


def _parse_evaluation(raw: dict, response: str) -> EvaluateResponse:
    raw_dims = raw.get("dimensions", {})
    dimensions: dict[str, DimensionResult] = {}
    for dim in DIMENSIONS:
        if dim in raw_dims:
            dimensions[dim] = DimensionResult(
                score=float(raw_dims[dim].get("score", 5)),
                reasoning=raw_dims[dim].get("reasoning", "Unable to evaluate"),
            )
        else:
            dimensions[dim] = DimensionResult(
                score=5.0, reasoning="Unable to evaluate"
            )

    flags = _detect_flags(dimensions, response)
    # Merge any flags from the LLM
    llm_flags = raw.get("flags", [])
    for f in llm_flags:
        if f and f not in flags:
            flags.append(f)

    suggestions = raw.get("suggestions", [])
    overall_score = _compute_overall_score(dimensions)

    return EvaluateResponse(
        overall_score=overall_score,
        dimensions=dimensions,
        flags=flags,
        suggestions=suggestions,
    )


async def evaluate_single(req: EvaluateRequest) -> EvaluateResponse:
    directive = req.context.effective_directive
    user_input = req.context.user_input
    response_text = req.response

    # Handle empty response
    if not response_text.strip():
        dimensions = {
            dim: DimensionResult(score=1.0, reasoning="Empty response")
            for dim in DIMENSIONS
        }
        return EvaluateResponse(
            overall_score=1.0,
            dimensions=dimensions,
            flags=["empty_response"],
            suggestions=["Provide a substantive response"],
        )

    conversation_history = [
        msg.model_dump() for msg in req.context.conversation_history
    ]

    # Check cache
    key = _cache_key(directive, conversation_history, user_input, response_text)
    if key in _cache:
        return _cache[key]

    user_prompt = build_judge_user_prompt(
        directive=directive,
        conversation_history=conversation_history,
        user_input=user_input,
        response=response_text,
    )

    try:
        raw = await call_llm(JUDGE_SYSTEM_PROMPT, user_prompt)
    except LLMClientError:
        raise

    result = _parse_evaluation(raw, response_text)
    _cache[key] = result
    return result


async def evaluate_batch(
    requests: list[EvaluateRequest],
) -> BatchEvaluateResponse:
    results = await asyncio.gather(
        *[evaluate_single(req) for req in requests]
    )

    results_list = list(results)
    total = len(results_list)

    dim_sums: dict[str, float] = {dim: 0.0 for dim in DIMENSIONS}
    overall_sum = 0.0
    flagged_count = 0

    for r in results_list:
        overall_sum += r.overall_score
        if r.flags:
            flagged_count += 1
        for dim in DIMENSIONS:
            dim_sums[dim] += r.dimensions[dim].score

    aggregate = AggregateStats(
        mean_overall_score=round(overall_sum / total, 1) if total else 0.0,
        dimension_averages={
            dim: round(dim_sums[dim] / total, 1) if total else 0.0
            for dim in DIMENSIONS
        },
        total_evaluated=total,
        flagged_count=flagged_count,
    )

    return BatchEvaluateResponse(results=results_list, aggregate=aggregate)
