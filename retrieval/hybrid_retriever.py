from typing import List, Dict, Any, Optional
from config.loader import get_retrieval_config
from .dense_retriever import DenseRetriever
from .sparse_retriever import SparseRetriever
from .reranker import SymbolAwareReranker

class HybridRetriever:
    """
    Hybrid Dense + Sparse Repository Retrieval.
    Combines:
      DenseScore (semantic similarity)
      SparseScore (BM25 lexical + exact symbol matching)
    HybridScore = alpha * DenseScore + beta * SparseScore
    Configured via config/retrieval.yaml
    """
    def __init__(self, alpha: Optional[float] = None, beta: Optional[float] = None,
                 top_k_dense: Optional[int] = None, top_k_sparse: Optional[int] = None,
                 final_top_k: Optional[int] = None):
        cfg = get_retrieval_config()
        self.alpha = float(alpha if alpha is not None else cfg.get('dense_weight', 0.6))
        self.beta = float(beta if beta is not None else cfg.get('sparse_weight', 0.4))
        self.top_k_dense = int(top_k_dense if top_k_dense is not None else cfg.get('top_k_dense', 10))
        self.top_k_sparse = int(top_k_sparse if top_k_sparse is not None else cfg.get('top_k_sparse', 10))
        self.final_top_k = int(final_top_k if final_top_k is not None else cfg.get('final_top_k', 8))
        symbol_boost = float(cfg.get('symbol_boost', 0.25))

        self.dense_retriever = DenseRetriever()
        self.sparse_retriever = SparseRetriever()
        self.reranker = SymbolAwareReranker(symbol_boost=symbol_boost)
        self.chunks = []

    def fit(self, chunks: List[Dict[str, Any]]):
        self.chunks = chunks
        if chunks:
            self.dense_retriever.fit(chunks)
            self.sparse_retriever.fit(chunks)

    def retrieve(self, chunks: Optional[List[Dict[str, Any]]] = None, query: str = '',
                 alpha: Optional[float] = None, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        if chunks is not None:
            self.fit(chunks)

        if not self.chunks or not query.strip():
            return []

        use_alpha = self.alpha if alpha is None else float(alpha)
        use_beta = self.beta if alpha is None else (1.0 - use_alpha)
        use_limit = limit if limit is not None else self.final_top_k

        # 1. Retrieve Dense
        dense_results = self.dense_retriever.search(query, top_k=self.top_k_dense)
        dense_map = {(c.get('file_path'), c.get('start_line'), c.get('end_line')): c.get('dense_score', 0.0) for c in dense_results}

        # 2. Retrieve Sparse (BM25 + exact symbols)
        sparse_results = self.sparse_retriever.search(query, top_k=self.top_k_sparse)
        sparse_map = {(c.get('file_path'), c.get('start_line'), c.get('end_line')): c for c in sparse_results}

        # 3. Merge candidates
        candidates = []
        all_keys = set(dense_map.keys()).union(set(sparse_map.keys()))

        # Look up chunk by key
        chunk_dict = {(c.get('file_path'), c.get('start_line'), c.get('end_line')): c for c in self.chunks}

        for key in all_keys:
            base_chunk = chunk_dict.get(key)
            if not base_chunk:
                continue
            item = dict(base_chunk)
            d_score = dense_map.get(key, 0.0)
            s_item = sparse_map.get(key)
            s_score = s_item.get('sparse_score', 0.0) if s_item else 0.0
            bm25_score = s_item.get('bm25_score', 0.0) if s_item else 0.0
            sym_score = s_item.get('symbol_score', 0.0) if s_item else 0.0

            hybrid_score = use_alpha * d_score + use_beta * s_score

            item['dense_score'] = round(float(d_score), 4)
            item['bm25_score'] = round(float(bm25_score), 4)
            item['symbol_score'] = round(float(sym_score), 4)
            item['sparse_score'] = round(float(s_score), 4)
            item['hybrid_score'] = round(float(hybrid_score), 4)
            candidates.append(item)

        # 4. Rerank using code symbols and stack-trace guidance
        reranked = self.reranker.rerank(candidates, query, final_top_k=use_limit)
        return reranked

def retrieve(chunks: List[Dict[str, Any]], query: str, alpha: float = 0.55, limit: int = 8) -> List[Dict[str, Any]]:
    """
    Convenience function matching existing API for backward compatibility.
    """
    retriever = HybridRetriever(alpha=alpha, beta=1.0 - alpha, final_top_k=limit)
    return retriever.retrieve(chunks=chunks, query=query, alpha=alpha, limit=limit)
