from __future__ import annotations

from starrail_radar.config import get_config
from starrail_radar.llm.deepseek_client import ping_deepseek


def main() -> None:
    config = get_config()
    result = ping_deepseek(config)
    print(f"DeepSeek connectivity check: {result}")


if __name__ == "__main__":
    main()
