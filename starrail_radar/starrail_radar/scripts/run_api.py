from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Starrail Radar FastAPI server.")
    parser.add_argument("--host", default="127.0.0.1", help="API bind host.")
    parser.add_argument("--port", type=int, default=8000, help="API bind port.")
    args = parser.parse_args()

    uvicorn.run("starrail_radar.api:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
