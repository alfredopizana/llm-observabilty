"""Pre-flight check: env vars, chroma index, optional connectivity.

    python scripts/verify_setup.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from llm_observability.config import get_settings  # noqa: E402


def main() -> int:
    settings = get_settings()
    problems: list[str] = []

    if settings.llm_provider == "anthropic" and not settings.anthropic_api_key:
        problems.append("LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is empty.")
    if settings.llm_provider == "openai" and not settings.openai_api_key:
        problems.append("LLM_PROVIDER=openai but OPENAI_API_KEY is empty.")

    if not settings.langsmith_enabled:
        print("[warn] LangSmith disabled (set LANGCHAIN_TRACING_V2=true + LANGCHAIN_API_KEY).")
    if not settings.betterstack_enabled:
        print("[warn] Better Stack disabled (set BETTERSTACK_SOURCE_TOKEN).")

    chroma_dir = Path(settings.chroma_persist_dir)
    if not any(chroma_dir.glob("*")):
        problems.append(
            f"Chroma directory {chroma_dir} is empty. Run scripts/seed_rag.py first."
        )

    if problems:
        print("Setup problems:")
        for p in problems:
            print(f"  - {p}")
        return 1

    print("Setup OK.")
    print(f"  llm_provider        = {settings.llm_provider}")
    print(f"  langsmith_enabled   = {settings.langsmith_enabled}")
    print(f"  betterstack_enabled = {settings.betterstack_enabled}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
