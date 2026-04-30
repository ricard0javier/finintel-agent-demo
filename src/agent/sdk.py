"""Cursor SDK-shaped facade for Bluteksbot agents.

This mirrors the TypeScript Cursor SDK surface enough for this project to
swap from the local DeepAgent backend to @cursor/sdk later without rewriting
product code.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol
from uuid import uuid4

from src import config
from src.agent.agent_interface import extract_final_reply
from src.agent.deep_agent import build_agent


@dataclass(frozen=True)
class Event:
    type: str
    data: dict[str, Any]


@dataclass(frozen=True)
class RunResult:
    id: str
    text: str
    elapsed_ms: int


class Backend(Protocol):
    async def send(self, prompt: str) -> Run: ...


class Agent:
    def __init__(self, backend: Backend) -> None:
        self._backend = backend

    @classmethod
    async def create(
        cls,
        *,
        api_key: str | None = None,
        model: dict[str, str] | None = None,
        local: dict[str, str] | None = None,
        cloud: dict[str, Any] | None = None,
    ) -> Agent:
        local_cfg = local or {}
        use_cursor_sdk_runtime = bool(cloud) or local_cfg.get("runtime") == "cursor_sdk"
        if use_cursor_sdk_runtime:
            return cls(CursorSDKBackend(api_key=api_key, model=model, cloud=cloud))
        model_id = (model or {}).get("id") or config.WORKER_MODEL
        return cls(DeepAgentBackend(model_id=model_id, local=local_cfg))

    async def send(self, prompt: str) -> Run:
        return await self._backend.send(prompt)


class Run:
    def __init__(
        self,
        *,
        run_id: str,
        prompt: str,
        model_id: str,
        thread_id: str,
        invoke: Callable[[], str],
    ) -> None:
        self.id = run_id
        self.prompt = prompt
        self.model_id = model_id
        self.thread_id = thread_id
        self._invoke_callback = invoke
        self._started = time.perf_counter()
        self._text: str | None = None

    async def stream(self) -> AsyncIterator[Event]:
        yield Event("run.started", {"id": self.id, "model": self.model_id})
        result = await self.wait()
        yield Event("message", {"text": result.text})
        yield Event("run.completed", {"id": self.id, "elapsed_ms": result.elapsed_ms})

    async def wait(self) -> RunResult:
        if self._text is None:
            self._text = await asyncio.to_thread(self._invoke_callback)
        elapsed_ms = int((time.perf_counter() - self._started) * 1000)
        return RunResult(id=self.id, text=self._text, elapsed_ms=elapsed_ms)


class DeepAgentBackend:
    def __init__(self, *, model_id: str, local: dict[str, str]) -> None:
        self.model_id = model_id
        self.local = local

    async def send(self, prompt: str) -> Run:
        run_id = f"run_{uuid4().hex}"
        thread_id = f"cursor-sdk-local-{uuid4().hex}"

        def invoke() -> str:
            agent = build_agent(
                model_name=self.model_id,
                include_telegram_tools=False,
                include_schedule_tools=False,
            )
            agent.invoke(
                {"messages": [{"role": "user", "content": prompt}]},
                config={"configurable": {"thread_id": thread_id}},
            )
            return extract_final_reply(agent, thread_id)

        return Run(
            run_id=run_id,
            prompt=prompt,
            model_id=self.model_id,
            thread_id=thread_id,
            invoke=invoke,
        )


class CursorSDKBackend:
    def __init__(
        self,
        *,
        api_key: str | None,
        model: dict[str, str] | None,
        cloud: dict[str, Any],
    ) -> None:
        self.api_key = api_key or config.CURSOR_API_KEY
        self.model = model or {}
        self.cloud = cloud

    async def send(self, prompt: str) -> Run:
        run_id = f"run_{uuid4().hex}"
        thread_id = f"cursor-sdk-cloud-{uuid4().hex}"
        model_id = self.model.get("id") or config.WORKER_MODEL

        if not self.api_key:
            raise RuntimeError(
                "Cursor SDK requires CURSOR_API_KEY (or api_key in Agent.create)."
            )

        runner_path = Path(config.CURSOR_SDK_RUNNER_PATH)
        if not runner_path.is_absolute():
            runner_path = Path.cwd() / runner_path
        if not runner_path.exists():
            raise RuntimeError(
                f"Cursor SDK runner not found at '{runner_path}'. "
                "Create cursor_sdk/runner.mjs and install cursor_sdk dependencies."
            )

        payload = {
            "apiKey": self.api_key,
            "prompt": prompt,
            "model": self.model,
            "cloud": self.cloud,
            "runId": run_id,
            "threadId": thread_id,
            "localCwd": str(Path(config.CURSOR_SDK_LOCAL_CWD).resolve()),
        }

        def invoke() -> str:
            return _invoke_cursor_sdk_runner(runner_path=runner_path, payload=payload)

        return Run(
            run_id=run_id,
            prompt=prompt,
            model_id=model_id,
            thread_id=thread_id,
            invoke=invoke,
        )


def _invoke_cursor_sdk_runner(*, runner_path: Path, payload: dict[str, Any]) -> str:
    env = os.environ.copy()
    proc = subprocess.run(
        [
            config.CURSOR_SDK_NODE_CMD,
            str(runner_path),
            json.dumps(payload, separators=(",", ":")),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        stderr = (proc.stderr or "").strip()
        stdout = (proc.stdout or "").strip()
        detail = stderr or stdout or "Unknown Cursor SDK error."
        raise RuntimeError(f"Cursor SDK runner failed: {detail}")

    raw = (proc.stdout or "").strip()
    if not raw:
        return ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cursor SDK runner returned invalid JSON: {raw}") from exc

    text = str(parsed.get("text") or "").strip()
    if text:
        return text
    return str(parsed.get("result") or "")
