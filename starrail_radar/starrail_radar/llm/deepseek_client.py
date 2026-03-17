from __future__ import annotations

from dataclasses import dataclass

from starrail_radar.config import AppConfig


@dataclass(frozen=True)
class DeepSeekSettings:
    api_key: str
    base_url: str
    model: str


def get_deepseek_settings(config: AppConfig) -> DeepSeekSettings:
    return DeepSeekSettings(
        api_key=config.deepseek_api_key,
        base_url=config.deepseek_base_url,
        model=config.deepseek_model,
    )


def require_deepseek_client(config: AppConfig):
    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - depends on local environment
        raise RuntimeError(
            "Missing `openai` package. Run `pip install -r requirements.txt` first."
        ) from exc

    settings = get_deepseek_settings(config)
    if not settings.api_key:
        raise RuntimeError(
            "Missing DEEPSEEK_API_KEY. Create a new key, put it in .env, then rerun this command."
        )
    client = OpenAI(api_key=settings.api_key, base_url=settings.base_url)
    return client, settings


def ping_deepseek(config: AppConfig) -> str:
    client, settings = require_deepseek_client(config)
    response = client.chat.completions.create(
        model=settings.model,
        messages=[
            {"role": "system", "content": "You are a concise assistant."},
            {"role": "user", "content": "Reply with exactly: deepseek_ok"},
        ],
        temperature=0,
        max_tokens=10,
    )
    return (response.choices[0].message.content or "").strip()
