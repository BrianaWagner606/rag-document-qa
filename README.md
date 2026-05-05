# RAG Document Q&A

Production-grade Retrieval-Augmented Generation (RAG) system on AWS. Upload PDF, TXT, or Markdown documents and ask natural language questions — the system retrieves semantically relevant passages using vector search and generates grounded answers using Claude on Amazon Bedrock.

## Architecture

```
User → ALB → ECS Fargate (FastAPI)
                 │
                 ├── POST /documents/upload
                 │     ├── Extract text (pypdf)
                 │     ├── Chunk (512 chars, 64-char overlap)
                 │     ├── Embed → Bedrock Titan Embed Text v2 (1024 dims)
                 │     ├── Index → OpenSearch Serverless (HNSW / Faiss)
                 │     └── Store original → S3 (KMS encrypted)
                 │
                 └── POST /query
                       ├── Embed query → Bedrock Titan
                       ├── k-NN search → top-5 chunks
                       └── Generate answer → Claude 3.5 Haiku
```

## Stack

| Layer | Service |
|---|---|
| API | FastAPI on ECS Fargate |
| Embeddings | Amazon Bedrock — Titan Embed Text v2 (1024 dims) |
| Generation | Amazon Bedrock — Claude 3.5 Haiku |
| Vector Store | Amazon OpenSearch Serverless (VECTORSEARCH type) |
| Document Store | Amazon S3 (versioning + KMS encryption) |
| Container Registry | Amazon ECR (scan on push) |
| Infrastructure | Terraform |

## Project Structure

```
rag-document-qa/
├── Dockerfile
├── requirements.txt
├── app/
│   ├── main.py                 # FastAPI app + lifespan startup
│   ├── routers/
│   │   ├── documents.py        # Upload endpoint
│   │   └── query.py            # Q&A endpoint
│   ├── services/
│   │   ├── embeddings.py       # Bedrock Titan embedding calls
│   │   ├── vector_store.py     # OpenSearch Serverless client
│   │   └── llm.py              # Bedrock Claude generation
│   └── utils/
│       └── chunking.py         # Recursive text chunker
└── terraform/
    ├── providers.tf
    ├── variables.tf
    ├── main.tf                 # VPC, ECR, ECS, ALB, IAM, S3
    ├── opensearch.tf           # OpenSearch Serverless collection + policies
    └── outputs.tf
```

## Prerequisites

1. AWS account with Bedrock model access enabled:
   - Bedrock Console → Model access → Enable: **Titan Embeddings V2** and **Claude 3.5 Haiku**
2. AWS CLI configured: `aws configure`
3. Terraform >= 1.5.0
4. Docker Desktop

## Deployment

### Step 1: Provision ECR

```bash
cd terraform/
terraform init
terraform apply -target=aws_ecr_repository.app
terraform output ecr_repository_url
```

### Step 2: Build and push image

```bash
ECR_URL=$(terraform output -raw ecr_repository_url)
REGION="us-east-1"

aws ecr get-login-password --region $REGION | \
  docker login --username AWS --password-stdin $ECR_URL

docker build -t rag-document-qa .
docker tag rag-document-qa:latest $ECR_URL:latest
docker push $ECR_URL:latest
```

### Step 3: Deploy full infrastructure

```bash
terraform apply -var="app_image=$ECR_URL:latest"
terraform output alb_dns_name
```

> **Cost note:** OpenSearch Serverless charges ~$0.24/hour minimum (2 OCUs). Run `terraform destroy` after testing.

## Usage

```bash
API="http://$(terraform output -raw alb_dns_name)"

# Upload a document
curl -X POST $API/documents/upload \
  -F "file=@/path/to/report.pdf"

# Ask a question
curl -X POST $API/query \
  -H "Content-Type: application/json" \
  -d '{"question": "What are the key findings?", "top_k": 5}'

# Health check
curl $API/health
```

## API Reference

### `POST /documents/upload`
Accepts PDF, TXT, MD — max 10 MB. Returns `document_id` and `chunk_count`.

### `POST /query`
```json
{ "question": "What is the refund policy?", "top_k": 5 }
```
Returns AI-generated answer plus source citations with relevance scores.

### `GET /health`
Returns `{"status": "healthy"}`.

## Architecture Decisions

- **Titan Embed v2 over v1:** 1024-dim embeddings at lower cost with better retrieval quality. `normalize=true` enables cosine similarity without post-processing.
- **OpenSearch Serverless VECTORSEARCH type:** Optimized for k-NN workloads — separate OCU pool from SEARCH type, Faiss HNSW indexing. Scales to zero when idle.
- **512-char chunks / 64-char overlap:** Sized to fit within Titan's 8K token context while remaining semantically coherent. Overlap prevents context loss at chunk boundaries.
- **ECS Fargate + task role:** No node management. IAM task role scoped to specific Bedrock model ARNs — least-privilege, zero hardcoded credentials.
- **S3 for originals + OpenSearch for chunks:** Keeps raw documents retrievable and independently auditable from the vector index.
