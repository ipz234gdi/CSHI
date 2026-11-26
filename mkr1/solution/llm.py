"""Клієнт до OpenAI-сумісного сервера: локальний llama-server з Gemma або будь-який API.

Налаштування через змінні середовища:
  LLM_BASE_URL  (за замовчуванням http://127.0.0.1:8081/v1, тобто локальний llama-server)
  LLM_MODEL     (gemma-4-e4b)
  LLM_API_KEY   (для локального сервера не потрібен)
"""

import json
import os
import re
import time

from openai import OpenAI

BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8081/v1")
MODEL = os.getenv("LLM_MODEL", "gemma-4-e4b")
API_KEY = os.getenv("LLM_API_KEY", "local")

_client = OpenAI(base_url=BASE_URL, api_key=API_KEY, timeout=600, max_retries=0)

# лічильники для логу: скільки викликів, токенів і секунд пішло на модель
stats = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "seconds": 0.0}


class LLMError(RuntimeError):
    pass


def is_local():
    return "127.0.0.1" in BASE_URL or "localhost" in BASE_URL


def check_server():
    """Повертає None, якщо сервер відповідає, інакше текст помилки."""
    try:
        _client.models.list()
        return None
    except Exception as e:  # noqa: BLE001 — для користувача важливий лише текст
        return f"{type(e).__name__}: {e}"


def _parse(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("немає JSON")
    return json.loads(text[start:end + 1])


def ask_json(system, user, schema, max_tokens=2048, temperature=0.1):
    """Запит до моделі з відповіддю строго за JSON-схемою. Одна повторна спроба, якщо JSON зламаний."""
    last_error = None
    for attempt in range(2):
        started = time.time()
        try:
            resp = _client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                max_tokens=max_tokens,
                temperature=temperature if attempt == 0 else 0.4,
                response_format={"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}},
                extra_body={"chat_template_kwargs": {"enable_thinking": False}} if is_local() else None,
            )
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"модель недоступна ({BASE_URL}): {e}") from e
        stats["calls"] += 1
        stats["seconds"] += time.time() - started
        if resp.usage:
            stats["prompt_tokens"] += resp.usage.prompt_tokens
            stats["completion_tokens"] += resp.usage.completion_tokens
        try:
            return _parse(resp.choices[0].message.content or "")
        except (ValueError, json.JSONDecodeError) as e:
            last_error = e
    raise LLMError(f"модель двічі повернула зламаний JSON: {last_error}")
