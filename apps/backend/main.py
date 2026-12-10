import argparse
from collections.abc import Sequence

import uvicorn

from src.app import app
from src.core.setting import get_settings

__all__ = ["app"]


def should_reload(argv: Sequence[str] | None = None, app_env: str | None = None) -> bool:
    """Enable uvicorn auto-reload only for local development unless overridden by CLI flags.

    In-memory runs (planning, narration, companion) are process-local, so production
    deployments must run a single worker without auto-reload.
    """
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--reload", action=argparse.BooleanOptionalAction, default=None)
    args, _ = parser.parse_known_args(argv)
    if args.reload is not None:
        return bool(args.reload)
    env = (app_env if app_env is not None else get_settings().app_env).strip().lower()
    return env in {"development", "local"}


if __name__ == "__main__":
    uvicorn.run("src.app:app", host="0.0.0.0", port=4000, reload=should_reload())
