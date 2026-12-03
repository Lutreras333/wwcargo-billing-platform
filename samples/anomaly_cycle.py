"""The autonomous daily cycle, distilled -- deterministic core, AI on the edges.

This is the sanitized shape of the production runner. The real system fires
twice a day from a cloud VPS's task scheduler with no human (and no AI) in
the loop: every step is a plain subprocess, every outcome is captured, and
every oddity becomes a TYPED anomaly instead of a judgment call.

Design rules this file demonstrates (all battle-tested in production):

  1. CAPTURE BEFORE YOU CONSUME. The first version of the team-inbox step
     marked emails "seen" in the same call that read them -- so a parsing
     bug silently acknowledged mail nobody ever saw. Now: read, record the
     anomaly, and only then acknowledge.
  2. TIERED SEVERITY, TIERED SUBJECT. A run ends [ok], [CHECK: n items],
     or [N PROBLEMS] -- the notification subject line tells the story
     before it's opened. Benign review-items never mark the run failed.
  3. ONE CYCLE AT A TIME. An O_EXCL lock file (stale-broken after 4h)
     means a hung morning run can never collide with the evening run.
  4. HEADLESS MEANS HEADLESS. Under the scheduler, any path that would
     open an interactive prompt (OAuth consent, a credential dialog)
     raises immediately -- a loud anomaly beats a silent forever-hang.
  5. AI IS THE EXCEPTION HANDLER, NOT THE RUNNER. Agents never execute
     the pipeline. When it flags something, a person hands an agent the
     machine-readable anomaly report to investigate.

Run it: python samples/anomaly_cycle.py -- self-contained fictional steps.
The demo's one benign inbox item lands check-tier, so the run prints
[CHECK: 1 items] and exits 0: rule 2, live. Only problem-tier anomalies
exit 1, matching how the scheduler interprets results.
"""

import json
import os
import subprocess
import sys
import time

REPORTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
LOCK_STALE_SECONDS = 4 * 3600

# In production these are real tool scripts on disk. Here they are inline
# stubs (run_tool prepends sys.executable, so ["-c", ...] runs unchanged),
# which keeps the demo self-contained while keeping the every-step-is-a-
# subprocess pattern honest.
FICTIONAL_INBOX_READ = [
    "-c", "print('SUBJECT: pallet count query -- flight 000-1234 (fictional)')"]
FICTIONAL_INBOX_ACK = ["-c", "pass  # acknowledge (fictional)"]


class Cycle:
    """Collects step results and typed anomalies for one scheduled run."""

    def __init__(self):
        self.steps = []
        self.anomalies = []   # {"where", "what", "kind": "problem"|"check"}

    def step(self, name: str, ok: bool, output: str, note: str = "") -> None:
        self.steps.append({"step": name, "ok": bool(ok), "note": note,
                           "output": output[-2000:]})
        if not ok:
            # NOT `note or "step failed"`: the note describes the step's
            # successful shape ("clean", "2 new") and must never be
            # mistaken for the anomaly's cause.
            self.anomaly(name, "step failed", output)

    def anomaly(self, where: str, what: str, detail: str = "",
                kind: str = "problem") -> None:
        """kind='problem': something broke or money would be wrong.
        kind='check': mechanically fine, but a human should look."""
        self.anomalies.append({"where": where, "what": what, "kind": kind,
                               "detail": str(detail)[-1000:]})

    @property
    def problems(self):
        return [a for a in self.anomalies if a["kind"] != "check"]

    @property
    def checks(self):
        return [a for a in self.anomalies if a["kind"] == "check"]


def run_tool(args: list[str], timeout: int = 1800) -> tuple[bool, str]:
    """Every pipeline step is a subprocess: captured, bounded, crash-proof."""
    try:
        p = subprocess.run([sys.executable] + args, capture_output=True,
                           text=True, timeout=timeout)
        return p.returncode == 0, (p.stdout + p.stderr)
    except subprocess.TimeoutExpired:
        return False, f"TIMEOUT after {timeout}s"


def acquire_lock() -> str | None:
    """O_EXCL lock so two cycles can never overlap; stale locks break."""
    os.makedirs(REPORTS, exist_ok=True)
    lock = os.path.join(REPORTS, "cycle.lock")
    try:
        if (os.path.exists(lock)
                and time.time() - os.path.getmtime(lock) > LOCK_STALE_SECONDS):
            try:
                os.remove(lock)
            except FileNotFoundError:
                pass    # another starter broke it first; removal is
                        # best-effort -- O_EXCL below is the sole arbiter
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return lock
    except FileExistsError:
        return None


def inbox_step(cycle: Cycle) -> None:
    """CAPTURE FIRST, ACKNOWLEDGE SECOND -- the rule that saved us.

    In production this reads a team inbox where a one-line email can change
    billing rates. The read call takes no side effects; only after every
    subject line is recorded as an anomaly does a second call mark them
    acknowledged. A rate-change keyword upgrades the whole batch to
    problem-tier: the notification subject gets loud.
    """
    ok, out = run_tool(FICTIONAL_INBOX_READ)                   # read-only
    subjects = [line.split("SUBJECT:", 1)[1].strip()
                for line in out.splitlines() if "SUBJECT:" in line]
    rate_change = "RATE CHANGE" in out
    cycle.step("team-inbox", ok, out,
               f"{len(subjects)} new" if subjects else "clean")
    for subj in subjects:
        cycle.anomaly("team-inbox", "email needs a human read", subj,
                      kind="problem" if rate_change else "check")
    if subjects:
        run_tool(FICTIONAL_INBOX_ACK)


def report(cycle: Cycle) -> int:
    """One JSON artifact per run + a subject line that tells the story."""
    stamp = time.strftime("%Y%m%d_%H%M")
    path = os.path.join(REPORTS, f"cycle_{stamp}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"steps": cycle.steps, "anomalies": cycle.anomalies}, f,
                  indent=1)
    if cycle.problems:
        subject = f"[{len(cycle.problems)} PROBLEMS]"
    elif cycle.checks:
        subject = f"[CHECK: {len(cycle.checks)} items]"
    else:
        subject = "[ok]"
    print(f"cycle {subject} -> {path}")
    # exit 1 ONLY for problem-tier: review-items must not fail the task
    return 1 if cycle.problems else 0


def main() -> int:
    lock = acquire_lock()
    if lock is None:
        print("another cycle is running -- exiting cleanly")
        return 0
    try:
        cycle = Cycle()
        inbox_step(cycle)
        # ... detect -> ingest -> book -> verify -> bill steps here ...

        # The demo proves its own tiering: one benign inbox item must land
        # check-tier (human should look) without failing the run (rule 2).
        assert [a["kind"] for a in cycle.anomalies] == ["check"]
        assert "pallet count query" in cycle.anomalies[0]["detail"]
        code = report(cycle)
        assert code == 0, "check-tier items must never fail the run"
        return code
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
