from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.routers import documents, query
from app.services.vector_store import VectorStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    vs = VectorStore()
    vs.ensure_index()
    yield


app = FastAPI(
    title="RAG Document Q&A",
    description="Upload documents and ask natural language questions using AWS Bedrock + OpenSearch Serverless.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(documents.router, prefix="/documents", tags=["documents"])
app.include_router(query.router, prefix="/query", tags=["query"])


@app.get("/health", tags=["ops"])
def health():
    return {"status": "healthy", "service": "rag-document-qa"}


@app.get("/", tags=["ops"])
def root():
    return {
        "service": "RAG Document Q&A",
        "endpoints": {
            "upload": "POST /documents/upload",
            "query": "POST /query",
            "health": "GET /health",
        },
    }
