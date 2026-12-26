from __future__ import annotations

import json
import math
from typing import Any, Optional

import httpx

from app.core.config import get_settings


class IntegrationNotConfiguredError(RuntimeError):
    """Raised when an external AI/Compiler/Storage provider lacks required credentials."""


class AIAdapter:
    """
    Provider-independent LLM & embedding adapter.
    Supports: openai, gemini, openrouter, ollama.
    Honest behavior: NEVER fabricates AI outputs when AI_PROVIDER/API key is missing.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_configured(self) -> bool:
        return self.settings.ai_configured

    @property
    def embedding_configured(self) -> bool:
        return self.settings.embedding_configured

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.settings.ai_provider or "none",
            "model": self.settings.ai_model or None,
            "configured": self.is_configured,
            "embedding_provider": self.settings.embedding_provider or "none",
            "embedding_configured": self.embedding_configured,
        }

    async def chat(
        self,
        messages: list[dict[str, str]],
        system_prompt: str = "",
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> str:
        if not self.is_configured:
            raise IntegrationNotConfiguredError(
                "AI provider is not configured. Set AI_PROVIDER and AI_PROVIDER_API_KEY in backend/.env."
            )

        provider = self.settings.ai_provider.lower()
        api_key = self.settings.ai_provider_api_key

        if provider in ("openai", "openrouter"):
            base_url = (
                "https://openrouter.ai/api/v1/chat/completions"
                if provider == "openrouter"
                else "https://api.openai.com/v1/chat/completions"
            )
            model = self.settings.ai_model or (
                "openai/gpt-4o-mini" if provider == "openrouter" else "gpt-4o-mini"
            )
            payload_messages = []
            if system_prompt:
                payload_messages.append({"role": "system", "content": system_prompt})
            payload_messages.extend(messages)
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(
                    base_url,
                    headers=headers,
                    json={
                        "model": model,
                        "messages": payload_messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"]["content"]

        if provider == "gemini":
            model = self.settings.ai_model or "gemini-2.5-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            contents = []
            for m in messages:
                role = "model" if m["role"] == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": m["content"]}]})
            body: dict[str, Any] = {
                "contents": contents,
                "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
            }
            if system_prompt:
                body["systemInstruction"] = {"parts": [{"text": system_prompt}]}
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(url, params={"key": api_key}, json=body)
                resp.raise_for_status()
                data = resp.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]

        if provider == "ollama":
            model = self.settings.ai_model or "llama3.2"
            payload_messages = []
            if system_prompt:
                payload_messages.append({"role": "system", "content": system_prompt})
            payload_messages.extend(messages)
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    "http://localhost:11434/api/chat",
                    json={"model": model, "messages": payload_messages, "stream": False},
                )
                resp.raise_for_status()
                return resp.json()["message"]["content"]

        raise IntegrationNotConfiguredError(f"Unsupported AI_PROVIDER: {provider}")

    async def chat_json(self, prompt: str, system_prompt: str = "") -> dict[str, Any]:
        raw = await self.chat(
            messages=[{"role": "user", "content": prompt}],
            system_prompt=(system_prompt + "\nRespond ONLY with valid JSON. No markdown fences.").strip(),
            temperature=0.2,
            max_tokens=2048,
        )
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        return json.loads(cleaned)

    async def embed(self, texts: list[str]) -> Optional[list[list[float]]]:
        """Return embeddings if configured, else None (caller falls back to transparent keyword retrieval)."""
        if not self.embedding_configured or not texts:
            return None

        provider = self.settings.embedding_provider.lower()
        api_key = self.settings.embedding_api_key

        if provider == "openai":
            model = self.settings.embedding_model or "text-embedding-3-small"
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={"model": model, "input": texts},
                )
                resp.raise_for_status()
                data = resp.json()["data"]
                return [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]

        if provider == "gemini":
            model = self.settings.embedding_model or "text-embedding-004"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"
            requests_payload = [
                {"model": f"models/{model}", "content": {"parts": [{"text": t}]}} for t in texts
            ]
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(url, params={"key": api_key}, json={"requests": requests_payload})
                resp.raise_for_status()
                return [item["values"] for item in resp.json()["embeddings"]]

        return None


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


ai_adapter = AIAdapter()
