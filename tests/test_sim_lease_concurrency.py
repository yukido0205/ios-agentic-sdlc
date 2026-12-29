import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SIM_LEASE_PATH = REPO_ROOT / "skills" / "ios-test-runner" / "scripts" / "sim_lease.py"
QUEUE_MONITOR_PATH = REPO_ROOT / "skills" / "ios-flow-queue" / "scripts" / "queue-monitor.py"

_sl_spec = importlib.util.spec_from_file_location("sim_lease_lock_mod", SIM_LEASE_PATH)
sim_lease = importlib.util.module_from_spec(_sl_spec)
sys.modules["sim_lease_lock_mod"] = sim_lease
_sl_spec.loader.exec_module(sim_lease)

_qm_spec = importlib.util.spec_from_file_location("queue_monitor_sim_lock_mod", QUEUE_MONITOR_PATH)
queue_monitor = importlib.util.module_from_spec(_qm_spec)
sys.modules["queue_monitor_sim_lock_mod"] = queue_monitor
_qm_spec.loader.exec_module(queue_monitor)


WORKER_CONTEND_SCRIPT = """
import importlib.util, json, os, sys, time
from pathlib import Path

sim_lease_path, lock_dir, udid, barrier_file = sys.argv[1:5]
spec = importlib.util.spec_from_file_location("sl", sim_lease_path)
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)
sl.LOCK_DIR = Path(lock_dir)

deadline = time.time() + 5.0
while not os.path.exists(barrier_file) and time.time() < deadline:
    time.sleep(0.002)

ok, data = sl.try_acquire(udid, target=f"worker-{os.getpid()}")
if ok:
    time.sleep(0.15)
print(json.dumps({"pid": os.getpid(), "acquired": ok, "owner": (data or {}).get("pid")}))
"""


class SimLeaseConcurrencyTests(unittest.TestCase):
    UDID_A = "AAAAAAAA-1111-4111-8111-111111111111"
    UDID_B = "BBBBBBBB-2222-4222-8222-222222222222"
    UDID_C = "CCCCCCCC-3333-4333-8333-333333333333"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.lock_dir = Path(self._tmp.name) / "ios_sim_locks"
        self._orig_sl_dir = sim_lease.LOCK_DIR
        self._orig_qm_dir = queue_monitor.SIM_LOCK_DIR
        sim_lease.LOCK_DIR = self.lock_dir
        queue_monitor.SIM_LOCK_DIR = self.lock_dir

    def tearDown(self):
        sim_lease.LOCK_DIR = self._orig_sl_dir
        queue_monitor.SIM_LOCK_DIR = self._orig_qm_dir
        self._tmp.cleanup()

    def test_atomic_acquire_prevents_foreign_overwrite_and_foreign_release(self):
        sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
        try:
            self.lock_dir.mkdir(parents=True, exist_ok=True)
            lock_file = self.lock_dir / f"{self.UDID_A}.lock"
            lock_file.write_text(
                json.dumps(
                    {
                        "udid": self.UDID_A,
                        "pid": sleeper.pid,
                        "target": "PAY-101",
                        "acquired_at": time.time(),
                    }
                ),
                encoding="utf-8",
            )

            ok, holder = sim_lease.try_acquire(self.UDID_A, target="APP-105")
            self.assertFalse(ok)
            self.assertEqual(holder["pid"], sleeper.pid)

            self.assertFalse(sim_lease.acquire(self.UDID_A, target="APP-105"))
            sim_lease.release(self.UDID_A)  # Must be a strict no-op for non-owner
            on_disk = json.loads(lock_file.read_text(encoding="utf-8"))
            self.assertEqual(on_disk["pid"], sleeper.pid)
            self.assertEqual(on_disk["target"], "PAY-101")
        finally:
            sleeper.terminate()
            sleeper.wait(timeout=5)

    def test_multiprocess_contention_allows_exactly_one_winner(self):
        barrier = Path(self._tmp.name) / "go.barrier"
        procs = [
            subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    WORKER_CONTEND_SCRIPT,
                    str(SIM_LEASE_PATH),
                    str(self.lock_dir),
                    self.UDID_A,
                    str(barrier),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for _ in range(6)
        ]
        time.sleep(0.08)
        barrier.write_text("go", encoding="utf-8")

        results = []
        for p in procs:
            out, err = p.communicate(timeout=10)
            self.assertEqual(p.returncode, 0, err)
            results.append(json.loads(out.strip()))

        winners = [r for r in results if r["acquired"]]
        self.assertEqual(len(winners), 1, f"Expected exactly 1 winner under contention, got: {results}")
        winner_pid = winners[0]["pid"]
        for r in results:
            self.assertEqual(r["owner"], winner_pid)

    def test_parent_to_terminal_child_handoff_and_safe_parent_cleanup(self):
        parent_proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
        try:
            self.lock_dir.mkdir(parents=True, exist_ok=True)
            lock_file = self.lock_dir / f"{self.UDID_B}.lock"
            lock_file.write_text(
                json.dumps(
                    {
                        "udid": self.UDID_B,
                        "pid": parent_proc.pid,
                        "target": "PAY-202",
                        "acquired_at": time.time(),
                        "handoff_until": time.time() + 30.0,
                    }
                ),
                encoding="utf-8",
            )

            ok_stranger, _ = sim_lease.try_acquire(self.UDID_B, target="STRANGER")
            self.assertFalse(ok_stranger)

            ok_child, child_lease = sim_lease.try_acquire(
                self.UDID_B,
                target="PAY-202",
                owned_pids={os.getpid(), parent_proc.pid},
            )
            self.assertTrue(ok_child)
            self.assertEqual(child_lease["pid"], os.getpid())
            self.assertNotIn("handoff_until", child_lease)

            # mark_handoff sets bounded handoff_until when owned by caller
            self.assertTrue(sim_lease.mark_handoff(self.UDID_B, grace_s=25.0))
            refreshed = sim_lease.lock_info(self.UDID_B)
            self.assertGreater(refreshed["handoff_until"], time.time() + 10.0)

            visible_locks = queue_monitor.read_simulator_locks()
            self.assertEqual(list(visible_locks.keys()), [self.UDID_B])
            self.assertEqual(visible_locks[self.UDID_B]["pid"], os.getpid())

            sim_lease.release(self.UDID_B)
            self.assertIsNone(sim_lease.lock_info(self.UDID_B))
        finally:
            parent_proc.terminate()
            parent_proc.wait(timeout=5)

    def test_no_wait_handoff_grace_protects_dead_parent_until_expiry(self):
        short_proc = subprocess.Popen([sys.executable, "-c", "pass"])
        short_proc.wait(timeout=5)
        dead_pid = short_proc.pid

        self.lock_dir.mkdir(parents=True, exist_ok=True)
        lock_file = self.lock_dir / f"{self.UDID_C}.lock"
        now = time.time()
        lock_file.write_text(
            json.dumps(
                {
                    "udid": self.UDID_C,
                    "pid": dead_pid,
                    "target": "NOWAIT-1",
                    "acquired_at": now,
                    "handoff_until": now + 20.0,
                }
            ),
            encoding="utf-8",
        )

        ok_early, _ = sim_lease.try_acquire(self.UDID_C, target="CONTENDER")
        self.assertFalse(ok_early)
        self.assertIn(self.UDID_C, queue_monitor.read_simulator_locks())

        lock_file.write_text(
            json.dumps(
                {
                    "udid": self.UDID_C,
                    "pid": dead_pid,
                    "target": "NOWAIT-1",
                    "acquired_at": now - 40.0,
                    "handoff_until": now - 1.0,
                }
            ),
            encoding="utf-8",
        )
        ok_reclaim, reclaimed = sim_lease.try_acquire(self.UDID_C, target="RECLAIMER")
        self.assertTrue(ok_reclaim)
        self.assertEqual(reclaimed["pid"], os.getpid())
        sim_lease.release(self.UDID_C)


if __name__ == "__main__":
    unittest.main()
