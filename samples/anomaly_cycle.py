"""The daily cycle in miniature: a deterministic core, AI kept at the edge.

This is the sanitized shape of the production runner. The real system fires
twice a day from a cloud VPS's task scheduler with no person and no AI agent
running it. Every step is a plain subprocess, every outcome is captured, and
every oddity becomes a typed anomaly instead of a judgment call.

Five design rules. The code below shows rules 1 to 3. Rules 4 and 5 describe
how production is run, and nothing in this file exercises them.

  1. Capture before you consume. The first version of the team-inbox step
     marked e-mails as seen in the same call that read them, so a parsing
     bug acknowledged mail that nobody ever saw. Now the step reads, records
     the anomaly, and only then acknowledges.
  2. Tiered severity, tiered subject. A run ends [ok], [CHECK: n items] or
     [N PROBLEMS], so the subject line of the report gives the result before
     the e-mail is opened. A benign review item never marks the run failed.
  3. One cycle at a time. An O_EXCL lock file, broken as stale after four
     hours, keeps a hung morning run from colliding with the evening run.
  4. Headless means headless. Under the scheduler, any path that would open
     an interactive prompt (an OAuth consent, a credential dialog) raises
     immediately instead of hanging.
  5. AI agents never run the pipeline. When the cycle flags something, a
     person hands an agent the machine-readable anomaly report to
     investigate.

Run it: python samples/anomaly_cycle.py. The steps are self-contained and
fictional. The demo's one benign inbox item lands in the check tier, so the
run prints [CHECK: 1 items] and exits 0. That is rule 2 at work. Only a
problem-tier anomaly exits 1, which is how the scheduler reads the result.
"""

import json
import os
import subprocess
import sys
import time

REPORTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
LOCK_STALE_SECONDS = 4 * 3600

# In production these are real tool scripts on disk. Here they are inline
# stubs (run_tool prepends sys.executable, so ["-c", ...] runs unchanged).
# The demo stays self-contained and every step is still a subprocess.
FICTIONAL_INBOX_READ = [
    "-c", "print('SUBJECT: pallet count query, flight 000-1234 (fictional)')"]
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
            # The cause is always "step failed", never the note. The note
            # describes the step's successful shape ("clean", "2 new") and
            # must not be mistaken for the anomaly's cause.
            self.anomaly(name, "step failed", output)

    def anomaly(self, where: str, what: str, detail: str = "",
                kind: str = "problem") -> None:
        """kind='problem': something broke or money would be wrong.
        kind='check': mechanically fine, but a person should look."""
        self.anomalies.append({"where": where, "what": what, "kind": kind,
                               "detail": str(detail)[-1000:]})

    @property
    def problems(self):
        return [a for a in self.anomalies if a["kind"] != "check"]

    @property
    def checks(self):
        return [a for a in self.anomalies if a["kind"] == "check"]


def run_tool(args: list[str], timeout: int = 1800) -> tuple[bool, str]:
    """Every pipeline step is a subprocess: output captured, time bounded."""
    try:
        p = subprocess.run([sys.executable] + args, capture_output=True,
                           text=True, timeout=timeout)
        return p.returncode == 0, (p.stdout + p.stderr)
    except subprocess.TimeoutExpired:
        return False, f"TIMEOUT after {timeout}s"


def acquire_lock() -> str | None:
    """An O_EXCL lock, so two cycles cannot overlap. A stale lock is broken."""
    os.makedirs(REPORTS, exist_ok=True)
    lock = os.path.join(REPORTS, "cycle.lock")
    try:
        if (os.path.exists(lock)
                and time.time() - os.path.getmtime(lock) > LOCK_STALE_SECONDS):
            try:
                os.remove(lock)
            except FileNotFoundError:
                pass    # Another starter removed it first. Removal is best
                        # effort: the O_EXCL open below decides who holds it.
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return lock
    except FileExistsError:
        return None


def inbox_step(cycle: Cycle) -> None:
    """Capture first, acknowledge second.

    In production this reads a team inbox where a one-line e-mail can change
    billing rates. The read call has no side effects. Only after every
    subject line is recorded as an anomaly does a second call mark the mail
    acknowledged. A rate-change keyword raises the whole batch to the problem
    tier, and the subject line of the report changes with it.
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
    """One JSON report per run, and a subject line that gives the result."""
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
    # Printed relative to the repository, so the line reads the same on any
    # machine (the minute in the file name is the only part that changes).
    print(f"cycle {subject} -> samples/reports/{os.path.basename(path)}")
    # Exit 1 only for the problem tier. A review item must not fail the task.
    return 1 if cycle.problems else 0


def main() -> int:
    lock = acquire_lock()
    if lock is None:
        # A second starter leaves with exit 0. This is the one path that
        # returns before the assertions below. CI runs the samples one at a
        # time, so it never takes it.
        print("another cycle is running, exiting")
        return 0
    try:
        cycle = Cycle()
        inbox_step(cycle)
        # ... the detect, ingest, book, verify and bill steps go here ...

        # The demo checks its own tiering: one benign inbox item must land in
        # the check tier (a person should look) without failing the run
        # (rule 2).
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
