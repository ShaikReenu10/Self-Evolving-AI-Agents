from .hybrid_retriever import retrieve

def search(chunks, query, limit=8): return retrieve(chunks, query, alpha=1.0, limit=limit)
