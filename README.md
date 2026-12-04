# WWCARGO billing platform

[![samples](https://github.com/Lutreras333/wwcargo-billing-platform/actions/workflows/samples.yml/badge.svg)](https://github.com/Lutreras333/wwcargo-billing-platform/actions/workflows/samples.yml)

WWCARGO is an air-cargo logistics company that moves fresh flowers from South America to Miami, and
this system does its billing. Twice a day, with nobody at the keyboard, it picks up new flights,
writes the company's books in Google Sheets, e-mails client invoices and books vendor bills in
QuickBooks Online. It moves real money with nobody clicking send, so a record that cannot be proven
is skipped and a flight that fails a check is held. I am Lucas Utreras Acevedo, a Computer
Engineering student at UCF, and I am its only designer, builder and operator.

| | What it counts | When |
|---:|---|---|
| **909** | client invoices created and e-mailed with no person involved | 7&nbsp;Oct to 17&nbsp;Nov&nbsp;2026 |
| **26** | client companies, six figures of billing a month | Nov&nbsp;2026 |
| **470&nbsp;/&nbsp;470** | shipments of the three flights the weight rule was checked against, a one-time check | Jul&nbsp;2026 |
| **1,260** | automated tests before every push, 1,255 of them again in CI | 3&nbsp;Dec&nbsp;2026 |

The most in a single cycle was 105 invoices, on 24 Oct 2026.

The production code is private. This repository is the case study: the design, four engineering
problems, and five runnable samples on fictional data.

## What one cycle does

The OS scheduler fires one Python script twice a day, twelve hours apart: 8 AM and 8 PM Eastern in
winter. It runs five stages in order. Each stage is several named steps, and the run report counts
them: the report of 4 Dec 2026 lists 36, all completed.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/pipeline-dark.svg">
  <img alt="Diagram of the system. Three feeds enter one deterministic script that the OS scheduler fires twice a day: the logistics platform's REST API, the same platform's web interface, and e-mail carrying vendor invoice PDFs and duties reports. The script runs five stages in order: Detect, Ingest, Book, Verify, Bill. Book writes Google Sheets, Verify reads it back, and Bill posts to QuickBooks Online, where client invoices are e-mailed and vendor bills are booked. From Verify and Bill a hold path leads to a box that reads: a check fails, the flight is held, nothing is sent, reported in the run's e-mail, retried at the next cycle. The run's report e-mail carries one of three subject lines: [ok], [CHECK: n items] or [N PROBLEMS]." src="docs/img/pipeline-light.svg" width="880">
</picture>

1. **Detect.** New flights are picked up from the logistics platform's API. A separate flight list and the ground handler's invoices are the second and third sources, so one quiet feed does not hide a flight.
2. **Ingest.** Manifests, vendor invoice PDFs and duties reports are pulled and parsed. The billing weights, which the API does not expose, are rebuilt from raw shipment rows.
3. **Book.** Six ledgers, fed by two country pipelines, are written to the company's Google Sheet with live formulas and exact formatting, so people can still read it and edit it by hand.
4. **Verify.** An independent pass re-reads what was written and diffs it against the source files. A mismatch stops the flight.
5. **Bill.** Client invoices are created and e-mailed from QuickBooks Online, and vendor bills are booked there. A flight that fails any of four gates is held and nothing goes out.

A run reports by e-mail, and the subject line is the result: `[ok]`, `[CHECK: n items]` or `[N PROBLEMS]`.

## Four engineering problems

The full write-ups are in [docs/engineering-highlights.md](docs/engineering-highlights.md).

**1. The stored weights were wrong, and the right ones could be recovered.** Freight is billed by
weight, and the read endpoints of the logistics platform's API did not return one. The totals that
platform did store were impossible: the worked example below shows 22 full-box equivalents stored as
5,285 lb. Suppliers typed each line's total into a field the logistics platform treats as per-unit,
and the platform multiplied it by the case count. I compared every field its web interface exposes
against invoices already billed by hand, and found that the per-unit field still held exactly what
the supplier typed. Summing that field, and ignoring the stored total, gives the gross weight that
was billed. The rule reproduces the hand-billed weight to the kilogram on all 470 shipments of the
three flights it was checked against.
[Write-up](docs/engineering-highlights.md#1-the-stored-weights-were-wrong-and-the-right-ones-could-be-recovered),
[sample](samples/weight_reconstruction.py).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/weights-dark.svg">
  <img alt="Worked example and validation. Left: one fictional shipment, 22 full-box equivalents packed in 30 cases on four lines, with the weight the supplier typed, the case count and the dimensional weight of each line. Multiplying each typed value by its case count and summing gives 2,397 kg, which is the 5,285 lb the logistics platform stored. Summing the typed values gives the reconstructed gross, 212 kg. Summing the dimensional values gives the chargeable weight, 235 kg. Right: the real validation. Flight A 166 of 166 shipments exact, Flight B 102 of 102, Flight C 202 of 202, total 470 of 470, from a one-time check." src="docs/img/weights-light.svg" width="880">
</picture>

**2. Parsers that prove instead of guess.** Vendor invoices arrive as PDFs whose layout drifts, and a
parser that does its best will sooner or later book a wrong number. Mine emits a record only when the
record proves itself: the fee lines sum to the invoice total, the memo's piece count agrees with the
charge line, and the printed total agrees too. Anything else is skipped with a stated reason.
[Write-up](docs/engineering-highlights.md#2-parsers-that-prove-instead-of-guess),
[sample](samples/proving_parser.py).

**3. Machine gates in place of human approval.** Nobody approves an invoice, so four conditions do.
All four pass and the invoice is created and e-mailed. Any one fails and the flight is held, the
report says why, and the next cycle tries again.
[Write-up](docs/engineering-highlights.md#3-machine-gates-in-place-of-human-approval),
[sample](samples/verification_gate.py).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/gates-dark.svg">
  <img alt="One flight meets four gates in order. Gate 1: its rows re-verify against source. Gate 2: every client and product resolved. Gate 3: the pre-send audit is clean. Gate 4: a customer e-mail is on file. If all four pass, the invoice is created and e-mailed. If any one fails, the flight is held, nothing is sent, and it is retried next cycle. Below, the real output of samples/verification_gate.py on fictional flights: flight 000-0000-0001 invoiced and sent, flight 000-0000-0002 held for no customer e-mail on file (gate 4), flight 000-0000-0003 held because verification failed, row 12: boxes 5 vs source 6 (gate 1)." src="docs/img/gates-light.svg" width="880">
</picture>

**4. A deterministic core, with AI kept at the edge.** What runs unattended has to be boring. The
cycle is one script. Every step is a subprocess with captured output and a bounded timeout, and every
oddity becomes a typed anomaly in a per-run JSON report. The only model call inside the cycle reads
scanned air waybills, and its reading is cross-checked against the manifest. AI agents never run the
pipeline. When it flags something, a person hands an agent the report.
[Write-up](docs/engineering-highlights.md#4-a-deterministic-core-with-ai-kept-at-the-edge),
[sample](samples/anomaly_cycle.py).

## Run the samples

The samples are small, dependency-free versions of the patterns above. Python 3.13, nothing to install.

```text
$ python samples/weight_reconstruction.py
logistics platform stored total: 5,285 lb  (corrupted)
reconstructed: gross 212 kg / chargeable 235 kg
sub-full-box sampler: gross 48 kg / chargeable 14 kg

$ python samples/proving_parser.py
PROVEN F-1001: pieces 1, total 120.00 = FUMIGATION 80.00 + HANDLING 40.00
SKIPPED: fee lines sum 125.00 != total 120.00

$ python samples/verification_gate.py
000-0000-0001: invoiced + sent
HELD 000-0000-0002: no customer e-mail on file
HELD 000-0000-0003: verification failed: row 12: boxes 5 vs source 6
actually sent: ['000-0000-0001']

$ python samples/idempotent_writer.py
B-2001: created ($512.25)
B-2001: already done (skipped)
B-2001: adopted existing (matches)

$ python samples/anomaly_cycle.py
cycle [CHECK: 1 items] -> samples/reports/cycle_20261203_0217.json
```

That is what they printed on 3 Dec 2026. Only the timestamp in the last file name changes from run to
run. CI runs these same five files on every push, and each one asserts its own outcome, so a sample
whose outcome changes fails the build.

## How it is built

| Layer | What it is |
|---|---|
| Language | Python 3.13 |
| Sources | A logistics platform, through its REST API and its authenticated web interface. Gmail API. |
| Books | Google Sheets API: six ledgers with live formulas |
| Accounting | QuickBooks Online API |
| Schedule | Windows Task Scheduler on a cloud VPS that I provisioned and administer. The first generation ran on n8n in Docker. |
| Quality | pytest, ruff, a pre-push hook, GitHub Actions |
| Releases | By hand since late November 2026: a fast-forward-only update, then the full test suite on the server before the next cycle uses it. |
| Reports | E-mail, tiered by subject line |

[ARCHITECTURE.md](ARCHITECTURE.md) covers the scheduler and worker split, the trust model, idempotent
writers ([sample](samples/idempotent_writer.py)) and releases. [docs/capabilities.md](docs/capabilities.md)
lists everything the system does.

## What this repository is not

- **Not the production code.** That repository is private because it holds real client and pricing data.
  I can walk through the real system in an interview.
- **Not a way to reproduce the numbers at the top.** They were measured on the private system. The badge
  on this page covers the five samples only. Of the 1,260 tests, the 5 that CI skips need real client
  files or a PDF library the CI image does not carry.

## Who built it, and how

I work at WWCARGO as a software engineer while I study at UCF. Before this system, every flight was
billed by hand: manifests and vendor invoices were read out of e-mail, typed into the spreadsheet, and
keyed into QuickBooks one at a time. That took hours every day.

I build with an AI pair-programmer, Claude Code. The architecture, the trade-offs and the rules the
system enforces are mine, and I run it in production. Ask me why any part is built the way it is.
