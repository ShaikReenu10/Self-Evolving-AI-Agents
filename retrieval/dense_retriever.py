import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from typing import List, Dict, Any

def tokenize_code(text: str) -> List[str]:
    # Extract identifiers, words, camelCase splits
    raw = re.findall(r'[A-Za-z_][A-Za-z0-9_]*', text.lower())
    return [w for w in raw if len(w) > 1]

class DenseRetriever:
    """
    Dense semantic retriever using TF-IDF / vector representations
    and cosine similarity.
    """
    def __init__(self):
        self.vectorizer = TfidfVectorizer(tokenizer=tokenize_code, token_pattern=None)
        self.matrix = None
        self.chunks = []

    def fit(self, chunks: List[Dict[str, Any]]):
        self.chunks = chunks
        if not chunks:
            return
        docs = [c.get('content', '') + ' ' + (c.get('function_name') or '') + ' ' + (c.get('class_name') or '') for c in chunks]
        self.matrix = self.vectorizer.fit_transform(docs)

    def search(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        if not self.chunks or self.matrix is None:
            return []
        try:
            q_vec = self.vectorizer.transform([query])
            sims = cosine_similarity(q_vec, self.matrix).ravel()
            max_sim = sims.max() if len(sims) > 0 and sims.max() > 0 else 1.0
            norm_sims = sims / max_sim if max_sim > 0 else sims

            results = []
            for idx in np.argsort(norm_sims)[::-1][:top_k]:
                item = dict(self.chunks[idx])
                item['dense_score'] = round(float(norm_sims[idx]), 4)
                results.append(item)
            return results
        except Exception:
            return [dict(c, dense_score=0.0) for c in self.chunks[:top_k]]
