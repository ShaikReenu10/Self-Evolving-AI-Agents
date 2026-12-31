import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from config.loader import get_fault_localization_config
from retrieval.symbol_extractor import extract_symbols_from_query, calculate_symbol_match_score

class FaultLocalizer:
    """
    Multi-Signal Fault Localization Agent.
    Computes suspiciousness score:
    FaultScore = w1 * stack_trace + w2 * retrieval + w3 * symbol_match + w4 * test_failure + w5 * historical
    Outputs ranked suspicious files, classes, and methods with confidence and reasons.
    """
    def __init__(self, weights: Optional[Dict[str, float]] = None):
        cfg = get_fault_localization_config()
        w = weights or cfg.get('weights', {})
        self.w1_stack = float(w.get('w1_stack_trace', 0.30))
        self.w2_retrieval = float(w.get('w2_retrieval', 0.25))
        self.w3_symbol = float(w.get('w3_symbol_match', 0.20))
        self.w4_test = float(w.get('w4_test_failure', 0.15))
        self.w5_hist = float(w.get('w5_historical', 0.10))

    def localize(self, candidate_chunks: List[Dict[str, Any]],
                 bug_report: Dict[str, Any],
                 historical_experiences: Optional[List[Dict[str, Any]]] = None,
                 test_output: str = '') -> List[Dict[str, Any]]:
        """
        Ranks suspicious code locations across candidate chunks and returns sorted list.
        """
        if not candidate_chunks:
            return []

        stack_trace = (bug_report.get('stack_trace') or '').lower()
        failing_test = (bug_report.get('failing_test') or '').lower()
        title_desc = f"{bug_report.get('title', '')} {bug_report.get('description', '')}".lower()
        query_text = f"{title_desc} {stack_trace} {failing_test}"
        query_symbols = extract_symbols_from_query(query_text)

        hist_symbols = set()
        if historical_experiences:
            for exp in historical_experiences:
                for s in exp.get('symbols', []):
                    hist_symbols.add(s.lower())

        ranked_results = []
        seen = set()

        for c in candidate_chunks:
            file_path = c.get('file_path', '')
            func_name = c.get('function_name', '')
            class_name = c.get('class_name', '')
            line_no = c.get('start_line', 1)
            identifier = (file_path, class_name, func_name)

            if identifier in seen:
                continue
            seen.add(identifier)

            file_stem = Path(file_path).stem.lower()
            file_lower = file_path.lower()
            func_lower = func_name.lower() if func_name and func_name != 'module' else ''
            class_lower = class_name.lower() if class_name else ''

            reasons = []

            # 1. Stack Trace Signal
            s_score = 0.0
            if file_lower in stack_trace or file_stem in stack_trace:
                s_score += 0.60
                reasons.append("File appears in stack trace frame")
            if func_lower and func_lower in stack_trace:
                s_score += 0.40
                reasons.append(f"Function {func_name}() found in stack trace call stack")
            s_score = min(1.0, s_score)

            # 2. Retrieval Score
            r_score = float(c.get('hybrid_score', 0.0) or c.get('dense_score', 0.0) or 0.0)
            if r_score > 0.4:
                reasons.append(f"Strong semantic/lexical similarity (score {round(r_score, 2)})")

            # 3. Symbol Match Score
            sym_score = calculate_symbol_match_score(c, query_symbols)
            if sym_score > 0.3:
                reasons.append("Exact identifier/class/method symbol match")

            # 4. Test Failure Signal
            t_score = 0.0
            test_text = (test_output + " " + failing_test).lower()
            if file_stem in test_text:
                t_score += 0.50
                reasons.append("Target of failing assertion in test run")
            if func_lower and func_lower in test_text:
                t_score += 0.50
                reasons.append(f"Failing test exercises {func_name}")
            t_score = min(1.0, t_score)

            # 5. Historical Signal
            h_score = 0.0
            chunk_syms = set(s.lower() for s in c.get('symbols', []))
            if hist_symbols and chunk_syms:
                overlap = len(hist_symbols.intersection(chunk_syms))
                if overlap > 0:
                    h_score = min(1.0, 0.3 * overlap)
                    reasons.append(f"Corresponds to symbols repaired in previous episodes ({overlap} matches)")

            # Combined Fault Suspiciousness Score
            fault_score = (
                self.w1_stack * s_score +
                self.w2_retrieval * r_score +
                self.w3_symbol * sym_score +
                self.w4_test * t_score +
                self.w5_hist * h_score
            )

            reason_str = "; ".join(reasons) if reasons else "Contextually related code block."

            ranked_results.append({
                'file_path': file_path,
                'class_name': class_name,
                'function_name': func_name,
                'line_number': line_no,
                'retrieval_score': round(r_score, 4),
                'stack_trace_score': round(s_score, 4),
                'symbol_match_score': round(sym_score, 4),
                'test_evidence': round(t_score, 4),
                'historical_score': round(h_score, 4),
                'final_score': round(fault_score, 4),
                'reason': reason_str
            })

        ranked_results.sort(key=lambda x: x['final_score'], reverse=True)

        for i, item in enumerate(ranked_results, 1):
            item['rank'] = i

        return ranked_results
