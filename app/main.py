import os
import logging

logger = logging.getLogger("uvicorn.error")
import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.answer import answer_question
from app.ingest import load_chunks
from app.retrieval import Retriever

state = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # runs once when the service starts
    state["retriever"] = Retriever(load_chunks("data/policies"))
    yield


app = FastAPI(lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={"error": "question must be a string of 1 to 1000 characters"},
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask")
def ask(body: AskRequest):
    if not body.question.strip():
        return JSONResponse(status_code=422, content={"error": "question must not be empty"})
    try:
        return answer_question(body.question, state["retriever"])
    except Exception:
        logger.exception("ask failed")
        return JSONResponse(status_code=500, content={"error": "internal error, please try again"})


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))