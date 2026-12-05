from typing import Any, Protocol

import httpx
import ollama
from pydantic import ValidationError

from prism.summary.models import LectureSummary

SYSTEM_PROMPT = """You help students who are deaf, hard of hearing, dyslexic or still learning \
English follow a live lecture. You receive the summary so far and the newest part of the \
lecture transcript. Return an updated summary as JSON.

Rules:
- Use only what the lecturer said. Never add facts, examples or opinions of your own.
- The transcript comes from speech recognition and may contain mistakes. Do not repeat \
obvious recognition errors.
- key_points: at most 8 short points covering the whole lecture so far. Keep earlier points \
unless the new text replaces them.
- simple: explain the lecture so far for a 12-year-old. Short sentences, everyday words.
- standard: explain the lecture so far for a 16-year-old in clear, complete sentences.
- terms: subject words the lecturer actually used that a student may not know, each with a \
meaning of at most 20 words. Keep earlier terms."""


class SummaryError(Exception):
    pass


class ChatClient(Protocol):
    def chat(self, **kwargs: Any) -> Any: ...

    def list(self) -> Any: ...


class OllamaSummarizer:
    def __init__(
        self,
        model: str,
        host: str = "http://127.0.0.1:11434",
        timeout_s: float = 120.0,
        client: ChatClient | None = None,
    ) -> None:
        self.model = model
        self._client: ChatClient = client or ollama.Client(host=host, timeout=timeout_s)

    def available(self) -> bool:
        try:
            models = self._client.list().models
        except (httpx.HTTPError, ollama.ResponseError, ConnectionError):
            return False
        names = {m.model for m in models}
        return self.model in names or f"{self.model}:latest" in names

    def update(self, previous: LectureSummary | None, new_text: str) -> LectureSummary:
        so_far = previous.model_dump_json(indent=2) if previous else "(nothing yet)"
        user = f"Summary so far:\n{so_far}\n\nNewest part of the transcript:\n{new_text}"
        try:
            response = self._client.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user},
                ],
                format=LectureSummary.model_json_schema(),
                options={"temperature": 0.2},
            )
            return LectureSummary.model_validate_json(response.message.content)
        except (httpx.HTTPError, ollama.ResponseError, ConnectionError) as exc:
            raise SummaryError(f"Ollama request failed: {exc}") from exc
        except ValidationError as exc:
            raise SummaryError(f"Ollama returned an invalid summary: {exc}") from exc
