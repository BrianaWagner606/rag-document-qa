from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.embeddings import EmbeddingService
from app.services.llm import LLMService
from app.services.vector_store import VectorStore

router = APIRouter()

_embedding_svc = EmbeddingService()
_vector_store = VectorStore()
_llm_svc = LLMService()


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)


class Source(BaseModel):
    document_name: str
    document_id: str
    chunk_index: int
    relevance_score: float


class QueryResponse(BaseModel):
    question: str
    answer: str
    sources: list[Source]


@router.post("/", response_model=QueryResponse)
async def query_documents(request: QueryRequest):
    """
    Answer a natural language question using RAG:
    1. Embed the question with Bedrock Titan.
    2. Retrieve the top-k semantically similar chunks from OpenSearch.
    3. Generate a grounded answer with Claude 3.5 Haiku.
    """
    query_embedding = _embedding_svc.embed(request.question)
    chunks = _vector_store.search(query_embedding, k=request.top_k)

    if not chunks:
        return QueryResponse(
            question=request.question,
            answer=(
                "No documents have been indexed yet. "
                "Please upload documents via POST /documents/upload first."
            ),
            sources=[],
        )

    answer = _llm_svc.answer(request.question, chunks)

    sources = [
        Source(
            document_name=c["document_name"],
            document_id=c["document_id"],
            chunk_index=c["chunk_index"],
            relevance_score=round(c["score"], 4),
        )
        for c in chunks
    ]

    return QueryResponse(question=request.question, answer=answer, sources=sources)
