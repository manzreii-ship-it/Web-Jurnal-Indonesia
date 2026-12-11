"""Always-on JurnalScope worker.

Runs the existing checkpointed auto_sync job repeatedly. Deploy this as a
persistent/background worker (not as a Streamlit web process or GitHub Action).
The auto_sync PostgreSQL advisory lock remains the single-writer safeguard.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if not os.getenv("DATABASE_URL", "").strip():
    raise SystemExit("FATAL: DATABASE_URL is required for the continuous worker.")

from modules.database import set_sync_state  # noqa: E402

STOP = False


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def request_stop(signum, _frame):
    global STOP
    STOP = True
    print(f"[{utc_now()}] Received signal {signum}; stopping after current safe point.", flush=True)


def env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(value, maximum))


def run_one_cycle() -> int:
    command = [sys.executable, str(ROOT / "scripts" / "auto_sync.py")]
    print(f"[{utc_now()}] Starting harvesting cycle.", flush=True)
    process = subprocess.Popen(command, cwd=str(ROOT))
    while process.poll() is None:
        if STOP:
            process.terminate()
            try:
                return_code = process.wait(timeout=25)
            except subprocess.TimeoutExpired:
                process.kill()
                return_code = process.wait()
            print(f"[{utc_now()}] Child worker stopped for shutdown (exit={return_code}).", flush=True)
            return return_code
        try:
            set_sync_state("continuous_worker_heartbeat", utc_now())
            set_sync_state("continuous_worker_status", "RUNNING")
        except Exception as exc:
            print(f"[{utc_now()}] Heartbeat update failed: {exc}", flush=True)
        time.sleep(30)
    return int(process.returncode or 0)


def main() -> int:
    global STOP
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    interval = env_int("HARVEST_INTERVAL_SECONDS", 300, 60, 3600)
    retry_delay = env_int("WORKER_RETRY_SECONDS", 90, 30, 900)
    cycle = 0
    set_sync_state("continuous_worker_status", "RUNNING")
    set_sync_state("continuous_worker_started_at", utc_now())
    print(f"JurnalScope always-on worker started; cycle interval={interval}s.", flush=True)

    try:
        while not STOP:
            cycle += 1
            set_sync_state("continuous_worker_cycle", str(cycle))
            set_sync_state("continuous_worker_last_cycle_started", utc_now())
            try:
                code = run_one_cycle()
                set_sync_state("continuous_worker_last_exit_code", str(code))
                set_sync_state("continuous_worker_last_cycle_finished", utc_now())
                if code == 0:
                    set_sync_state("continuous_worker_status", "RUNNING")
                    delay = interval
                else:
                    set_sync_state("continuous_worker_status", "RETRYING")
                    delay = retry_delay
                    print(f"[{utc_now()}] Harvest cycle exited {code}; retrying in {delay}s.", flush=True)
            except Exception as exc:
                set_sync_state("continuous_worker_status", "RETRYING")
                set_sync_state("continuous_worker_last_error", str(exc)[:1000])
                delay = retry_delay
                print(f"[{utc_now()}] Worker cycle failed: {exc}", flush=True)

            # Interruptible wait so deploy/restart signals are handled promptly.
            end_at = time.monotonic() + delay
            while not STOP and time.monotonic() < end_at:
                time.sleep(min(5, max(0, end_at - time.monotonic())))
    finally:
        set_sync_state("continuous_worker_status", "STOPPED")
        set_sync_state("continuous_worker_stopped_at", utc_now())
        print(f"[{utc_now()}] JurnalScope worker stopped.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
