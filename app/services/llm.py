import json
import os

import boto3


class LLMService:
    """Wraps Amazon Bedrock Claude 3.5 Haiku for grounded answer generation."""

    MODEL_ID = "anthropic.claude-3-5-haiku-20241022-v1:0"
    MAX_TOKENS = 1024

    def __init__(self) -> None:
        self._client = boto3.client(
            "bedrock-runtime",
            region_name=os.environ.get("AWS_REGION", "us-east-1"),
        )

    def answer(self, question: str, context_chunks: list[dict]) -> str:
        """
        Generate a grounded answer using retrieved document chunks as context.

        Args:
            question:       The user's natural language question.
            context_chunks: Retrieved chunks from the vector store, each containing
                            'text', 'document_name', and 'chunk_index'.

        Returns:
            AI-generated answer string, grounded in the provided context.
        """
        context = "\n\n".join(
            f"[Source: {c['document_name']}, chunk {c['chunk_index']}]\n{c['text']}"
            for c in context_chunks
        )

        prompt = (
            "You are a precise assistant that answers questions based solely on the "
            "provided document excerpts. Do not use outside knowledge.\n\n"
            f"<documents>\n{context}\n</documents>\n\n"
            f"<question>{question}</question>\n\n"
            "Answer the question using only information from the documents above. "
            "Cite the source document name for each key claim. "
            "If the answer is not contained in the documents, respond: "
            "'The provided documents do not contain enough information to answer this question.'"
        )

        response = self._client.invoke_model(
            modelId=self.MODEL_ID,
            body=json.dumps(
                {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": self.MAX_TOKENS,
                    "messages": [{"role": "user", "content": prompt}],
                }
            ),
            contentType="application/json",
            accept="application/json",
        )
        result = json.loads(response["body"].read())
        return result["content"][0]["text"]
