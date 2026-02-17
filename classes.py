from __future__ import annotations

import asyncio
import time
import shutil
from typing import TYPE_CHECKING
from uuid import uuid4
from pathlib import Path
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

import config
import log
from enums import OrderStatus, SubTaskStatus
from scrapingUtility import SubTaskType, ScrapeConfig, VALID_TASK_NAMES

if TYPE_CHECKING:
    pass


# ── request models ──────────────────────────────────────────────


class SubmitOrderRequest(BaseModel):
    u: str = Field(description="username")
    p: str = Field(description="password")
    t: list[str] = Field(description="tasks to run")

    @field_validator("t")
    @classmethod
    def validate_tasks(cls, v: list[str]) -> list[str]:
        for name in v:
            if name not in VALID_TASK_NAMES:
                raise ValueError(
                    f"unknown task '{name}' — valid: {sorted(VALID_TASK_NAMES)}"
                )
        return v


# ── response models (for /docs auto-generation) ────────────────


class SubTaskStatusResponse(BaseModel):
    type: str
    status: str
    progress: float
    error: str | None


class OrderStatusResponse(BaseModel):
    uid: str
    status: str
    progress: float
    error: str | None
    subtasks: dict[str, SubTaskStatusResponse]
    timestamps: dict[str, str]


class SubmitOrderResponse(BaseModel):
    uid: str


class HealthResponse(BaseModel):
    status: str


class AllStatusResponse(BaseModel):
    server: str
    total_orders: int
    orders: list[OrderStatusResponse]


# ── timestamp tracker ───────────────────────────────────────────


class TimestampTracker:
    """records wall-clock times for named stages"""

    def __init__(self) -> None:
        self._stamps: dict[str, float] = {}

    def mark(self, stage: str) -> None:
        self._stamps[stage] = time.time()

    def get(self, stage: str) -> float | None:
        return self._stamps.get(stage)

    def formatted(self, stage: str) -> str | None:
        ts = self.get(stage)
        return datetime.fromtimestamp(ts).isoformat() if ts else None

    def all_formatted(self) -> dict[str, str]:
        return {
            s: datetime.fromtimestamp(t).isoformat() for s, t in self._stamps.items()
        }

    def duration(self, start: str, end: str) -> float | None:
        s, e = self.get(start), self.get(end)
        return (e - s) if s is not None and e is not None else None


# ── subtask tracking ────────────────────────────────────────────


class SubTaskInfo:
    """lightweight per-subtask status tracker (lives inside OrderTask)"""

    def __init__(self, task_type: SubTaskType) -> None:
        self.type = task_type
        self.status = SubTaskStatus.CREATED
        self.error: str | None = None
        self.timestamps = TimestampTracker()
        self.timestamps.mark("created")

    def set_status(self, status: SubTaskStatus) -> None:
        self.status = status
        self.timestamps.mark(status.value)

    def set_error(self, msg: str, status: SubTaskStatus = SubTaskStatus.FAILED) -> None:
        self.error = msg
        self.set_status(status)

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "status": self.status.value,
            "progress": SubTaskStatus.progress(self.status),
            "error": self.error,
        }


# ── order task ──────────────────────────────────────────────────


class OrderTask:
    """
    represents a single scraping order.
    owns its lifecycle: create -> start -> (scraping updates it) -> done.
    """

    def __init__(self, username: str, password: str, task_names: list[str]) -> None:
        self.uid = str(uuid4())
        self.username = username
        self.password = password

        # build subtask list from validated names
        self.subtasks: dict[str, SubTaskInfo] = {
            name: SubTaskInfo(SubTaskType(name)) for name in task_names
        }

        self.status = OrderStatus.CREATED
        self.error: str | None = None
        self.timestamps = TimestampTracker()
        self.timestamps.mark("created")

        self.temp_dir = Path(config.TEMP_DIR) / self.uid
        self.temp_dir.mkdir(parents=True, exist_ok=True)

        self._task: asyncio.Task | None = None

    # ── status helpers ──────────────────────────────────────

    def set_status(self, status: OrderStatus) -> None:
        self.status = status
        self.timestamps.mark(status.value)

    def set_error(self, msg: str, status: OrderStatus = OrderStatus.FAILED) -> None:
        self.error = msg
        self.set_status(status)

    def is_terminal(self) -> bool:
        return OrderStatus.is_terminal(self.status)

    # ── lifecycle ───────────────────────────────────────────

    def start(self) -> None:
        """kick off scraping as a background asyncio task"""
        from scrapingManager import run_scraping
        from crypto import derive_key

        # derive encryption key from password (one-time ~300ms cost)
        derived_key, salt = derive_key(self.password)

        scrape_config = ScrapeConfig(
            username=self.username,
            password=self.password,
            tasks=[SubTaskType(name) for name in self.subtasks],
            base_url=config.HAC_BASE_URL,
            temp_dir=str(self.temp_dir),
            derived_key=derived_key,
            key_salt=salt,
        )

        async def _run_with_timeout() -> None:
            try:
                await asyncio.wait_for(
                    run_scraping(self, scrape_config),
                    timeout=config.MAX_SCRAPE_SECONDS,
                )
            except asyncio.TimeoutError:
                log.error(
                    "order",
                    f"[{self.uid[:8]}] timed out after {config.MAX_SCRAPE_SECONDS}s",
                )
                self.set_error(
                    f"scraping timed out after {config.MAX_SCRAPE_SECONDS}s",
                    OrderStatus.TIMED_OUT,
                )

        self._task = asyncio.create_task(_run_with_timeout())
        self._task.add_done_callback(self._on_done)

    def cancel(self) -> None:
        """cancel the scraping task if still running"""
        if self._task and not self._task.done():
            self._task.cancel()

    def _on_done(self, task: asyncio.Task) -> None:
        """callback when the scraping coroutine finishes (success or crash)"""
        exc = task.exception() if not task.cancelled() else None
        if exc:
            log.error("order", f"[{self.uid[:8]}] scraping crashed: {exc}")
            self.set_error(str(exc))

        # derive final status from subtask results if we haven't already set a terminal status
        if not self.is_terminal():
            self._derive_status()

        self.timestamps.mark("done")

        # copy encrypted output to the out dir + clean up temp
        output_file = self.temp_dir / "output.enc"
        if output_file.exists():
            out_path = Path(config.OUT_DIR) / f"data_{self.username}_{self.uid}.enc"
            shutil.copy(output_file, out_path)

        if self.temp_dir.exists():
            try:
                shutil.rmtree(self.temp_dir)
            except OSError as e:
                log.warn("order", f"[{self.uid[:8]}] temp cleanup failed: {e}")

        log.info("order", f"[{self.uid[:8]}] final status: {self.status.value}")

    def _derive_status(self) -> None:
        """figure out order status from subtask results"""
        subs = list(self.subtasks.values())
        all_done = all(SubTaskStatus.is_terminal(s.status) for s in subs)
        if not all_done:
            return

        successes = sum(SubTaskStatus.is_success(s.status) for s in subs)
        if successes == len(subs):
            self.set_status(OrderStatus.COMPLETE)
        elif successes > 0:
            self.set_status(OrderStatus.PARTIAL)
        else:
            self.set_status(OrderStatus.FAILED)

    # ── serialization ───────────────────────────────────────

    def to_status_dict(self) -> dict:
        """rich status payload for the client"""
        subs = list(self.subtasks.values())
        total_progress = (
            sum(SubTaskStatus.progress(s.status) for s in subs) / len(subs)
            if subs
            else 0.0
        )

        return {
            "uid": self.uid,
            "status": self.status.value,
            "progress": round(total_progress, 3),
            "error": self.error,
            "subtasks": {name: info.to_dict() for name, info in self.subtasks.items()},
            "timestamps": self.timestamps.all_formatted(),
        }
