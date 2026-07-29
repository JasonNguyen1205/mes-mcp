from __future__ import annotations

from .app import create_server
from .config import load_settings


def main() -> None:
    settings = load_settings()
    server = create_server(settings)

    run_kwargs: dict[str, object] = {}
    if settings.transport != "stdio":
        run_kwargs["host"] = settings.host
        run_kwargs["port"] = settings.port

    server.run(transport=settings.transport, **run_kwargs)


if __name__ == "__main__":
    main()

