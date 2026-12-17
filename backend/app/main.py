from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import router
from app.config import settings

app = FastAPI(title="Data Intelligence & Validation Copilot", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "ok", "llmProvider": settings.llm_provider,
            "llmModel": settings.ollama_model if settings.llm_provider == "ollama" else settings.openai_model}
