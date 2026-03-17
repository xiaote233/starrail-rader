from __future__ import annotations

import argparse

import uvicorn

from starrail_radar.api import app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Starrail Radar web app (FastAPI + React frontend).")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host.")
    parser.add_argument("--port", type=int, default=8000, help="Bind port.")
    args = parser.parse_args()

    uvicorn.run(app, host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
