import json
import os

import boto3


class EmbeddingService:
    """Wraps Amazon Bedrock Titan Embed Text v2 for generating dense vector embeddings."""

    MODEL_ID = "amazon.titan-embed-text-v2:0"
    DIMENSIONS = 1024
    MAX_CHARS = 8000  # conservative limit well within Titan's 8K token context

    def __init__(self) -> None:
        self._client = boto3.client(
            "bedrock-runtime",
            region_name=os.environ.get("AWS_REGION", "us-east-1"),
        )

    def embed(self, text: str) -> list[float]:
        """Embed a single text string. Returns a 1024-dim normalized vector."""
        body = json.dumps(
            {
                "inputText": text[: self.MAX_CHARS],
                "dimensions": self.DIMENSIONS,
                "normalize": True,
            }
        )
        response = self._client.invoke_model(
            modelId=self.MODEL_ID,
            body=body,
            contentType="application/json",
            accept="application/json",
        )
        result = json.loads(response["body"].read())
        return result["embedding"]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts sequentially (Titan v2 has no batch endpoint)."""
        return [self.embed(t) for t in texts]
