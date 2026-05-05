import os

import boto3
from opensearchpy import OpenSearch, RequestsHttpConnection
from requests_aws4auth import AWS4Auth


class VectorStore:
    """
    Client for Amazon OpenSearch Serverless (VECTORSEARCH collection).
    Uses Faiss HNSW k-NN indexing with cosine similarity.
    """

    INDEX_NAME = "documents"
    DIMS = 1024

    def __init__(self) -> None:
        host_raw = os.environ.get("OPENSEARCH_ENDPOINT", "")
        self._host = host_raw.replace("https://", "").replace("http://", "")
        self._region = os.environ.get("AWS_REGION", "us-east-1")

    def _auth(self) -> AWS4Auth:
        """Return fresh AWS4Auth credentials (handles ECS task credential rotation)."""
        creds = boto3.Session().get_credentials().get_frozen_credentials()
        return AWS4Auth(
            creds.access_key,
            creds.secret_key,
            self._region,
            "aoss",
            session_token=creds.token,
        )

    def _client(self) -> OpenSearch:
        return OpenSearch(
            hosts=[{"host": self._host, "port": 443}],
            http_auth=self._auth(),
            use_ssl=True,
            verify_certs=True,
            connection_class=RequestsHttpConnection,
            timeout=30,
        )

    def ensure_index(self) -> None:
        """Create the k-NN index if it does not already exist."""
        client = self._client()
        if not client.indices.exists(self.INDEX_NAME):
            client.indices.create(
                index=self.INDEX_NAME,
                body={
                    "settings": {"index": {"knn": True}},
                    "mappings": {
                        "properties": {
                            "embedding": {
                                "type": "knn_vector",
                                "dimension": self.DIMS,
                                "method": {
                                    "name": "hnsw",
                                    "space_type": "cosinesimil",
                                    "engine": "faiss",
                                    "parameters": {"ef_construction": 128, "m": 16},
                                },
                            },
                            "text": {"type": "text"},
                            "document_id": {"type": "keyword"},
                            "document_name": {"type": "keyword"},
                            "chunk_index": {"type": "integer"},
                        }
                    },
                },
            )

    def index_chunks(
        self,
        document_id: str,
        document_name: str,
        chunks: list[dict],
    ) -> None:
        """
        Bulk-index embedded chunks into OpenSearch.

        Args:
            chunks: List of dicts with keys: text, embedding, chunk_index.
        """
        client = self._client()
        actions: list[dict] = []
        for chunk in chunks:
            actions.append({"index": {"_index": self.INDEX_NAME}})
            actions.append(
                {
                    "text": chunk["text"],
                    "embedding": chunk["embedding"],
                    "document_id": document_id,
                    "document_name": document_name,
                    "chunk_index": chunk["chunk_index"],
                }
            )
        client.bulk(body=actions)

    def search(self, query_embedding: list[float], k: int = 5) -> list[dict]:
        """Return the k most semantically similar chunks."""
        client = self._client()
        response = client.search(
            index=self.INDEX_NAME,
            body={
                "size": k,
                "query": {
                    "knn": {
                        "embedding": {
                            "vector": query_embedding,
                            "k": k,
                        }
                    }
                },
                "_source": ["text", "document_id", "document_name", "chunk_index"],
            },
        )
        return [
            {
                "text": hit["_source"]["text"],
                "document_id": hit["_source"]["document_id"],
                "document_name": hit["_source"]["document_name"],
                "chunk_index": hit["_source"]["chunk_index"],
                "score": hit["_score"],
            }
            for hit in response["hits"]["hits"]
        ]

    def delete_document(self, document_id: str) -> None:
        """Remove all chunks for a given document from the index."""
        client = self._client()
        client.delete_by_query(
            index=self.INDEX_NAME,
            body={"query": {"term": {"document_id": document_id}}},
        )
