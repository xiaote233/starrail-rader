from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional at bootstrap time
    load_dotenv = None


@dataclass(frozen=True)
class AppConfig:
    project_root: Path
    data_dir: Path
    raw_data_dir: Path
    config_dir: Path
    knowledge_dir: Path
    output_dir: Path
    report_dir: Path
    db_path: Path
    deepseek_api_key: str
    deepseek_base_url: str
    deepseek_model: str


def get_config() -> AppConfig:
    project_root = Path(__file__).resolve().parent.parent
    if load_dotenv is not None:
        load_dotenv(project_root / ".env")
    data_dir = project_root / "data"
    raw_data_dir = data_dir / "raw"
    config_dir = project_root / "configs"
    knowledge_dir = config_dir / "knowledge"
    output_dir = project_root / "outputs"
    report_dir = output_dir / "reports"
    db_path = data_dir / "starrail_radar.db"
    return AppConfig(
        project_root=project_root,
        data_dir=data_dir,
        raw_data_dir=raw_data_dir,
        config_dir=config_dir,
        knowledge_dir=knowledge_dir,
        output_dir=output_dir,
        report_dir=report_dir,
        db_path=db_path,
        deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", "").strip(),
        deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip(),
        deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip(),
    )


def ensure_directories(config: AppConfig | None = None) -> AppConfig:
    config = config or get_config()
    for path in (
        config.data_dir,
        config.raw_data_dir,
        config.config_dir,
        config.knowledge_dir,
        config.output_dir,
        config.report_dir,
    ):
        path.mkdir(parents=True, exist_ok=True)
    return config
