"""Ordered parallel work with a bounded number of pages in memory."""

from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor

from app.processing.types import PageResult


def run_in_order(tasks: Iterator[Callable[[], PageResult]], threads: int) -> Iterator[PageResult]:
    """Run tasks on threads and yield results in order.

    Tasks are taken from the iterator only as others finish. Page images are large, so this keeps
    a 1,000-page scan from filling the memory. Threads are enough because the heavy work happens
    in Tesseract processes and in OpenCV, outside Python's global lock.
    """
    pending: deque[Future[PageResult]] = deque()
    executor = ThreadPoolExecutor(max_workers=threads, thread_name_prefix="ocr")
    try:
        for task in tasks:
            pending.append(executor.submit(task))
            if len(pending) >= threads * 2:
                yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()
    finally:
        executor.shutdown(wait=True, cancel_futures=True)
