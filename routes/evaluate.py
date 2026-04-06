from fastapi import APIRouter, HTTPException

from config import settings
from models.schemas import (
    BatchEvaluateRequest,
    BatchEvaluateResponse,
    EvaluateRequest,
    EvaluateResponse,
)
from services.evaluator import evaluate_batch, evaluate_single
from services.llm_client import LLMClientError

router = APIRouter()


@router.post("/evaluate", response_model=EvaluateResponse)
async def evaluate(req: EvaluateRequest):
    # Empty responses are handled without an LLM call
    if not req.response.strip():
        return await evaluate_single(req)
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=503,
            detail="OPENAI_API_KEY not configured. Set it as an environment variable.",
        )
    try:
        return await evaluate_single(req)
    except LLMClientError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/evaluate/batch", response_model=BatchEvaluateResponse)
async def evaluate_batch_endpoint(req: BatchEvaluateRequest):
    if not req.evaluations:
        raise HTTPException(status_code=400, detail="No evaluations provided")
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=503,
            detail="OPENAI_API_KEY not configured. Set it as an environment variable.",
        )
    try:
        return await evaluate_batch(req.evaluations)
    except LLMClientError as e:
        raise HTTPException(status_code=500, detail=str(e))
