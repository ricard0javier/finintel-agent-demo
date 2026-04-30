"""Cursor SDK-shaped facade for Bluteksbot agents.

This mirrors the TypeScript Cursor SDK surface enough for this project to
swap from the local DeepAgent backend to @cursor/sdk later without rewriting
product code.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol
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
        if cloud:
            return cls(CursorSDKBackend(api_key=api_key, model=model, cloud=cloud))
        model_id = (model or {}).get("id") or config.WORKER_MODEL
        return cls(DeepAgentBackend(model_id=model_id, local=local or {}))

    async def send(self, prompt: str) -> Run:
        return await self._backend.send(prompt)


class Run:
    def __init__(self, *, run_id: str, prompt: str, model_id: str, thread_id: str) -> None:
        self.id = run_id
        self.prompt = prompt
        self.model_id = model_id
        self.thread_id = thread_id
        self._started = time.perf_counter()
        self._text: str | None = None

    async def stream(self) -> AsyncIterator[Event]:
        yield Event("run.started", {"id": self.id, "model": self.model_id})
        result = await self.wait()
        yield Event("message", {"text": result.text})
        yield Event("run.completed", {"id": self.id, "elapsed_ms": result.elapsed_ms})

    async def wait(self) -> RunResult:
        if self._text is None:
            self._text = await asyncio.to_thread(self._invoke)
        elapsed_ms = int((time.perf_counter() - self._started) * 1000)
        return RunResult(id=self.id, text=self._text, elapsed_ms=elapsed_ms)

    def _invoke(self) -> str:
        agent = build_agent(
            model_name=self.model_id,
            include_telegram_tools=False,
            include_schedule_tools=False,
        )
        agent.invoke(
            {"messages": [{"role": "user", "content": self.prompt}]},
            config={"configurable": {"thread_id": self.thread_id}},
        )
        return extract_final_reply(agent, self.thread_id)


class DeepAgentBackend:
    def __init__(self, *, model_id: str, local: dict[str, str]) -> None:
        self.model_id = model_id
        self.local = local

    async def send(self, prompt: str) -> Run:
        return Run(
            run_id=f"run_{uuid4().hex}",
            prompt=prompt,
            model_id=self.model_id,
            thread_id=f"cursor-sdk-local-{uuid4().hex}",
        )


class CursorSDKBackend:
    def __init__(
        self,
        *,
        api_key: str | None,
        model: dict[str, str] | None,
        cloud: dict[str, Any],
    ) -> None:
        self.api_key = api_key
        self.model = model or {}
        self.cloud = cloud

    async def send(self, prompt: str) -> Run:
        raise NotImplementedError(
            "Install @cursor/sdk and replace this backend with the TypeScript Cursor SDK client."
        )
