# WWCARGO — Billing Automation Platform

[![samples](https://github.com/Lutreras333/wwcargo-billing-platform/actions/workflows/samples.yml/badge.svg)](https://github.com/Lutreras333/wwcargo-billing-platform/actions/workflows/samples.yml)
![python](https://img.shields.io/badge/python-3.13-blue)
![status](https://img.shields.io/badge/status-in%20production-success)

> A production system that automates the end-to-end billing cycle of a
> fresh-flower air-cargo business (South America → Miami): flight detection,
> shipment-manifest ingestion, spreadsheet bookkeeping, and customer/vendor
> invoicing — with machine-verification gates in front of every dollar.

**This is a public showcase.** The production repository is private (it embeds
real client and pricing data). The code samples here use fictional data and
exist to demonstrate the architecture and engineering decisions. Happy to walk
through the real system in an interview.

---

## The problem

A logistics company billed every flight by hand: reading shipment
manifests and vendor invoices out of email, transcribing them into a sprawling
Google Sheet with live formulas, and keying customer invoices and vendor bills
into QuickBooks one at a time. Hours per day, and a single fat-fingered weight
or a missed markup quietly costs real money.

The goal: make it run itself — detect each flight automatically, do the
bookkeeping and billing exactly the way the humans did (down to the sheet's
colors, borders, and stamps), and only involve a person when something doesn't
reconcile.

## What it does

```
 Logistics API + web session ─┐        ┌─► Google Sheets  (the company's books)
 (flight detection, manifests,│        │
  reconstructed weights)      ├─runner ┤
 Email (vendor invoice PDFs,  │(Python │
  duties reports)            ─┘ tools) └─► QuickBooks Online  (customer
                                ▲            invoices + vendor bills)
                                │ runs the cycle script
              cloud VPS Task Scheduler ──► tiered email alerts
              (autonomous 2x-daily cycles)   [ok / check / problems]
```

| Stage | What happens |
|-------|-------------|
| **Detect** | A scheduled job polls the logistics API; new flights surface in the feed and get grabbed there — no waiting on forwarded emails. |
| **Ingest** | Manifests and vendor invoice PDFs are pulled and parsed. A weights figure the API doesn't expose is *reconstructed* from raw shipment rows (see below). |
| **Book** | Six spreadsheet ledgers are written with live formulas and exact formatting — the sheet stays human-readable and hand-editable. |
| **Verify** | Every write is re-checked against its source files before any money moves. |
| **Bill** | Customer invoices are created and e-mailed from QuickBooks, and vendor bills are booked there — with a hard rule: if the numbers don't line up with the source documents, the item is *parked* for review and nothing goes out. |

## Results

- Moves **six figures of client billing every month** with no one at the keyboard,
  across **26 client companies**.
- Created and e-mailed **909 client invoices with no person involved** between
  7 October and 17 November 2026, up to 105 in a single cycle.
- Runs as an **autonomous cloud runner**: the VPS wakes on its schedule, does
  the day's books, and reports by tiered email — a clean run is one line;
  anomalies go to a person, who can hand the run's machine-readable report to
  an AI agent to investigate. Reentry locks and
  headless-auth guards keep a hung cycle from colliding or stalling silently.
- Replaced a multi-hour daily manual process end to end.
- **1,260 automated tests** in the private production repo as of December 2026.
  All of them run in a pre-push hook, and its CI re-runs 1,255 of them on every
  push; the other 5 need real client files or a PDF library the CI image does
  not carry. (The badge at the top of this page is this showcase's own CI:
  it executes every public sample, and each sample asserts its documented
  outcome.)
- Every release is checked on the production server before it runs: the update
  is fast-forward only, and the full test suite runs there before the next
  cycle uses the new code.

## By the numbers

| | |
|---|---|
| Money lanes automated | 6 ledgers × 2 country pipelines |
| Weight reconstruction | reproduces the hand-billed weight on 470 / 470 shipments of the three flights it was checked against, exact to the kg |
| Integrations | Google Sheets · Gmail · QuickBooks Online · logistics API + web |
| Automated tests | 1,260 before every push, 1,255 of them again in the production repo's CI (Dec 2026) + every public sample asserted here |
| Human steps on a flight that passes its gates | 0 (a flight that fails one is held for a person) |

See the full [capabilities catalog](docs/capabilities.md) for everything the
platform does.

---

## Engineering highlights

Four problems worth reading about — full writeups in
[`docs/engineering-highlights.md`](docs/engineering-highlights.md):

**1. Reconstructing weights the API wouldn't give up.**
The billing weights weren't exposed by the logistics API, and its stored totals
were corrupted by a data-entry quirk (suppliers typed line *totals* into a
*per-unit* field, so the system multiplied them by the case count). By treating
months of already-billed invoices as ground truth and fitting candidate rules
across every field, I recovered the exact per-line weights —
[**the rule reproduces the hand-billed weight to the kilogram on all 470 shipments of the three flights it was checked against**](samples/weight_reconstruction.py).

**2. Parsers that prove instead of guess.**
Financial parsers never write an unproven number. A vendor invoice is only
booked if its memo *reconciles with its own totals* — fee lines must sum to the
invoice total, piece counts must agree, the printed total must match the charge
line. [Anything off is skipped loudly, never silently guessed.](samples/proving_parser.py)

**3. Machine gates in place of human approval.**
Full automation without a human in the loop demanded a hard safety layer:
[re-verify every write against source, hold on any resolver problem or audit
failure, and require a customer email on file before sending.](samples/verification_gate.py)
Anything questionable is held and pinged, not sent.

**4. A deterministic core with an AI exception handler.**
The daily cycle is one dependency-free script: every step is a plain
subprocess with captured output, and every oddity lands in a typed anomaly
report instead of a judgment call. The only model call inside the cycle reads
scanned air waybills and is cross-checked against the manifest. AI agents never
run the pipeline; when it flags something, a person hands them its report to
investigate.
[Sanitized pattern here.](samples/anomaly_cycle.py)

---

## Stack

**Language** Python 3.13 ·
**Integrations** Google Sheets & Gmail APIs, QuickBooks Online API, a logistics
platform (REST API + authenticated web interface) ·
**Automation** Windows Task Scheduler on an always-on cloud VPS (autonomous scheduled cycles; previously n8n/Docker) ·
**Quality** pytest, ruff, a pre-push hook, GitHub Actions CI ·
**Notifications** tiered email alerts (ok / needs-review / problems)

## Architecture

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the full design — the
schedule/worker split, the trust model, idempotency, and how releases reach
the server.

---

## How it was built

Designed and built by **Lucas Utreras Acevedo** (Computer Engineering) for an
air-cargo logistics company. I used an AI assistant as a pair-programmer to accelerate
implementation; the architecture, the trade-offs and the rules the system
enforces are mine, and I run it in production. Ask me why any part is built
the way it is. I believe in being transparent about how modern software gets built.
