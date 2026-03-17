from __future__ import annotations

from starrail_radar.config import get_config
from starrail_radar.db import clear_all_data, init_db


def main() -> None:
    config = get_config()
    init_db(config.db_path)
    clear_all_data(config.db_path)
    print(f"Database cleared: {config.db_path}")


if __name__ == "__main__":
    main()
