from __future__ import annotations

import logging
import time
from typing import Any

import anthropic
from anthropic import (
    Anthropic,
    APIError,
    APIStatusError,
    APIConnectionError,
    RateLimitError,
)

from codefixer.config import Config

logger = logging.getLogger(__name__)


class AnthropicClient:
    """Thin wrapper around the Anthropic Python SDK."""

    def __init__(self, config: Config):
        self._client = Anthropic(api_key=config.anthropic_api_key)
        self._model = config.anthropic_model
        self._max_tokens = config.anthropic_max_tokens
        self._temperature = config.anthropic_temperature

    @property
    def model(self) -> str:
        return self._model

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        """Synchronous LLM call with automatic retry."""
        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens or self._max_tokens,
            "temperature": temperature if temperature is not None else self._temperature,
            "system": [{"type": "text", "text": system_prompt}],
            "messages": [{"role": "user", "content": user_prompt}],
        }
        message = self._call_with_retry(kwargs)
        return self._extract_text(message)

    def generate_with_thinking(
        self,
        system_prompt: str,
        user_prompt: str,
        thinking_budget: int = 2048,
        max_tokens: int | None = None,
    ) -> tuple[str, str]:
        """Returns (visible_output_text, thinking_text). Uses Claude's extended thinking."""
        if max_tokens is not None and max_tokens < thinking_budget + 256:
            logger.warning(
                "max_tokens (%d) is very close to thinking_budget (%d); "
                "API may reject the request",
                max_tokens,
                thinking_budget,
            )
        actual_max = max_tokens or max(self._max_tokens, thinking_budget + 1024)
        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": actual_max,
            "thinking": {"type": "enabled", "budget_tokens": thinking_budget},
            "system": [{"type": "text", "text": system_prompt}],
            "messages": [{"role": "user", "content": user_prompt}],
        }
        message = self._call_with_retry(kwargs)
        return self._extract_text_and_thinking(message)

    def _call_with_retry(self, kwargs: dict, max_retries: int = 3) -> anthropic.types.Message:
        last_exc: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                return self._client.messages.create(**kwargs)
            except RateLimitError as e:
                last_exc = e
                wait = 2 ** attempt * 5
                logger.warning("Rate limited, retrying in %ds (attempt %d/%d)", wait, attempt + 1, max_retries)
                time.sleep(wait)
            except APIStatusError as e:
                if 500 <= e.status_code < 600:
                    last_exc = e
                    wait = 2 ** attempt * 5
                    logger.warning("Server error %d, retrying in %ds", e.status_code, wait)
                    time.sleep(wait)
                else:
                    raise
            except APIConnectionError as e:
                last_exc = e
                wait = 2 ** attempt * 5
                logger.warning("Connection error, retrying in %ds", wait)
                time.sleep(wait)
            except APIError as e:
                last_exc = e
                wait = 2 ** attempt * 5
                logger.warning("API error, retrying in %ds", wait)
                time.sleep(wait)

        raise RuntimeError(f"LLM call failed after {max_retries + 1} attempts") from last_exc

    @staticmethod
    def _extract_text(message: anthropic.types.Message) -> str:
        parts: list[str] = []
        for block in message.content:
            if block.type == "text":
                parts.append(block.text)
        return "\n".join(parts)

    @staticmethod
    def _extract_text_and_thinking(message: anthropic.types.Message) -> tuple[str, str]:
        visible: list[str] = []
        thinking: list[str] = []
        for block in message.content:
            if block.type == "text":
                visible.append(block.text)
            elif block.type == "thinking":
                thinking.append(block.thinking)
        return "\n".join(visible), "\n".join(thinking)
