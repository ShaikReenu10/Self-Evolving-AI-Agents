from typing import List, Dict, Any
from .symbol_extractor import extract_symbols_from_query, calculate_symbol_match_score

class SymbolAwareReranker:
    """
    Reranks candidate chunks by combining dense scores, sparse scores,
    explicit symbol matches, and stack-trace evidence.
    """
    def __init__(self, symbol_boost: float = 0.25):
        self.symbol_boost = symbol_boost

    def rerank(self, candidates: List[Dict[str, Any]], query: str, final_top_k: int = 8) -> List[Dict[str, Any]]:
        if not candidates:
            return []

        query_symbols = extract_symbols_from_query(query)
        seen_keys = set()
        unique_candidates = []

        for c in candidates:
            key = (c.get('file_path'), c.get('start_line'), c.get('end_line'))
            if key in seen_keys:
                continue
            seen_keys.add(key)

            # Recompute or boost symbol score
            sym_score = c.get('symbol_score') or calculate_symbol_match_score(c, query_symbols)
            c['symbol_score'] = round(float(sym_score), 4)

            # Check if mentioned in stack trace
            stack_boost = 0.0
            file_path = (c.get('file_path') or '').lower()
            func_name = (c.get('function_name') or '').lower()
            query_lower = query.lower()

            if file_path and file_path in query_lower:
                stack_boost += 0.15
            if func_name and func_name != 'module' and func_name in query_lower:
                stack_boost += 0.15

            c['stack_evidence'] = round(stack_boost, 4)
            # Refine hybrid score with symbol and stack evidence
            base_hybrid = c.get('hybrid_score', 0.0)
            adjusted_score = base_hybrid * (1.0 - self.symbol_boost) + (sym_score + stack_boost) * self.symbol_boost
            c['rerank_score'] = round(min(1.0, adjusted_score), 4)
            # Ensure hybrid_score reflects best score
            c['hybrid_score'] = c['rerank_score']
            unique_candidates.append(c)

        unique_candidates.sort(key=lambda x: x.get('rerank_score', 0.0), reverse=True)
        return unique_candidates[:final_top_k]
