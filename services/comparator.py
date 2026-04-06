import random

from config import settings
from models.schemas import CompareRequest, CompareResponse, DimensionComparison
from prompts.compare import COMPARE_SYSTEM_PROMPT, build_compare_user_prompt
from services.llm_client import call_llm

DIMENSIONS = list(settings.dimension_weights.keys())


def _map_winner(raw_winner: str, swapped: bool) -> str:
    """Map the judge's verdict back to original a/b labels."""
    if raw_winner == "tie":
        return "tie"
    if swapped:
        return "b" if raw_winner == "response_1" else "a"
    else:
        return "a" if raw_winner == "response_1" else "b"


async def compare_responses(req: CompareRequest) -> CompareResponse:
    # Randomize presentation order to mitigate position bias
    swapped = random.choice([True, False])

    if swapped:
        response_1, response_2 = req.response_b, req.response_a
    else:
        response_1, response_2 = req.response_a, req.response_b

    conversation_history = [
        msg.model_dump() for msg in req.context.conversation_history
    ]

    user_prompt = build_compare_user_prompt(
        directive=req.context.directive,
        conversation_history=conversation_history,
        user_input=req.context.user_input,
        response_1=response_1,
        response_2=response_2,
    )

    raw = await call_llm(COMPARE_SYSTEM_PROMPT, user_prompt)

    raw_dims = raw.get("dimension_results", {})
    comparison: dict[str, DimensionComparison] = {}
    for dim in DIMENSIONS:
        if dim in raw_dims:
            comparison[dim] = DimensionComparison(
                winner=_map_winner(raw_dims[dim].get("winner", "tie"), swapped),
                reasoning=raw_dims[dim].get("reasoning", "Unable to evaluate"),
            )
        else:
            comparison[dim] = DimensionComparison(
                winner="tie", reasoning="Unable to evaluate"
            )

    overall_winner = _map_winner(raw.get("overall_winner", "tie"), swapped)
    recommendation = raw.get("recommendation", "")

    return CompareResponse(
        winner=overall_winner,
        comparison=comparison,
        recommendation=recommendation,
    )
