"""Chroma vector store wrapper.

Single source of truth for how the RAG index is built and queried. Uses a
local sentence-transformers embedding model so the demo doesn't need a
remote embeddings provider.
"""

from __future__ import annotations

from pathlib import Path

from langchain_chroma import Chroma
from langchain_community.embeddings import SentenceTransformerEmbeddings
from langchain_core.documents import Document

from ..config import get_settings
from .seed_data import CLIENTS

COLLECTION_NAME = "clients"


def _embeddings() -> SentenceTransformerEmbeddings:
    return SentenceTransformerEmbeddings(model_name=get_settings().embedding_model)


def _persist_path() -> Path:
    path = Path(get_settings().chroma_persist_dir).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_store() -> Chroma:
    """Open the existing Chroma index. Caller must have run ``build_index`` first."""
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=_embeddings(),
        persist_directory=str(_persist_path()),
    )


def build_index() -> int:
    """(Re)build the index from the seed dataset. Returns the doc count."""
    documents = [
        Document(
            page_content=client.to_document(),
            metadata={
                "rut": client.rut,
                "name": client.name,
                "segment": client.segment,
            },
        )
        for client in CLIENTS
    ]
    store = Chroma.from_documents(
        documents=documents,
        embedding=_embeddings(),
        collection_name=COLLECTION_NAME,
        persist_directory=str(_persist_path()),
    )
    # langchain-chroma >=0.1 persists automatically; the call below is a no-op
    # on newer versions but harmless if present.
    if hasattr(store, "persist"):
        store.persist()
    return len(documents)
