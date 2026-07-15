"""LLM wiring.

We use LangChain's `with_structured_output` so the model returns validated
Pydantic objects directly - no fragile JSON parsing on our side.
"""

from __future__ import annotations

from typing import TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import BaseModel
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .config import settings

T = TypeVar("T", bound=BaseModel)


def build_chat_model() -> BaseChatModel:
    """Return a configured ChatOpenAI instance."""
    return ChatOpenAI(
        model=settings.model,
        temperature=settings.temperature,
        timeout=settings.request_timeout_s,
    )


def structured(model: BaseChatModel, schema: type[T]) -> BaseChatModel:
    """Bind a Pydantic schema so the model returns instances of `schema`."""
    return model.with_structured_output(schema)


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=20),
    retry=retry_if_exception_type(Exception),
)
def invoke_with_retry(chain, inputs: dict):
    """Invoke a LangChain runnable with bounded retries."""
    return chain.invoke(inputs)
