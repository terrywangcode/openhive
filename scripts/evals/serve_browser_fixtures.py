#!/usr/bin/env python3
"""Serve deterministic browser fixtures over local HTTP for browser-tool proof runs."""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from materialize_browser_fixtures import materialize_browser_fixtures

_DEFAULT_PORT = 8765
_DEFAULT_OUTPUT_ROOT = Path(__file__).resolve().parents[2] / ".artifacts" / "evals" / "browser-fixtures"


def start_browser_fixture_server(*, root: Path, port: int = _DEFAULT_PORT) -> tuple[ThreadingHTTPServer, Thread]:
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


@contextmanager
def browser_fixture_server(*, output_root: Path = _DEFAULT_OUTPUT_ROOT, port: int = _DEFAULT_PORT) -> Iterator[Path]:
    materialized = materialize_browser_fixtures(output_root=output_root)
    app_root = materialized["app_root"]
    server, thread = start_browser_fixture_server(root=app_root, port=port)
    try:
        yield app_root
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", default=str(_DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--port", type=int, default=_DEFAULT_PORT)
    args = parser.parse_args(argv)

    materialized = materialize_browser_fixtures(output_root=Path(args.output_root).resolve())
    app_root = materialized["app_root"]
    server, thread = start_browser_fixture_server(root=app_root, port=args.port)
    print(f"Serving browser fixtures from {app_root} on http://127.0.0.1:{args.port}")
    try:
        thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
