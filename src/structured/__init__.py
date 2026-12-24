"""Shared local configuration. Legacy mode needs no new dependencies."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    pass
else:
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def enabled():
    return os.getenv("RETRIEVAL_MODE", "legacy") == "structured"


def validate_settings():
    """Reject incompatible settings without printing credentials."""
    for name, allowed in {
        "RETRIEVAL_MODE": ("legacy", "structured"),
        "EMBEDDING_DEVICE": ("cpu", "auto", "cuda"),
        "GRAPH_ENABLED": ("true", "false", "1", "0", "yes", "no"),
    }.items():
        if os.getenv(name, allowed[0]) not in allowed:
            raise ValueError(f"Invalid {name}")
    for key, low, high in (
        ("INGEST_MAX_RETRIES", 0, 5), ("EMBEDDING_BATCH_SIZE", 1, 512),
        ("CONTEXT_MAX_CHUNKS", 1, 30), ("RRF_K", 1, 1000),
        ("DENSE_TOP_K", 1, 1000), ("LEXICAL_TOP_K", 1, 1000),
        ("GRAPH_PAPER_LIMIT", 1, 100), ("QDRANT_TIMEOUT", 1, 300),
    ):
        if key in os.environ and not low <= int(os.environ[key]) <= high:
            raise ValueError(f"Invalid {key}")
    names = [os.getenv(k.upper()+"_COLLECTION", k+"_index") for k in ("paper","section","chunk")]
    if not all(names) or len(set(names)) != 3:
        raise ValueError("Set three different collection names")


validate_settings()
