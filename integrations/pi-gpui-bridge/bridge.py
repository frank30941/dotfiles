# Copyright (c) 2026 frank30941
"""Local Pi GPUI protocol adapter. Runtime policy belongs to the installed plugin."""

import asyncio
import contextlib
import itertools
import json
import os
import runpy
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOCKET = ROOT / "pi.sock"
PENDING: dict[str, asyncio.Future] = {}
IDS = itertools.count(1)
STATUS_FIELDS = ("id", "status", "running", "active", "model")
RESULT_FIELDS = ("exitCode", "output", "cancelled", "truncated")


async def rpc(method: str, session: str, **params: object) -> dict:
    """Match a single response without exposing the session transcript."""
    key = str(next(IDS))
    future = asyncio.get_running_loop().create_future()
    PENDING[key] = future
    try:
        request = {
            "id": key,
            "method": method,
            "params": {"session": session, **params},
        }
        sys.stdout.write(json.dumps(request) + "\n")
        sys.stdout.flush()
        reply = await asyncio.wait_for(future, 45)
        if "error" in reply:
            raise ValueError(reply["error"]["message"])
        return reply["result"]
    finally:
        PENDING.pop(key, None)


async def status(work: str) -> dict:
    """Inspect bounded open handles without requesting session history."""
    matches = []
    for handle in range(1, 33):
        try:
            info = await rpc("sessions.get", str(handle))
        except ValueError as exc:
            if "no open session" in str(exc):
                continue
            raise
        if info.get("workspace") == work:
            matches.append({key: info.get(key) for key in STATUS_FIELDS})
    return {"workspace": work, "sessions": matches}


async def dispatch(request: dict, config: dict, tasks: dict) -> dict:
    """Validate scope before handing a request to the private policy."""
    work = config["workspace"]
    if request == {"action": "status"}:
        return await status(work)
    if request == {"action": "new"}:
        session = await rpc("sessions.open", "", workspace=work, focus=True)
        return {"session": session["id"], "status": session["status"]}
    sid = request.get("session")
    action = request.get("action")
    if not isinstance(sid, str) or not sid.isdecimal():
        msg = "Missing numeric session ID"
        raise ValueError(msg)
    if action in ("test", "model"):
        valid = set(request) == {"session", "action"}
    else:
        valid = (
            action in config["prompts"]
            and isinstance(request.get("message"), str)
            and set(request) == {"session", "action", "message"}
        )
    if not valid:
        msg = "Unsupported request"
        raise ValueError(msg)
    info = await rpc("sessions.get", sid)
    if info.get("workspace") != work or info.get("id") != sid:
        msg = "Wrong workspace or session"
        raise ValueError(msg)
    if info.get("status") != "ready" or any(
        info.get(k) for k in ("running", "compacting", "question")
    ):
        msg = "Session not idle"
        raise ValueError(msg)
    if action == "model":
        command = {
            "type": "set_model",
            "provider": config["provider"],
            "modelId": config["model"],
        }
        await rpc("sessions.rpc", sid, command=command)
        return {"session": sid, "model": config["provider"] + "/" + config["model"]}
    if action == "test":
        command = {
            "type": "bash",
            "command": config["command"],
            "excludeFromContext": True,
        }
        result = await rpc("sessions.rpc", sid, command=command)
        return {"session": sid, **{key: result.get(key) for key in RESULT_FIELDS}}
    return await tasks["run"](rpc, sid, request, Path(work))


def release_stale_socket(path: Path) -> None:
    """Only replace a socket when its listener has gone away."""
    if path.is_socket() and not path.is_symlink():
        with socket.socket(socket.AF_UNIX) as existing:
            try:
                existing.connect(str(path))
            except ConnectionRefusedError:
                path.unlink()
                return
    if path.exists() or path.is_symlink():
        msg = "Socket path already in use"
        raise FileExistsError(msg)


async def serve(config: dict) -> None:
    """Serve one local request at a time until GPUI closes stdin."""
    stream = asyncio.StreamReader(limit=2**20)
    loop = asyncio.get_running_loop()
    await loop.connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(stream),
        sys.stdin.buffer,
    )
    init = json.loads(await stream.readline())
    if init.get("method") != "initialize" or init["params"]["protocol"] != 1:
        msg = "Requires Pi GPUI protocol 1"
        raise RuntimeError(msg)
    tasks = runpy.run_path(str(ROOT / "tasks.py"))
    lock = asyncio.Lock()

    async def handle(raw: bytes) -> dict:
        request = json.loads(raw)
        if lock.locked() or not isinstance(request, dict):
            msg = "Busy or invalid request"
            raise ValueError(msg)
        async with lock:
            return await dispatch(request, config, tasks)

    async def client(
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        try:
            result = await handle(await asyncio.wait_for(reader.readline(), 3))
        except Exception as exc:  # noqa: BLE001 -- isolate failures from local task handlers.
            result = {"error": str(exc) or type(exc).__name__}
        try:
            writer.write(json.dumps(result).encode() + b"\n")
            await writer.drain()
        finally:
            writer.close()

    os.umask(0o077)
    release_stale_socket(SOCKET)
    server = await asyncio.start_unix_server(client, SOCKET, limit=16384)
    SOCKET.chmod(0o600)
    try:
        async with server:
            while line := await stream.readline():
                record = json.loads(line)
                tasks["receive"](record)
                future = PENDING.get(str(record.get("id")))
                if future and not future.done():
                    future.set_result(record)
    finally:
        with contextlib.suppress(FileNotFoundError):
            if SOCKET.is_socket():
                SOCKET.unlink()


def call(args: list[str], config: dict) -> int:
    """Forward a local CLI request and preserve test failure exit status."""
    match args:
        case ["status" | "new" as action]:
            request = {"action": action}
        case ["test" | "model" as action, sid] if sid.isdecimal():
            request = {"action": action, "session": sid}
        case [action, sid, message] if sid.isdecimal() and action in config["prompts"]:
            request = {"action": action, "session": sid, "message": message}
        case _:
            sys.exit("Expected status | new | test ID | model ID | ACTION ID MESSAGE")
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(340)
        conn.connect(str(SOCKET))
        conn.sendall(json.dumps(request).encode() + b"\n")
        with conn.makefile("rb") as stream:
            result = json.loads(stream.readline())
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if "error" in result or result.get("cancelled") or result.get("truncated"):
        return 1
    return int(action == "test" and result.get("exitCode") != 0)


if __name__ == "__main__":
    settings = json.loads((ROOT / "settings.json").read_text())
    if len(sys.argv) > 1:
        sys.exit(call(sys.argv[1:], settings))
    asyncio.run(serve(settings))
