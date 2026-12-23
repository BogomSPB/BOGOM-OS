# SPDX-License-Identifier: AGPL-3.0-only
"""Цепочки поручений для доверенного локального исполнителя.

Отдельная БД на профиль. Текст поручения сюда не передают. Резервирование
не разрешает действие. Перед отправкой нужны begin и действующий допуск.
"""
from dataclasses import dataclass
from local_scheduler import Job, Scheduler, _identifier, _number


@dataclass(frozen=True)
class Step:
    operation: str
    task: str
    position: int
    attempt: str


class PlanQueue:
    _scheduler = Scheduler

    def __init__(self, path):
        self._queue = self._scheduler(path, capacity=1)
        self._issued = None
        with self._queue._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS plan_steps (
                operation TEXT PRIMARY KEY, task TEXT NOT NULL, position INTEGER NOT NULL,
                attempt TEXT UNIQUE, effect TEXT, UNIQUE(task,position))""")
            db.execute("""CREATE TABLE IF NOT EXISTS plan_stops (
                task TEXT PRIMARY KEY NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS plan_attempts (
                attempt TEXT PRIMARY KEY NOT NULL, operation TEXT NOT NULL, outcome TEXT)""")
            if db.execute("""SELECT 1 FROM jobs LEFT JOIN plan_steps ON id=operation
                             WHERE operation IS NULL""").fetchone():
                raise ValueError("use_dedicated_plan_database")

    def add(self, task, operations, *, rank, deadline):
        with self._queue._transaction() as db:
            self._add(db, task, operations, rank=rank, deadline=deadline)

    def _add(self, db, task, operations, *, rank, deadline):
        _identifier(task)
        if not isinstance(operations, (tuple, list)) or not 1 <= len(operations) <= 1024:
            raise ValueError("invalid_steps")
        for i, op in enumerate(operations):
            job = Job(op, "owner", rank, 1, deadline, operations[i-1] if i else None)
            db.execute("INSERT INTO plan_steps(operation,task,position) VALUES (?,?,?)",
                       (job.id, task, i))
            if self._queue._submit_from_db(db, job) != "queued":
                raise ValueError("operation_conflict")

    def prioritize(self, task, rank):
        with self._queue._transaction() as db:
            return self._prioritize(db, task, rank)

    @staticmethod
    def _prioritize(db, task, rank):
        return db.execute("""UPDATE jobs SET rank=? WHERE state='queued' AND id IN
            (SELECT operation FROM plan_steps WHERE task=?)""",
                          (_number(rank), _identifier(task))).rowcount

    def cancel(self, task):
        with self._queue._transaction() as db:
            return self._cancel(db, task)

    @staticmethod
    def _cancel(db, task):
        # Подтверждение уже начатой операции всё ещё нужно принять.
        _identifier(task)
        db.execute("""INSERT OR IGNORE INTO plan_stops SELECT task FROM plan_steps
                      WHERE task=? LIMIT 1""", (task,))
        db.execute("""UPDATE jobs SET state='cancelling' WHERE state='reserved'
                      AND id IN (SELECT operation FROM plan_steps WHERE task=?)""", (task,))
        return db.execute("""UPDATE jobs SET state='cancelled' WHERE state='queued'
            AND id IN (SELECT operation FROM plan_steps WHERE task=?)""", (task,)).rowcount

    def _reserve(self, db, now):
        slot = self._queue._reserve_from_db(db, now=_number(now))
        if slot is None:
            return None
        row = db.execute("SELECT task,position FROM plan_steps WHERE operation=? AND attempt IS NULL",
                         (slot.job_id,)).fetchone()
        if row is None:
            raise RuntimeError("untracked_operation")
        db.execute("UPDATE plan_steps SET attempt=? WHERE operation=?", (slot.token, slot.job_id))
        return Step(slot.job_id, *row, slot.token)

    def reserve(self, *, now):
        with self._queue._transaction() as db:
            step = self._reserve(db, now)
        if step is not None:
            self._issued = step
        return step

    def take(self, *, clock, allowed):
        """Выбор и допуск одной транзакцией. Отправлять только после возврата."""
        with self._queue._transaction() as db:
            start = _number(clock())
            step = self._reserve(db, start)
            if step is None:
                return None
            if allowed(step) is not True:
                raise PermissionError("dispatch_denied")
            now = _number(clock())
            if now < start:
                raise PermissionError("clock_regressed")
            if db.execute("""UPDATE jobs SET state='expired',token=NULL
                             WHERE id=? AND deadline<=?""", (step.operation, now)).rowcount:
                db.execute("UPDATE plan_steps SET attempt=NULL WHERE operation=?", (step.operation,))
                return None
            db.execute("INSERT INTO plan_attempts VALUES (?,?,NULL)", (step.attempt, step.operation))
        return step

    def begin(self, step, *, clock, allowed):
        """Отметить отправку ровно один раз. Допуск проверяет доверенный адаптер.

        Должен вызываться прямо перед отправкой. Проверка допуска не выполняет
        само действие. На получателе остаётся собственная проверка полномочий.
        """
        if type(step) is not Step or step is not self._issued:
            return False
        with self._queue._transaction() as db:
            row = db.execute("""SELECT deadline FROM jobs JOIN plan_steps ON operation=id
                WHERE id=? AND task=? AND position=? AND state='reserved'
                AND token=? AND attempt=? AND effect IS NULL
                AND NOT EXISTS (SELECT 1 FROM plan_attempts WHERE attempt=?)
                AND (SELECT paused FROM control WHERE id=1)=0""",
                             (step.operation, step.task, step.position, step.attempt,
                              step.attempt, step.attempt)).fetchone()
            if not row:
                return False
            authorized = allowed(step)
            if _number(clock()) >= row[0]:
                db.execute("UPDATE jobs SET state='expiring' WHERE id=?", (step.operation,))
                return False
            if authorized is not True:
                return False
            db.execute("INSERT INTO plan_attempts VALUES (?,?,NULL)", (step.attempt, step.operation))
        return True

    def pending(self):
        """Для сверки по номеру. Результат нельзя пересылать как новую команду."""
        with self._queue._read_snapshot() as db:
            return [Step(*r) for r in db.execute("""SELECT operation,task,position,attempt
                FROM plan_steps JOIN jobs ON id=operation WHERE effect IS NULL
                AND attempt IS NOT NULL ORDER BY seq""")]

    def settle(self, step, effect):
        """Доверенная граница остановки. unknown допускает только последующую сверку."""
        if type(step) is not Step or effect not in ("applied", "absent", "unknown"):
            raise ValueError("invalid_receipt")
        with self._queue._transaction() as db:
            row = db.execute("""SELECT state,token FROM jobs JOIN plan_steps ON operation=id
                WHERE id=? AND task=? AND position=? AND attempt=? AND effect IS NULL""",
                             (step.operation, step.task, step.position, step.attempt)).fetchone()
            if not row:
                return False
            if row == ("uncertain", None):
                if effect == "unknown":
                    return False
            elif row[0] not in ("reserved", "cancelling", "expiring") or row[1] != step.attempt:
                return False
            if row[0] == "expiring":
                db.execute("INSERT OR IGNORE INTO plan_stops VALUES (?)", (step.task,))
                db.execute("""UPDATE jobs SET state='expired' WHERE state='queued' AND id IN
                              (SELECT operation FROM plan_steps WHERE task=?)""", (step.task,))
            state = {"applied": "completed", "absent": "failed", "unknown": "uncertain"}[effect]
            db.execute("UPDATE jobs SET state=?,token=NULL WHERE id=?", (state, step.operation))
            db.execute("""INSERT INTO plan_attempts VALUES (?,?,?)
                          ON CONFLICT(attempt) DO UPDATE SET outcome=excluded.outcome""",
                       (step.attempt, step.operation, effect))
            if effect != "unknown":
                db.execute("UPDATE plan_steps SET effect=? WHERE operation=?", (effect, step.operation))
            if effect == "applied":
                db.execute("INSERT INTO signals VALUES (?)", (step.operation,))
            return True

    def retry_absent(self, step, *, now):
        """Явное решение владельца после подтверждения отсутствия эффекта.

        Номер операции остаётся прежним. Новая попытка требует нового допуска.
        """
        if type(step) is not Step:
            raise ValueError("invalid_step")
        with self._queue._transaction() as db:
            changed = db.execute("""UPDATE jobs SET state=CASE WHEN deadline>? THEN 'queued'
                ELSE 'expired' END WHERE id=? AND state='failed' AND EXISTS (SELECT 1 FROM plan_steps WHERE operation=id
                    AND task=? AND position=? AND attempt=? AND effect='absent')
                AND NOT EXISTS (SELECT 1 FROM plan_stops WHERE task=?)""",
                (_number(now), step.operation, step.task, step.position, step.attempt, step.task)).rowcount
            if changed and db.execute("SELECT state FROM jobs WHERE id=?", (step.operation,)).fetchone() == ("expired",):
                return False
            if changed:
                db.execute("UPDATE plan_steps SET effect=NULL,attempt=NULL WHERE operation=?", (step.operation,))
            return bool(changed)

    def states(self, task):
        with self._queue._read_snapshot() as db:
            return list(db.execute("""SELECT operation,state FROM plan_steps JOIN jobs
                ON id=operation WHERE task=? ORDER BY position""", (_identifier(task),)))
