"""Work that carries on in the background after a request has been answered.

Two uses:

- Requests that must take the same time whatever happens inside them. Signing up or asking for a password
  reset must not show, by answering faster or slower, whether an email address has an account. Those
  handlers check the input, hand the real work to a Worker and answer at once.
- Slow work nobody should wait for, such as checking outside sources for an organization's signals.

A Worker has a fixed number of threads and a fixed-size waiting list. A flood of requests can therefore
never start an unlimited number of threads or pile up unlimited work: when the list is full, new jobs
are refused.
"""

import logging
import queue
import threading
from collections.abc import Callable

log = logging.getLogger("deferred")


class Worker:
    """Runs queued jobs on `threads` background threads, with at most `max_waiting` jobs waiting."""

    def __init__(self, name: str, *, threads: int = 1, max_waiting: int = 500):
        self.name = name
        self._thread_count = threads
        self._jobs: queue.Queue = queue.Queue(maxsize=max_waiting)
        self._threads: list[threading.Thread] = []
        self._lock = threading.Lock()

    def run_soon(self, job: Callable, *arguments) -> bool:
        """Queue `job(*arguments)`. Returns False if too much work is already waiting."""
        self._start_threads()
        try:
            self._jobs.put_nowait((job, arguments))
        except queue.Full:
            log.error("The %s worker is full, so a job was refused", self.name)
            return False
        return True

    def wait_until_idle(self) -> None:
        """Block until every queued job has finished. Used by tests."""
        self._jobs.join()

    def _start_threads(self) -> None:
        with self._lock:
            self._threads = [thread for thread in self._threads if thread.is_alive()]
            while len(self._threads) < self._thread_count:
                thread = threading.Thread(target=self._work, name=f"{self.name}-worker", daemon=True)
                thread.start()
                self._threads.append(thread)

    def _work(self) -> None:
        while True:
            job, arguments = self._jobs.get()
            try:
                job(*arguments)
            except Exception:  # one failed job must not stop the ones behind it
                log.exception("A %s job failed", self.name)
            finally:
                self._jobs.task_done()
