"""Windows-compatible RQ worker: SimpleWorker with a signal-free death penalty.

RQ's default UnixSignalDeathPenalty requires signal.SIGALRM, which doesn't
exist on Windows. This swaps in TimerDeathPenalty (threading.Timer-based),
which works cross-platform. Not needed in the Linux Docker worker-cpu image,
only for running the worker directly on a Windows host.
"""
from redis import Redis
from rq import SimpleWorker, Queue
from rq.timeouts import TimerDeathPenalty


class WindowsSimpleWorker(SimpleWorker):
    death_penalty_class = TimerDeathPenalty


if __name__ == "__main__":
    conn = Redis.from_url("redis://localhost:6389/0")
    worker = WindowsSimpleWorker([Queue("default", connection=conn)], connection=conn)
    worker.work(with_scheduler=False)
