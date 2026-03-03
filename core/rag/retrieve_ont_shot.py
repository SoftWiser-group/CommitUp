import re
import numpy as np
from typing import List, Dict, Optional, Tuple
from rank_bm25 import BM25Okapi

def retrieve_best_pair(
    query_diff: str,
    db: List[Dict[str, str]],
    reranker,
    *,
    top_k_bm25: int = 10
) -> Optional[Tuple[str, str]]:

    def tokenize(text: str):
        text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
        text = text.replace('_', ' ')
        tokens = re.findall(r'\w+|[^\w\s]', text)
        return [t.lower() for t in tokens if t.strip()]

    query = (query_diff or "").strip()
    if not query:
        return None

    docs = [(item.get("product_diff") or "") for item in db]
    if not any(isinstance(d, str) and d.strip() for d in docs):
        return None

    bm25 = BM25Okapi([tokenize(d) for d in docs])
    scores = bm25.get_scores(tokenize(query))

    k_raw = min(top_k_bm25, len(docs))
    sorted_idx = np.argsort(scores)[::-1][:k_raw]

    seen = set()
    candidates: List[Dict[str, str]] = []
    for idx in sorted_idx:
        item = db[idx]
        pd = (item.get("product_diff") or "").strip()
        if not pd:
            continue
        if pd == query:
            continue
        if pd in seen:
            continue
        seen.add(pd)
        candidates.append(item)
        if len(candidates) >= top_k_bm25:
            break

    if not candidates:
        return None

    pairs = [[query, c["product_diff"]] for c in candidates]
    rr_scores = reranker.compute_score(pairs)
    best_i = int(np.argmax(rr_scores))

    best = candidates[best_i]
    return best["product_diff"].strip(), (best.get("test_diff") or "").strip()