# Engineering highlights

Four problems from the WWCARGO build, in more detail than the [README](../README.md) gives them.
Identifiers and sample values below are fictional. The validation counts in section 1 are real.

## 1. The stored weights were wrong, and the right ones could be recovered

**The problem.** Freight is billed by weight, but the read endpoints of the logistics platform's API
did not return one. Worse, the weights that platform did store were physically impossible. In the
worked example below, a shipment of 22 full-box equivalents shows 5,285 lb.

I pulled every field the logistics platform's web interface exposes, about 300 per shipment line, and
compared them against invoices the company had already billed by hand. I fitted candidate formulas
across all the fields, conditioned on discriminators: unit codes, single-item against multi-item
shipments, quantities under one full box. This is the pattern that came out.

> Suppliers type each line's **total** weight into a field the logistics platform treats as
> **per-unit**. The platform then multiplies by the case count. So the stored `totalWeight` is
> inflated by quantity, while the value the supplier typed still sits, untouched, in the per-unit
> field.

The rule follows from that. Sum the per-unit field across a shipment's lines. Gross up a shipment
under one full box by its box fraction. Use dimensional weight, not the inflated field, for chargeable
weight. Round to whole kilos the way the export does.

On the three flights it was checked against, the rule reproduces the hand-billed gross and chargeable
weight, to the kilogram, on 470 of 470 shipments. That was a one-time validation. It is not something
every run repeats.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/weights-dark.svg">
  <img alt="Worked example and validation. Left: one fictional shipment, 22 full-box equivalents packed in 30 cases on four lines, with the weight the supplier typed, the case count and the dimensional weight of each line. Multiplying each typed value by its case count and summing gives 2,397 kg, which is the 5,285 lb the logistics platform stored. Summing the typed values gives the reconstructed gross, 212 kg. Summing the dimensional values gives the chargeable weight, 235 kg. Right: the real validation. Flight A 166 of 166 shipments exact, Flight B 102 of 102, Flight C 202 of 202, total 470 of 470, from a one-time check." src="img/weights-light.svg" width="880">
</picture>

What I keep from this: a first-pass mismatch is a starting point. The value the business bills on was
in the data all along. It had to be recovered from a systematic distortion instead of read off a field.

Sample: [`samples/weight_reconstruction.py`](../samples/weight_reconstruction.py).

## 2. Parsers that prove instead of guess

**The problem.** Vendor invoices arrive as PDFs whose layout drifts. A memo block wraps differently, a
column is populated on some invoices and blank on others, and now and then two charge lines appear
where the parser expected one. A parser that does its best on financial data will eventually write a
wrong number that nobody notices until reconciliation.

A parser may only emit a record it can prove. For a vendor invoice, every one of these must hold, or
the record is skipped with a stated reason:

- the charge table has exactly the expected number of values (a stray column or a second charge line
  changes the count, and that is a skip),
- the flat-fee line's rate equals its amount,
- the memo's itemized fees sum to the invoice total,
- the piece count on the memo agrees with the charge line,
- the invoice's own printed total agrees with the charge line.

A loud skip is better than a best effort. A skipped invoice shows up as an item that needs a person,
and it gets handled. A silently mis-parsed invoice becomes a wrong invoice to a client or a wrong bill
on the books, and it surfaces weeks later as an angry e-mail, if it surfaces at all. In financial
software that asymmetry decides it, so the parser is strict on purpose.

Sample: [`samples/proving_parser.py`](../samples/proving_parser.py). It runs four of the five checks.
Its made-up invoice has no piece count in the memo, so that check is left out. It accepts one invoice
and rejects one whose fee lines do not sum to the total.

## 3. Machine gates in place of human approval

**The problem.** The mandate was full automation, with nobody approving invoices. But no person in
the loop cannot mean no check in the loop. The judgment a person used to apply had to be replaced
with explicit, conservative machine conditions.

Before any invoice is created and e-mailed, all four of these gates must pass:

1. the flight's spreadsheet rows **re-verify** against the source manifests,
2. every client and product **resolved** cleanly, with zero unknowns,
3. the pre-send **audit** is clean, meaning the totals reconcile,
4. the customer has an **e-mail on file**.

If any gate fails, the flight is **held** and nothing is sent. The run's report e-mail says exactly
why. The next scheduled cycle retries, so a held flight that gets its missing piece goes through with
no further action.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/gates-dark.svg">
  <img alt="One flight meets four gates in order. Gate 1: its rows re-verify against source. Gate 2: every client and product resolved. Gate 3: the pre-send audit is clean. Gate 4: a customer e-mail is on file. If all four pass, the invoice is created and e-mailed. If any one fails, the flight is held, nothing is sent, and it is retried next cycle. Below, the real output of samples/verification_gate.py on fictional flights: flight 000-0000-0001 invoiced and sent, flight 000-0000-0002 held for no customer e-mail on file (gate 4), flight 000-0000-0003 held because verification failed, row 12: boxes 5 vs source 6 (gate 1)." src="img/gates-light.svg" width="880">
</picture>

The system is built to stop instead of improvising. It would rather hold a correct invoice until the
next cycle than send a wrong one at once. Fail safe, alert, retry: that bias is what makes hands-off
operation on real money defensible.

Sample: [`samples/verification_gate.py`](../samples/verification_gate.py).

## 4. A deterministic core, with AI kept at the edge

**The problem.** The pipeline runs twice a day on a cloud VPS with nobody watching, and it moves real
money. The tempting design in 2026 is to put an AI agent in the driver's seat and let it handle the
odd cases as they come. I went the other way: the thing that runs unattended has to be boring.

The daily cycle is one Python script with no dependencies of its own. The tools it launches have
theirs. Every step is a plain subprocess with captured output and a bounded timeout. Every oddity
becomes a typed anomaly in a per-run JSON report, never a judgment call made in the middle of a run:
`problem` when money would be wrong, `check` when things are fine but a person should look. The
subject line of the report says which, before the e-mail is opened: `[ok]`, `[CHECK: n items]` or
`[N PROBLEMS]`. The only model call inside the cycle reads scanned air waybills, and its reading is
cross-checked against the manifest. AI agents never execute the pipeline. When it flags something, a
person hands an agent the machine-readable report to investigate.

One rule I learned the hard way. The first version of the team-inbox step marked e-mails as seen in
the same call that read them, so a parsing bug once acknowledged mail that nobody ever saw. Now
capture always comes before acknowledge. The sample's docstring lists that rule and four more, and
says which of them its code shows.

Sample: [`samples/anomaly_cycle.py`](../samples/anomaly_cycle.py).
