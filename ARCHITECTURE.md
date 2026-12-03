# Architecture

A design walkthrough of the WWCARGO billing platform. Code samples referenced
here use fictional data; the production repository is private.

## The core split: schedule vs. work

The single most important decision was keeping the *scheduler* and the *worker*
completely separate.

- **The scheduler** holds no business logic — it does nothing but fire and
  notify. Today it is the cloud VPS's own task scheduler, firing one
  deterministic cycle script twice a day. The first generation was self-hosted
  n8n firing HTTP calls every 30 minutes into a small Python runner service;
  once the core became a single dependency-free script, the workflow engine no
  longer earned its keep and the OS scheduler replaced it.
- **The worker** is Python, and all the real logic — parsing, bookkeeping,
  verification, billing — lives there, identical whether fired by the
  scheduler or run by hand. In generation 1 it was an HTTP service with
  authenticated endpoints (`/check-flights`, `/process-flight`, `/invoice`,
  …); today it is the cycle script driving the same tools directly.

```
Task Scheduler (clock)  ──►  cycle script (Python)  ──►  Sheets + QuickBooks
     twice daily              all business logic
(gen 1: n8n ──HTTP──► runner service, every 30 min — swapped out untouched)
```

Why it matters: the intelligence is testable in isolation (1,260 tests hit the
Python directly, no scheduler needed), the scheduler is swappable — not
hypothetically: migrating n8n → Task Scheduler touched zero lines of business
logic, which was the point of the split — and a human running a command gets
the same behavior as the scheduled run.

## Data sources, and why there are several

No single system holds everything, so the platform fuses three feeds:

| Source | Provides | Notes |
|--------|----------|-------|
| Logistics **partner API** | Flight detection, manifest structure | Fast; sees a flight before its paperwork exists |
| Logistics **web interface** | Per-line weights & marcaciones | The billing weights are *reconstructed* from the raw shipment rows (see engineering highlights) |
| **Email** (vendor invoices, duties reports) | Vendor charges, declared values | Parsed from PDF; some data lives only here |

Detection is API-driven; billing figures are cross-checked between sources. When
a flight is detected before its email arrives, the pipeline records it and
quietly retries next cycle rather than failing.

## The trust model

This system moves real money with no human clicking "send," so trust is
enforced structurally, not assumed:

1. **Write, then verify.** After any spreadsheet write, an independent pass
   re-reads the sheet and diffs it against the source files. A mismatch stops
   the flight and alerts a human.
2. **Prove before booking.** Parsers reject any record whose numbers don't
   reconcile internally (fee lines summing to totals, piece counts agreeing).
   A loud skip always beats a silent wrong number.
3. **Gate before sending.** Invoicing requires: verification passed, zero
   unresolved entities, a clean audit, and a customer email on file. Anything
   short of all four → held and flagged.

## Idempotency

Every writer is safe to run repeatedly. Each dedupes against the live state
before writing, so the schedule can re-run freely and a crash mid-batch
loses nothing:

- **Dedupe on identity** — a flight/client already present is never rewritten.
- **Adopt-on-duplicate** — if a create times out but actually landed
  server-side, the next run finds it by document number, verifies it matches,
  and adopts it instead of creating a double.
- **Per-record writeback** — identifiers are written back the instant each
  record is created, not batched at the end, so a timeout can't orphan work.
- **Persistent queues** — cross-stage handoffs use a small on-disk queue that
  only releases an item once its downstream rows verifiably exist.
- **At-most-once inserts** — where a writer must insert rows into the middle
  of a tab people are editing (so far one writer: the one that adds
  late-arriving boxes to the customer-freight ledger), the rows and their
  values go out as one atomic batch that carries a unique tag the API refuses
  to create twice. A request that is retried, or duplicated on the wire, is
  rejected whole instead of writing the rows a second time, and the tag says
  where the rows landed when the answer was lost.

Runnable illustration:
[`samples/idempotent_writer.py`](samples/idempotent_writer.py).

## The spreadsheet as the human interface

The company's book of record is a Google Sheet, and people read and edit it
daily. So formatting is treated as part of the data contract: colors,
borders, merged cells, and approval stamps are reproduced exactly, because a
row that looks wrong reads as wrong to the humans who rely on it. Getting this
right — matching a hand-drawn stamp's font, weight, border style, and
alignment — was as much of the work as the numbers.

## Deployment & portability

Because the whole stack is plain Python plus the OS scheduler, moving it to a
new machine is a copy, not a rebuild:

1. `git clone` the (private) repo.
2. Copy the git-ignored secrets and state files.
3. Install the dependencies and register the two scheduled tasks.

(The first generation shipped a bootstrap script that also stood up n8n in
Docker. With the workflow engine retired there is nothing left to stand up.)

Releases are deliberately boring. An update reaches the server as a
fast-forward only, and the full test suite runs on the machine that will
execute the cycle before the next scheduled run. The cycle's first step was
built to do this itself: pull, run the suite, roll back to the commit that was
running if the suite is red, continue on the new code if it is green. Since
late November 2026 the server holds no GitHub credential, so I deliver the
update and run the same two commands by hand.

## Security posture

- No credential, API key, or token ever enters version control (enforced by
  `.gitignore`, verified against full history). Secrets live only on the
  machines that run the pipeline.
- The current cycle script exposes no network surface at all; generation 1's
  HTTP runner required a shared secret on every request. Under the scheduler,
  any path that would open an interactive prompt (an OAuth consent, a
  credential dialog) raises immediately instead of hanging headless.
- Untrusted input (emails, PDFs, API responses) is treated as *data, never
  instructions* — it can propose a row but can never trigger a send on its own.
