from __future__ import annotations

import sys

from starrail_radar.assistant.workflow import run_analysis_assistant
from starrail_radar.config import get_config


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    user_request = " ".join(sys.argv[1:]).strip()
    if not user_request:
        user_request = input("请输入你的舆情分析需求: ").strip()
    if not user_request:
        raise RuntimeError("未提供分析需求。")

    result = run_analysis_assistant(user_request, get_config())
    print(result.markdown_report)


if __name__ == "__main__":
    main()
