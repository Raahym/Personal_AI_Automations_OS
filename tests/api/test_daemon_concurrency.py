"""The daemon runs independent tasks concurrently, shared trees serially (#406)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from paa import daemon as daemon_module
from paa.daemon import Daemon


class _Queue:
    def __init__(self, ids: list[str]) -> None:
        self.messages = [
            SimpleNamespace(id=i, payload={"correlation_id": i}, attempts=0, stream="s")
            for i in ids
        ]
        self.acked: list[str] = []
        self.nacked: list[str] = []

    async def reclaim_expired(self) -> None:
        return None

    async def claim(self, *_: Any, **__: Any) -> list[Any]:
        return self.messages

    async def ack(self, message_id: str) -> None:
        self.acked.append(message_id)

    async def nack(self, message_id: str, *_: Any, **__: Any) -> None:
        self.nacked.append(message_id)


async def _drive(
    monkeypatch: pytest.MonkeyPatch, trees: dict[str, str | None], failing: str = ""
) -> tuple[_Queue, dict[str, set[str]]]:
    """Run one batch; report which tasks each task overlapped with."""
    running: set[str] = set()
    overlaps: dict[str, set[str]] = {cid: set() for cid in trees}

    async def run(cid: str) -> None:
        for other in running:
            overlaps[cid].add(other)
            overlaps[other].add(cid)
        running.add(cid)
        await asyncio.sleep(0.02)
        running.discard(cid)
        if cid == failing:
            raise RuntimeError("boom")

    async def fake_project(_: Any, cid: str) -> Any:
        return SimpleNamespace(workspace_path=trees[cid])

    monkeypatch.setattr(daemon_module, "project", fake_project)
    queue = _Queue(list(trees))
    runtime: Any = SimpleNamespace(
        queue=queue,
        run=run,
        ledger=None,
        settings=SimpleNamespace(storage=SimpleNamespace(workspace_root=None)),
    )
    assert await Daemon(runtime)._claim_and_run() == len(trees)
    return queue, overlaps


async def test_separate_and_scratch_workspaces_run_together(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queue, overlaps = await _drive(monkeypatch, {"a": "/w/a", "b": "/w/b", "c": None})
    assert overlaps["a"] == {"b", "c"}
    assert sorted(queue.acked) == ["a", "b", "c"]


async def test_shared_and_nested_workspaces_never_overlap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, overlaps = await _drive(monkeypatch, {"a": "/w/r", "b": "/w/r/sub", "c": "/w/r"})
    assert all(not seen for seen in overlaps.values())


async def test_one_failure_does_not_stop_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    queue, _ = await _drive(monkeypatch, {"a": None, "b": None}, failing="a")
    assert queue.nacked == ["a"]
    assert queue.acked == ["b"]
