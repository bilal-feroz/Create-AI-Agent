"""Durable worker: lease a due task, do it, and mark it done in the same transaction."""

import logging
import os
import signal
import socket
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, case, func, or_, select, true
from sqlalchemy.dialects.postgresql import insert

from app.agent import planning
from app.agent.orchestrator import HANDLERS
from app.config import get_settings
from app.domain import cases
from app.domain.context import lock_operation
from app.domain.enums import ActorKind, CaseType, TaskState, TaskType
from app.domain.errors import NotFound
from app.observability import configure_logging, correlation_id
from app.persistence.db import unit_of_work
from app.persistence.models import Operation, OutboxTask, WorkerHeartbeat

log = logging.getLogger("aftershow.worker")
PLAN_ATTEMPTS = 5


@dataclass(frozen=True)
class Claim:
    task_id: uuid.UUID
    operation_id: uuid.UUID
    type: TaskType
    trigger: str


class Worker:
    def __init__(self, name: str | None = None, only: uuid.UUID | None = None):
        self.name = name or f"{socket.gethostname()}:{os.getpid()}"
        self.only = only  # One operation instead of all of them.
        self.done = self.failed = 0
        self._beat_at = 0.0
        self._tidy_at = -600.0
        self._stop = threading.Event()

    def claim(self) -> Claim | None:
        """Take the most urgent due task. Tasks whose worker died come back after their lease ends."""
        operation_time = case((Operation.clock_mode == "simulated", Operation.simulated_now), else_=func.now())
        with unit_of_work() as s:
            task = s.scalars(
                select(OutboxTask)
                .join(Operation, Operation.id == OutboxTask.operation_id)
                .where(
                    OutboxTask.due_at <= operation_time,
                    or_(
                        and_(
                            OutboxTask.state == TaskState.PENDING,
                            or_(OutboxTask.not_before.is_(None), OutboxTask.not_before <= func.now()),
                        ),
                        and_(OutboxTask.state == TaskState.LEASED, OutboxTask.lease_until < func.now()),
                    ),
                    OutboxTask.operation_id == self.only if self.only else true(),
                )
                .order_by(OutboxTask.priority, OutboxTask.due_at, OutboxTask.created_at)
                .limit(1)
                .with_for_update(of=OutboxTask, skip_locked=True)
            ).one_or_none()
            if task is None:
                return None
            task.state = TaskState.LEASED
            task.lease_owner = self.name
            task.lease_until = datetime.now(UTC) + timedelta(seconds=get_settings().worker_lease_seconds)
            task.attempts += 1
            return Claim(task.id, task.operation_id, TaskType(task.type), task.payload.get("trigger", ""))

    def _still_mine(self, s, claim: Claim) -> OutboxTask | None:
        task = s.get(OutboxTask, claim.task_id, with_for_update=True, populate_existing=True)
        mine = task is not None and task.state == TaskState.LEASED and task.lease_owner == self.name
        return task if mine else None

    def execute(self, claim: Claim) -> None:
        if claim.type == TaskType.REPLAN:
            for attempt in range(PLAN_ATTEMPTS):
                with unit_of_work() as s:
                    planned = planning.compute(s, claim.operation_id)
                try:
                    return self._finish(
                        claim, ActorKind.AGENT, lambda ctx, _, p=planned: planning.apply(ctx, p, claim.trigger)
                    )
                except planning.StalePlan:
                    if attempt == PLAN_ATTEMPTS - 1:
                        raise
        else:
            self._finish(claim, *HANDLERS[claim.type])

    def _finish(self, claim: Claim, kind: ActorKind, handler) -> None:
        with unit_of_work() as s:
            ctx = lock_operation(s, claim.operation_id, kind=kind)
            task = self._still_mine(s, claim)
            if task is None:
                return
            ctx.causation_id = task.causation_id
            handler(ctx, task)
            task.state = TaskState.DONE
            task.finished_at = datetime.now(UTC)
            task.last_error = None

    def give_up(self, claim: Claim, error: Exception) -> None:
        """Retry with growing delay, then hand the problem to the coordinator."""
        text = f"{type(error).__name__}: {error}"[:500]
        try:
            with unit_of_work() as s:
                ctx = lock_operation(s, claim.operation_id, kind=ActorKind.AGENT)
                task = self._still_mine(s, claim)
                if task is None:
                    return
                task.last_error = text
                if task.attempts < task.max_attempts:
                    task.state = TaskState.PENDING
                    task.not_before = datetime.now(UTC) + timedelta(seconds=min(2**task.attempts, 30))
                    return
                task.state = TaskState.FAILED
                self.failed += 1
                cases.open_case(
                    ctx, CaseType.TASK_FAILED, task,
                    summary=f"The agent could not finish {claim.type} after {task.attempts} tries",
                    suggestion="Check the worker log, then handle this step by hand",
                )  # fmt: skip
        except NotFound:
            pass  # The operation was reset while this task was running.

    def run_one(self) -> bool:
        claim = self.claim()
        if claim is None:
            return False
        correlation_id.set(uuid.uuid4())
        started = time.perf_counter()
        try:
            self.execute(claim)
            self.done += 1
            status = "ok"
        except Exception as error:
            log.exception("task failed", extra={"task": claim.task_id, "type": claim.type})
            self.give_up(claim, error)
            status = "error"
        took = (time.perf_counter() - started) * 1000
        log.info(
            "task finished",
            extra={"task": claim.task_id, "type": claim.type, "status": status, "ms": round(took, 1)},
        )
        return True

    def run_until_idle(self, limit: int = 500) -> int:
        count = 0
        while count < limit and self.run_one():
            count += 1
        return count

    def beat(self) -> None:
        if time.monotonic() - self._beat_at < 2:
            return
        self._beat_at = time.monotonic()
        values = {"seen_at": datetime.now(UTC), "tasks_done": self.done, "tasks_failed": self.failed}
        with unit_of_work() as s:
            s.execute(
                insert(WorkerHeartbeat)
                .values(worker=self.name, **values)
                .on_conflict_do_update(index_elements=["worker"], set_=values)
            )

    def tidy(self) -> None:
        """Every ten minutes, delete demo copies that are older than a day."""
        if get_settings().app_mode != "demo" or time.monotonic() - self._tidy_at < 600:
            return
        self._tidy_at = time.monotonic()
        from app.fixtures import seed

        with unit_of_work() as s:
            removed = seed.remove_old_copies(s)
        if removed:
            log.info("removed %d old demo copies", removed)

    def stop(self, *_: object) -> None:
        self._stop.set()

    def run_forever(self) -> None:
        log.info("worker %s started", self.name)
        while not self._stop.is_set():
            try:
                self.beat()
                if self.run_one():
                    continue
                self.tidy()
            except Exception:
                log.exception("worker loop error")
            self._stop.wait(get_settings().worker_poll_seconds)
        log.info("worker %s stopped", self.name)


def main() -> None:
    configure_logging(get_settings().log_level)
    worker = Worker()
    signal.signal(signal.SIGTERM, worker.stop)
    signal.signal(signal.SIGINT, worker.stop)
    worker.run_forever()


if __name__ == "__main__":
    main()
