from fastapi import APIRouter, HTTPException

from config import settings
from models.schemas import ImproveRequest, ImproveResponse
from services.improver import improve_response
from services.llm_client import LLMClientError

router = APIRouter()


@router.post("/improve", response_model=ImproveResponse)
async def improve(req: ImproveRequest):
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=503,
            detail="OPENAI_API_KEY not configured. Set it as an environment variable.",
        )
    try:
        return await improve_response(req)
    except LLMClientError as e:
        raise HTTPException(status_code=500, detail=str(e))
