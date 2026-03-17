from __future__ import annotations

from starrail_radar.config import ensure_directories, get_config
from starrail_radar.db import init_db


def main() -> None:
    config = ensure_directories(get_config())
    init_db(config.db_path)
    print(f"Initialized database at {config.db_path}")


if __name__ == "__main__":
    main()
