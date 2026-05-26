"""Build the Chroma index from the seed dataset.

Run once before starting the server:

    python scripts/seed_rag.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running this file directly without an editable install.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from llm_observability.logging_config import configure_logging, get_logger  # noqa: E402
from llm_observability.rag.store import build_index  # noqa: E402


def main() -> None:
    configure_logging()
    log = get_logger("scripts.seed_rag")
    count = build_index()
    log.info("rag.index_built", documents=count)
    print(f"Indexed {count} documents.")


if __name__ == "__main__":
    main()
