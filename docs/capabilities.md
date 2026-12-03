# Capabilities

Everything the system does, as a list. Identifiers and figures are generalized, and the production
repository is private.

## Ingestion

- **Flight detection.** A new flight is picked up at the next scheduled cycle from the logistics
  platform's API. A separate flight list and the ground handler's invoices are the second and third
  sources, so one feed going quiet does not hide a flight.
- **Manifest reconstruction** from the logistics platform's web interface, including the per-line
  [weight reconstruction](engineering-highlights.md#1-the-stored-weights-were-wrong-and-the-right-ones-could-be-recovered)
  that recovers the billing weights from the raw shipment rows.
- **E-mail ingestion.** The right attachments (shipment relations, duties reports, vendor invoice PDFs,
  phytosanitary certificates) are pulled out of the inbox by flight, into a working folder.
- **PDF parsing** for every vendor-invoice variety, under the
  [prove-or-skip rule](engineering-highlights.md#2-parsers-that-prove-instead-of-guess).
- **Document reading by a vision model.** An air waybill image is read to extract chargeable weight and
  rate, then cross-checked against the manifest before anything is trusted. This is the only model call
  inside the cycle.

## Bookkeeping: the six ledgers

Each is written with live spreadsheet formulas and exact formatting, so the sheet stays readable and
hand-editable.

| Ledger | What it holds |
|--------|---------------|
| Flight summary | Per-flight totals, cost and margin, the summary row every other tab references |
| Customer freight | One billable row per client and box marking (marcación), the numbers customers are charged on |
| Duties | Per-farm declared value and duty (variety-aware rates), grouped by client with live total blocks |
| Vendor billing | Per-flight cost blocks that become the vendor bills, with approval stamps |
| Pallets | One row per pallet charge, deduped against what is already billed |
| Miscellaneous | The odd charges (destruction, fumigation) parsed from vendor PDFs |

Two country pipelines feed these ledgers: an origin-A flow and an origin-B flow with different tariffs,
client-resolution rules and layout conventions.

## Billing

- **Client invoices** created in QuickBooks Online and e-mailed from it (freight, duties, pallets),
  each behind the four [verification gates](engineering-highlights.md#3-machine-gates-in-place-of-human-approval).
- **Vendor bills** booked for the freight company's own costs, with approval stamps that match the
  hand-drawn originals so a person can pay down the list.
- **Timeout-safe sending.** A create that times out but landed server-side is detected and adopted, not
  duplicated. Send status is queried again before any retry, so a retry does not send an invoice twice.
- **Rate corrections.** A bulk tool re-rates a range of already-issued bills when a tariff changes,
  marks them corrected, and refuses to touch a bill that has already been paid.

## Analysis

- **Tariff-refund workbook.** Reconstructs a six-figure customs-refund claim from months of duties
  history, classifying each line by the rate actually charged and computing the refundable portion
  per client.

## Operations

- **Scheduler.** The cloud VPS's task scheduler fires the cycle twice a day. All logic lives in the
  Python it invokes. The first-generation n8n setup, and why it was retired, is in
  [ARCHITECTURE.md](../ARCHITECTURE.md).
- **One cycle script.** One entry point drives the whole pipeline, so a person running it by hand gets
  the same behavior as the scheduled run.
- **Tiered e-mail reports.** A run reports `[ok]`, `[CHECK: n items]` or `[N PROBLEMS]` in its subject
  line. The subject line says whether anyone needs to open it.
- **Plain deployment.** The stack is Python plus two scheduled tasks. Releases reach the server by hand
  as a fast-forward-only update, and the full test suite runs on the server before the next cycle uses
  the new code.

## Quality and safety

- **Automated tests** run before every push and again in CI. The counts and their date are in the
  [README](../README.md).
- **Idempotent writers.** Every writer dedupes against live state, so the schedule can re-run freely
  and a crash in the middle of a batch loses nothing. The patterns are in
  [ARCHITECTURE.md](../ARCHITECTURE.md#idempotency).
- **Verify before money.** Every write is diffed against its source before any billing action.
- **Secrets stay out of version control.** Enforced and audited against the full history. Credentials
  live only on the machines that run the pipeline.
