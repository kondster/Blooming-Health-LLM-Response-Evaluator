from fastapi import APIRouter, HTTPException

from config import settings
from models.schemas import CompareRequest, CompareResponse
from services.comparator import compare_responses
from services.llm_client import LLMClientError

router = APIRouter()


@router.post("/compare", response_model=CompareResponse)
async def compare(req: CompareRequest):
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=503,
            detail="OPENAI_API_KEY not configured. Set it as an environment variable.",
        )
    try:
        return await compare_responses(req)
    except LLMClientError as e:
        raise HTTPException(status_code=500, detail=str(e))
