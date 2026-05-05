locals {
  # OpenSearch Serverless policy names: 3–32 chars, alphanumeric + hyphens
  aoss_prefix = "${var.project_name}-${var.environment}"
}

# Encryption policy — required before collection can be created
resource "aws_opensearchserverless_security_policy" "encryption" {
  name        = "${local.aoss_prefix}-enc"
  type        = "encryption"
  description = "AWS-owned KMS encryption for the RAG vector collection."
  policy = jsonencode({
    Rules = [{
      ResourceType = "collection"
      Resource     = ["collection/rag-docs-${var.environment}"]
    }]
    AWSOwnedKey = true
  })
}

# Network policy — allow HTTPS access from public internet (ALB → ECS → AOSS)
resource "aws_opensearchserverless_security_policy" "network" {
  name        = "${local.aoss_prefix}-net"
  type        = "network"
  description = "Public HTTPS access for the RAG vector collection."
  policy = jsonencode([{
    Rules = [
      {
        ResourceType = "collection"
        Resource     = ["collection/rag-docs-${var.environment}"]
      },
      {
        ResourceType = "dashboard"
        Resource     = ["collection/rag-docs-${var.environment}"]
      },
    ]
    AllowFromPublic = true
  }])
}

# Data access policy — grants the ECS task role index read/write permissions
resource "aws_opensearchserverless_access_policy" "docs" {
  name        = "${local.aoss_prefix}-access"
  type        = "data"
  description = "ECS task role access to the documents vector index."
  policy = jsonencode([{
    Rules = [
      {
        ResourceType = "collection"
        Resource     = ["collection/rag-docs-${var.environment}"]
        Permission = [
          "aoss:CreateCollectionItems",
          "aoss:DeleteCollectionItems",
          "aoss:UpdateCollectionItems",
          "aoss:DescribeCollectionItems",
        ]
      },
      {
        ResourceType = "index"
        Resource     = ["index/rag-docs-${var.environment}/*"]
        Permission = [
          "aoss:CreateIndex",
          "aoss:DeleteIndex",
          "aoss:UpdateIndex",
          "aoss:DescribeIndex",
          "aoss:ReadDocument",
          "aoss:WriteDocument",
        ]
      },
    ]
    Principal = [aws_iam_role.ecs_task.arn]
  }])
}

# The collection — depends on encryption + network policies, not the access policy
resource "aws_opensearchserverless_collection" "docs" {
  name        = "rag-docs-${var.environment}"
  type        = "VECTORSEARCH"
  description = "k-NN vector index for RAG document embeddings (Faiss HNSW)."

  depends_on = [
    aws_opensearchserverless_security_policy.encryption,
    aws_opensearchserverless_security_policy.network,
  ]
}
