"""Build the LangChain agent executor with provider switch.

The factory caches one executor per provider+model combination. The tools and
the system prompt are stable for a process lifetime; the LLM client is
expensive to construct, so we don't want to do it per request.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from ..config import get_settings
from .prompts import SYSTEM_PROMPT
from .tools import ALL_TOOLS


def _build_llm() -> BaseChatModel:
    settings = get_settings()
    if settings.llm_provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=settings.anthropic_model,
            api_key=settings.anthropic_api_key,
            temperature=0,
            max_tokens=1024,
        )
    if settings.llm_provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            temperature=0,
            max_tokens=1024,
        )
    raise ValueError(f"Unknown LLM provider: {settings.llm_provider}")


def _build_prompt() -> ChatPromptTemplate:
    return ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
            MessagesPlaceholder(variable_name="chat_history", optional=True),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ]
    )


@lru_cache(maxsize=4)
def get_agent_executor() -> AgentExecutor:
    llm = _build_llm()
    prompt = _build_prompt()
    agent = create_tool_calling_agent(llm=llm, tools=ALL_TOOLS, prompt=prompt)
    return AgentExecutor(
        agent=agent,
        tools=ALL_TOOLS,
        # ``return_intermediate_steps`` lets us count tool calls per request
        # without depending on LangSmith being on.
        return_intermediate_steps=True,
        max_iterations=5,
        verbose=False,
    )


def run_agent(user_input: str, metadata: dict[str, Any]) -> dict[str, Any]:
    """Invoke the agent with metadata that LangSmith will record on every run.

    ``metadata`` should at least contain ``correlation_id``, ``user_id`` and
    ``role``. Anything else added here becomes filterable in the LangSmith UI.
    """
    executor = get_agent_executor()
    return executor.invoke(
        {"input": user_input},
        config={"metadata": metadata, "tags": [f"role:{metadata.get('role', 'unknown')}"]},
    )
