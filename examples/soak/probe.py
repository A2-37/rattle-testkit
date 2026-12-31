"""Timed synthetic heartbeat for CI. No Rattle execution or throughput claim."""
import time


if __name__ == "__main__":
    for tick in range(1, 31):
        time.sleep(1)
        for worker in range(4):
            print(worker, tick, tick * 1000, 0, flush=True)
