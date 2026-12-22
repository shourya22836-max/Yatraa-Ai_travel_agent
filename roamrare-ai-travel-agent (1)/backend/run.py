"""Start the service standalone, or on a private socket for the managed preview.

Dependencies are installed during the frontend build, not on each API request.
The isolated cache also works on systems without ensurepip or python3-venv.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import os
import platform
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / "backend" / "requirements.txt"


def prepare() -> None:
    if sys.version_info < (3, 11):  # noqa: UP036 -- this launcher also runs before dependencies exist.
        raise SystemExit("RoamRare requires Python 3.11 or later.")
    pins = [
        line.split("==")
        for line in REQUIREMENTS.read_text().splitlines()
        if line and not line.startswith("#")
    ]
    try:
        if all(importlib.metadata.version(name) == version for name, version in pins):
            return
    except importlib.metadata.PackageNotFoundError:
        pass
    key = hashlib.sha256(
        REQUIREMENTS.read_bytes() + sys.version.encode() + platform.machine().encode()
    ).hexdigest()[:16]
    cache = Path(os.environ.get("ROAMRARE_PYTHON_CACHE", str(Path.home() / ".cache" / "roamrare-python")))
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = cache / key
    if not (target / ".installed").is_file():
        # Build into a temporary directory, then publish the entire environment atomically.
        with tempfile.TemporaryDirectory(prefix="install-", dir=cache) as staging:
            packages = Path(staging) / "packages"
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    "--disable-pip-version-check",
                    "--no-input",
                    "--no-compile",
                    "--target",
                    str(packages),
                    "-r",
                    str(REQUIREMENTS),
                ],
                check=True,
            )
            (packages / ".installed").write_text(key)
            try:
                packages.rename(target)
            except OSError:
                if not (target / ".installed").is_file():
                    raise
    sys.path.insert(0, str(target))


def main() -> None:
    parser = argparse.ArgumentParser(description="RoamRare FastAPI server")
    parser.add_argument("--prepare", action="store_true", help="Install the pinned Python runtime only")
    parser.add_argument("--test", action="store_true", help="Run Python unit and integration tests")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--socket", help="Managed mode: listen on this private Unix socket")
    args = parser.parse_args()
    prepare()
    if args.prepare:
        print("RoamRare FastAPI runtime is ready.", flush=True)
        return
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", override=False)
    if args.test:
        import unittest

        tests = unittest.defaultTestLoader.discover(str(ROOT / "backend" / "tests"))
        raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful() else 1)
    import uvicorn

    if args.socket:
        # The parent owns stdin. A closed pipe also cleans up the service if the
        # frontend is terminated without receiving its normal shutdown signal.
        def watch_parent() -> None:
            try:
                sys.stdin.buffer.read()
            finally:
                os.kill(os.getpid(), signal.SIGTERM)

        threading.Thread(target=watch_parent, name="frontend-lifecycle", daemon=True).start()
    uvicorn.run(
        "backend.main:app",
        host=args.host,
        port=args.port,
        uds=args.socket,
        access_log=False,
        server_header=False,
        proxy_headers=False,
        timeout_keep_alive=5,
        timeout_graceful_shutdown=7,
    )


if __name__ == "__main__":
    main()
