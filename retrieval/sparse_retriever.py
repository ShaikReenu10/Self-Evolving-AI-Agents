import re
import numpy as np
from typing import List, Dict, Any
from rank_bm25 import BM25Okapi
from .symbol_extractor import extract_symbols_from_query, calculate_symbol_match_score

def tokenize_code(text: str) -> List[str]:
    raw = re.findall(r'[A-Za-z_][A-Za-z0-9_]*', text.lower())
    return [w for w in raw if len(w) > 1]

class SparseRetriever:
    """
    Sparse lexical retriever using BM25 and exact code-symbol matching.
    Identifies exact:
    - Class names
    - Function names
    - Variable names
    - Method names
    - File names
    - Error messages
    - Stack-trace symbols
    - API names
    - Imports
    - Identifiers
    """
    def __init__(self):
        self.bm25 = None
        self.chunks = []
        self.tokenized_corpus = []

    def fit(self, chunks: List[Dict[str, Any]]):
        self.chunks = chunks
        if not chunks:
            return
        self.tokenized_corpus = []
        for c in chunks:
            # Enrich lexical representation with symbols and names
            symbols = c.get('symbols', [])
            text = (
                c.get('content', '') + ' ' +
                (c.get('function_name') or '') + ' ' +
                (c.get('class_name') or '') + ' ' +
                (c.get('file_path') or '') + ' ' +
                ' '.join(symbols)
            )
            tokens = tokenize_code(text)
            self.tokenized_corpus.append(tokens if tokens else ['empty'])
        self.bm25 = BM25Okapi(self.tokenized_corpus)

    def search(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        if not self.chunks or self.bm25 is None:
            return []

        q_tokens = tokenize_code(query)
        if not q_tokens:
            q_tokens = ['error']

        raw_scores = self.bm25.get_scores(q_tokens)
        max_score = raw_scores.max() if len(raw_scores) > 0 and raw_scores.max() > 0 else 1.0
        norm_scores = raw_scores / max_score if max_score > 0 else raw_scores

        query_symbols = extract_symbols_from_query(query)
        results = []
        for idx in range(len(self.chunks)):
            item = dict(self.chunks[idx])
            bm25_score = float(norm_scores[idx])
            sym_score = calculate_symbol_match_score(item, query_symbols)
            # Combine BM25 with explicit symbol boost for sparse retrieval
            sparse_score = 0.65 * bm25_score + 0.35 * sym_score
            item['bm25_score'] = round(bm25_score, 4)
            item['symbol_score'] = round(sym_score, 4)
            item['sparse_score'] = round(min(1.0, sparse_score), 4)
            results.append(item)

        results.sort(key=lambda x: x['sparse_score'], reverse=True)
        return results[:top_k]
