from models.schemas import (
    EvaluateRequest,
    EvaluationContext,
    ImproveRequest,
    ImproveResponse,
)
from prompts.improve import IMPROVE_SYSTEM_PROMPT, build_improve_user_prompt
from services.evaluator import evaluate_single
from services.llm_client import call_llm


def _build_evaluation_summary(dimensions: dict, suggestions: list[str]) -> str:
    # Sort dimensions by score ascending to highlight weakest areas
    sorted_dims = sorted(
        dimensions.items(), key=lambda x: x[1].score
    )
    lines = []
    for dim_name, dim_result in sorted_dims:
        lines.append(f"- {dim_name}: {dim_result.score}/10 — {dim_result.reasoning}")
    if suggestions:
        lines.append("\nSuggestions:")
        for s in suggestions:
            lines.append(f"- {s}")
    return "\n".join(lines)


async def improve_response(req: ImproveRequest) -> ImproveResponse:
    # Step 1: Evaluate the original response
    eval_req = EvaluateRequest(
        context=req.context,
        response=req.response,
        metadata=req.metadata,
    )
    original_eval = await evaluate_single(eval_req)

    # Step 2: Build improvement prompt targeting weak dimensions
    evaluation_summary = _build_evaluation_summary(
        original_eval.dimensions, original_eval.suggestions
    )

    conversation_history = [
        msg.model_dump() for msg in req.context.conversation_history
    ]

    user_prompt = build_improve_user_prompt(
        directive=req.context.effective_directive,
        conversation_history=conversation_history,
        user_input=req.context.user_input,
        original_response=req.response,
        evaluation_summary=evaluation_summary,
    )

    raw = await call_llm(IMPROVE_SYSTEM_PROMPT, user_prompt)

    improved_text = raw.get("improved_response", req.response)
    changes_made = raw.get("changes_made", [])

    # Step 3: Evaluate the improved response
    improved_eval_req = EvaluateRequest(
        context=req.context,
        response=improved_text,
        metadata=req.metadata,
    )
    improved_eval = await evaluate_single(improved_eval_req)

    return ImproveResponse(
        original_score=original_eval.overall_score,
        improved_response=improved_text,
        improved_score=improved_eval.overall_score,
        changes_made=changes_made,
    )
