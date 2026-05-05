def chunk_text(text: str, chunk_size: int = 512, overlap: int = 64) -> list[str]:
    """
    Split text into overlapping chunks, preferring to break at natural boundaries
    (paragraph, sentence, word) to preserve semantic coherence.

    Args:
        text:       Input text to split.
        chunk_size: Target maximum chunk size in characters.
        overlap:    Number of characters to overlap between consecutive chunks.

    Returns:
        List of non-empty text chunks.
    """
    text = text.strip()
    if not text:
        return []

    if len(text) <= chunk_size:
        return [text]

    # Natural break points in priority order
    separators = ["\n\n", "\n", ". ", "! ", "? ", "; ", " "]

    chunks: list[str] = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        # If not at the end of the text, try to snap to a natural boundary
        if end < len(text):
            for sep in separators:
                pos = text.rfind(sep, start + chunk_size // 2, end)
                if pos != -1:
                    end = pos + len(sep)
                    break

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        next_start = end - overlap
        # Guard against infinite loops when overlap >= chunk progress
        if next_start <= start:
            next_start = start + max(1, chunk_size - overlap)
        start = next_start

    return chunks
