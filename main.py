from fastapi import FastAPI

from routes.evaluate import router as evaluate_router
from routes.compare import router as compare_router
from routes.improve import router as improve_router

app = FastAPI(
    title="LLM Response Quality Evaluator",
    description="Evaluate, compare, and improve LLM responses for a voice AI healthcare platform.",
    version="1.0.0",
)

app.include_router(evaluate_router, prefix="/api")
app.include_router(compare_router, prefix="/api")
app.include_router(improve_router, prefix="/api")


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
