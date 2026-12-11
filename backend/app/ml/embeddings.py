"""
Embedding model registry (Phase 2.4b, docs/backend/10-document-intelligence-and-rag.md §10.4).
Only one model is wired up for now (a small CPU-friendly bi-encoder); the registry exists so a
second model, or a settings-driven active-model switch (Phase 2.5+, once platform_settings
exists), is additive rather than a rewrite.
"""

import threading
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class EmbeddingModelDescriptor:
    id: str
    hf_name: str
    dim: int
    device: Literal["cpu", "cuda"]
    max_tokens: int


EMBEDDING_REGISTRY: dict[str, EmbeddingModelDescriptor] = {
    "bge-small-en": EmbeddingModelDescriptor(
        id="bge-small-en", hf_name="BAAI/bge-small-en-v1.5", dim=384, device="cpu", max_tokens=512
    ),
}

ACTIVE_EMBEDDING_MODEL_ID = "bge-small-en"

_model_cache: dict[str, object] = {}
_lock = threading.Lock()


def _load_model(model_id: str):
    from sentence_transformers import SentenceTransformer

    descriptor = EMBEDDING_REGISTRY[model_id]
    with _lock:
        if model_id not in _model_cache:
            _model_cache[model_id] = SentenceTransformer(descriptor.hf_name, device=descriptor.device)
        return _model_cache[model_id]


def embed_texts(model_id: str, texts: list[str]) -> list[list[float]]:
    """Real sentence-embedding inference — never a fabricated or random vector."""
    if model_id not in EMBEDDING_REGISTRY:
        raise ValueError(f"Unknown embedding model id: {model_id}")
    if not texts:
        return []
    model = _load_model(model_id)
    vectors = model.encode(texts, normalize_embeddings=True)
    return [v.tolist() for v in vectors]


def embed_query(model_id: str, text: str) -> list[float]:
    return embed_texts(model_id, [text])[0]
