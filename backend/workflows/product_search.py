"""Optional semantic recall for filing passages omitted by the lexical ranking."""

import json
import logging
import math
import os
from http.client import HTTPException
from urllib.request import Request, urlopen

from data.filing_text import OTHER_HEADING, FilingPassage


logger = logging.getLogger(__name__)
SEARCH_QUERIES = (
    "What products, brands, models and product families does the company sell?",
    "Which applications, platforms and services does the company offer to customers?",
)


def _embeddings(model: str, texts: list[str]) -> list[list[float]]:
    base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    vectors = []
    for offset in range(0, len(texts), 32):
        batch = texts[offset:offset + 32]
        request = Request(
            f"{base}/api/embed",
            data=json.dumps({"model": model, "input": batch}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=30) as response:
            results = json.load(response)["embeddings"]
        if len(results) != len(batch):
            raise ValueError("Incomplete embedding batch")
        for vector in results:
            length = math.hypot(*vector)
            if not length or not math.isfinite(length):
                raise ValueError("Invalid embedding")
            vectors.append([value / length for value in vector])
    return vectors


def semantic_passages(corpus: list[FilingPassage], selected: list[FilingPassage]) -> list[FilingPassage]:
    model = os.getenv("OLLAMA_EMBED_MODEL", "").strip()
    if not model:
        return []
    seen = {p.text for p in selected}
    remaining = []
    for passage in corpus:
        if passage.text not in seen and any(passage.sentences) and not OTHER_HEADING.search(passage.section):
            remaining.append(passage)
            seen.add(passage.text)
    if not remaining:
        return []
    try:
        texts = [*SEARCH_QUERIES, *(f"{p.section}\n{p.text}" for p in remaining)]
        vectors = _embeddings(model, texts)
        queries = vectors[:len(SEARCH_QUERIES)]
        scores = [
            max(sum(a * b for a, b in zip(vector, query, strict=True)) for query in queries)
            for vector in vectors[len(queries):]
        ]
    except (OSError, HTTPException, ValueError, TypeError, KeyError) as exc:
        logger.warning("Semantic retrieval unavailable, keeping lexical selection: %s", exc)
        return []
    return [remaining[i] for i in sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:3]]
