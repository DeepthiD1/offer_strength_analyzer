"""Minimal OpenAI chat client limited to explanation-only prompts."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from .config import get_settings

logger = logging.getLogger(__name__)


class AIClient:
    """Wraps GPT-4o-mini access with graceful degradation when absent."""

    def __init__(self) -> None:
        self.settings = get_settings()

    async def generate_explanation(self, *, prompt: str, fallback: str) -> str:
        """Send a chat completion request or fall back to deterministic messaging."""
        if not self.settings.openai_api_key:
            return fallback

        payload: dict[str, Any] = {
            "model": self.settings.openai_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You translate structured offer scoring data into concise, "
                        "actionable insights for real-estate buyers and sellers."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 350,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.openai_api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.settings.openai_timeout_seconds) as client:
                response = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:  # pragma: no cover - network variability
            logger.warning("AI request failed: %s", exc)
            return fallback

        try:
            content = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError):  # pragma: no cover - API schema mismatch
            logger.error("Unexpected AI response payload: %s", data)
            return fallback

        return content or fallback
