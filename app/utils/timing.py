import time


class Stopwatch:
    """Measures elapsed wall-clock time since it was created."""

    def __init__(self) -> None:
        self._start = time.perf_counter()

    def elapsed_ms(self) -> int:
        return round((time.perf_counter() - self._start) * 1000)
