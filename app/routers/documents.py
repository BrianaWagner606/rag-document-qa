import io
import os
import uuid

import boto3
from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel
from pypdf import PdfReader

from app.services.embeddings import EmbeddingService
from app.services.vector_store import VectorStore
from app.utils.chunking import chunk_text

router = APIRouter()

_embedding_svc = EmbeddingService()
_vector_store = VectorStore()
_s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-east-1"))

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB


class DocumentResponse(BaseModel):
    document_id: str
    filename: str
    chunk_count: int
    status: str


def _extract_text(content: bytes, filename: str) -> str:
    ext = os.path.splitext(filename.lower())[1]
    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    return content.decode("utf-8", errors="replace")


@router.post("/upload", response_model=DocumentResponse, status_code=201)
async def upload_document(file: UploadFile = File(...)):
    """
    Upload a document (PDF, TXT, MD). The file is:
    1. Stored as-is in S3 for audit/retrieval.
    2. Chunked, embedded via Bedrock Titan, and indexed in OpenSearch Serverless.
    """
    ext = os.path.splitext(file.filename.lower())[1]
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Supported: {', '.join(SUPPORTED_EXTENSIONS)}",
        )

    content = await file.read()
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="File must be under 10 MB.")

    document_id = str(uuid.uuid4())

    # Store original in S3
    bucket = os.environ.get("S3_BUCKET")
    if bucket:
        _s3.put_object(
            Bucket=bucket,
            Key=f"documents/{document_id}/{file.filename}",
            Body=content,
            ContentType=file.content_type or "application/octet-stream",
        )

    # Extract, chunk, embed, and index
    text = _extract_text(content, file.filename)
    chunks = chunk_text(text, chunk_size=512, overlap=64)

    if not chunks:
        raise HTTPException(
            status_code=422,
            detail="Could not extract readable text from this document.",
        )

    embedded_chunks = [
        {
            "text": chunk,
            "embedding": _embedding_svc.embed(chunk),
            "chunk_index": i,
        }
        for i, chunk in enumerate(chunks)
    ]

    _vector_store.index_chunks(document_id, file.filename, embedded_chunks)

    return DocumentResponse(
        document_id=document_id,
        filename=file.filename,
        chunk_count=len(chunks),
        status="indexed",
    )
