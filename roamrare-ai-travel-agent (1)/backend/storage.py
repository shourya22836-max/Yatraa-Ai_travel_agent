"""A narrow async repository for the existing Drizzle/PostgreSQL schema.

Only predefined operations travel over private process pipes. The worker is not a
second HTTP API. Session scoping is enforced again at the database boundary.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any
from uuid import uuid4

from .planning import ROOT


class StorageUnavailable(Exception):
    pass


class Repository:
    def __init__(self) -> None:
        self._process: asyncio.subprocess.Process | None = None
        self._lock = asyncio.Lock()

    async def _start(self) -> None:
        self._process = await asyncio.create_subprocess_exec(
            os.environ.get("ROAMRARE_NODE", "node"),
            "--import",
            "tsx",
            "backend/storage-worker.ts",
            cwd=str(ROOT),
            env=os.environ.copy(),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            limit=16 * 1024 * 1024,
        )

    async def _stop(self) -> None:
        process, self._process = self._process, None
        if not process:
            return
        if process.stdin:
            process.stdin.close()
        if process.returncode is None:
            try:
                await asyncio.wait_for(process.wait(), 2)
            except TimeoutError:
                process.kill()
                await process.wait()

    async def close(self) -> None:
        async with self._lock:
            await self._stop()

    async def call(self, op: str, session: str | None = None, **payload: Any) -> Any:
        # Never replay a write on a connection failure: its commit status may be unknown.
        async with self._lock:
            try:
                async with asyncio.timeout(12):
                    if not self._process or self._process.returncode is not None:
                        await self._start()
                    process = self._process
                    assert process and process.stdin and process.stdout
                    request_id = str(uuid4())
                    command = {"requestId": request_id, "op": op, "sessionId": session, **payload}
                    process.stdin.write(json.dumps(command, ensure_ascii=False).encode() + b"\n")
                    await process.stdin.drain()
                    packet = await process.stdout.readline()
                    if not packet:
                        raise ConnectionError("Adapter stopped")
                    reply = json.loads(packet)
                    if reply.get("id") != request_id:
                        raise ConnectionError("Mismatched adapter reply")
                    if reply.get("error"):
                        raise StorageUnavailable("The travel collection is temporarily unavailable.")
                    return reply["result"]
            except StorageUnavailable:
                raise
            except asyncio.CancelledError:
                await self._stop()
                raise
            except (OSError, TimeoutError, ValueError, KeyError) as exc:
                await self._stop()
                raise StorageUnavailable("The travel collection is temporarily unavailable.") from exc
