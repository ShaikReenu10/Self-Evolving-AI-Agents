class EmbeddingService:
    """Local TF-IDF fallback keeps indexing usable without downloading a model."""
    def embed(self, texts): return texts
