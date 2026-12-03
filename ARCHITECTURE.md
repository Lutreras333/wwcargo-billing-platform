# Architecture

How the system is put together, and why. The production repository is private. The code this page
points to is in [samples/](samples/) and runs on fictional data. The first figure in the
[README](README.md) shows the whole flow on one page.

## The core split: schedule and work

The decision that mattered most was to keep the scheduler and the worker completely separate.

- **The scheduler** holds no business logic. It fires and it notifies, nothing else. Today it is the
  cloud VPS's own task scheduler, firing one deterministic cycle script twice a day. The first
  generation was self-hosted n8n making HTTP calls every 30 minutes into a small Python runner service.
  Once the core became a single script, the workflow engine had nothing left to do, and the OS
  scheduler replaced it.
- **The worker** is Python, and all the real logic lives there: parsing, bookkeeping, verification,
  billing. It is identical whether the scheduler fires it or I run it by hand. In generation 1 it was
  an HTTP service with authenticated endpoints (`/check-flights`, `/process-flight`, `/invoice` and
  others). Today it is the cycle script driving the same tools directly.

```
today         Task Scheduler (clock) ──►  cycle script (Python) ──►  Sheets + QuickBooks
              twice a day                 all business logic

generation 1  n8n ──HTTP, every 30 min──►  runner service (Python)
```

Three things follow from the split. The logic is testable in isolation: the tests call the Python
directly and need no scheduler. The scheduler is swappable, and that has been tried for real: moving
from n8n to Task Scheduler touched zero lines of business logic. And a person running the command gets
the same behavior as the scheduled run.

## Data sources, and why there are several

No single source holds everything, so the system reads three feeds. Two of them are the same
logistics platform, read through its API and through its web interface.

| Feed | Provides | Notes |
|------|----------|-------|
| Logistics platform, **REST API** | Flight detection, manifest structure | The first of three detection sources |
| Logistics platform, **web interface** | Per-line weights and box markings (marcaciones) | The billing weights are reconstructed from the raw shipment rows ([highlight 1](docs/engineering-highlights.md#1-the-stored-weights-were-wrong-and-the-right-ones-could-be-recovered)) |
| **E-mail** (vendor invoices, duties reports) | Vendor charges, declared values | Parsed from PDF. Some data exists only here |

Detection does not depend on one feed. A new flight is picked up at the next scheduled cycle from the
logistics platform's API. A separate flight list and the ground handler's invoices are the second and
third detection sources, so one feed going quiet does not hide a flight. Billing figures are
cross-checked between sources. When a flight is detected before its e-mail arrives, the pipeline
records it and retries at the next cycle instead of failing.

## The trust model

The system moves real money with nobody clicking "send", so trust is enforced by structure.

1. **Write, then verify.** After any spreadsheet write, an independent pass re-reads the sheet and
   diffs it against the source files. A mismatch stops the flight and alerts a person.
2. **Prove before booking.** A parser rejects any record whose numbers do not reconcile with each
   other. A loud skip is better than a silent wrong number. The checks are listed in
   [highlight 2](docs/engineering-highlights.md#2-parsers-that-prove-instead-of-guess).
3. **Gate before sending.** A client invoice goes out only when four gates pass. Anything short of all
   four is held and flagged. The gates are listed in
   [highlight 3](docs/engineering-highlights.md#3-machine-gates-in-place-of-human-approval).

## Idempotency

Every writer is safe to run repeatedly. Each one dedupes against the live state before writing, so the
schedule can re-run freely and a crash in the middle of a batch loses nothing.

- **Dedupe on identity.** A flight and client already present is never rewritten.
- **Adopt on duplicate.** If a create times out but did land server-side, the next run finds it by
  document number, verifies that it matches, and adopts it instead of creating a second one.
- **Per-record writeback.** An identifier is written back the instant its record is created, not in a
  batch at the end, so a timeout cannot orphan work.
- **Persistent queues.** Handoffs between stages use a small on-disk queue that releases an item only
  once its downstream rows verifiably exist.
- **At-most-once inserts.** Where a writer must insert rows into the middle of a tab people are
  editing (so far one writer: the one that adds late-arriving boxes to the customer-freight ledger),
  the rows and their values go out as one atomic batch that carries a unique tag the API refuses to
  create twice. A request that is retried, or duplicated on the wire, is rejected whole instead of
  writing the rows a second time, and the tag says where the rows landed when the answer was lost.

The first three are runnable in [`samples/idempotent_writer.py`](samples/idempotent_writer.py).

## The spreadsheet as the human interface

The company's book of record is a Google Sheet, and people read and edit it daily. So formatting is
part of the data contract: colors, borders, merged cells and approval stamps are reproduced exactly,
because a row that looks wrong reads as wrong to the people who rely on it. Matching a hand-drawn
stamp's font, weight, border style and alignment was as much of the work as the numbers.

## Deployment and releases

The whole stack is plain Python plus the OS scheduler, so moving it to a new machine is a copy.

1. `git clone` the private repository.
2. Copy the git-ignored secrets and state files.
3. Install the dependencies and register the two scheduled tasks.

Releases are by hand, and have been since late November 2026. I deliver each update to the server as
a fast-forward only, and I run the full test suite on that machine before the next scheduled cycle
uses the new code. The cycle's first step was built to do this itself: pull, run the suite, roll back
to the commit that was running if the suite is red, continue on the new code if it is green. The
server no longer holds a GitHub credential, so I deliver the update and run the same two commands by
hand.

## Security posture

- No credential, API key or token ever enters version control. That is enforced by `.gitignore` and
  verified against the full history. Secrets live only on the machines that run the pipeline.
- The current cycle script exposes no network surface at all. Generation 1's HTTP runner required a
  shared secret on every request.
- Under the scheduler, any path that would open an interactive prompt (an OAuth consent, a credential
  dialog) raises immediately instead of hanging headless.
- Untrusted input (e-mails, PDFs, API responses) is treated as data, never as instructions. It can
  propose a row. It cannot trigger a send on its own.
