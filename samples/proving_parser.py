"""
Proving parser: a financial parser that emits a record only if it can prove
the record reconciles with its own totals. Otherwise it skips the record with
a stated reason. It never guesses.

A runnable illustration of the pattern in docs/engineering-highlights.md,
section 2. All data is fictional. The parser returns (record, None) or
(None, reason): exactly one of the two is None, so a caller can log every
skip.
"""

import re
from typing import TypedDict

TOLERANCE = 0.02        # cents of float noise


class ParsedInvoice(TypedDict):
    """A proven record: every field below reconciled against the others."""
    invoice: str
    pieces: int
    total: float
    fees: list[tuple[str, float]]


def _money(text: str) -> float | None:
    try:
        return float(text.replace("$", "").replace(",", "").strip())
    except ValueError:
        return None


def parse_service_invoice(
        text: str) -> tuple[ParsedInvoice, None] | tuple[None, str]:
    """A single flat-fee service invoice (a fumigation or handling fee).

    Proven or skipped. The guards are four of the five listed in
    docs/engineering-highlights.md, section 2: the charge table has exactly
    four values, the flat fee's rate equals its amount, the memo's fee lines
    sum to the total, and the printed total agrees with the charge line. The
    fifth, the memo's piece count, is left out: the made-up invoice below has
    no piece count in its memo. The guards are strict because production PDFs
    drift in layout.
    """
    lines = [ln.strip() for ln in text.splitlines()]

    def after(label: str) -> str:
        for i, ln in enumerate(lines):
            if ln == label and i + 1 < len(lines):
                return lines[i + 1]
        return ""

    invoice = after("Invoice #")
    if not invoice:
        return None, "no invoice number"

    # The charge table prints as bare values under six column headers
    # (Description / Pieces / Kilo / Full Boxes / Rate / Amount). Description
    # is non-numeric and Kilo prints blank on this layout, so a well-formed
    # single-charge invoice yields exactly four numeric values:
    #   <pieces> <full boxes> <rate> <amount>
    try:
        start = lines.index("Amount")
    except ValueError:
        return None, "no charge table"

    nums, i = [], start + 1
    while i < len(lines) and not lines[i].startswith("CLIENT"):
        if re.fullmatch(r"[\d,]+(\.\d+)?", lines[i]):
            nums.append(_money(lines[i]))
        i += 1

    # Exactly four values. A populated optional column or a second charge
    # line shifts the positions, and without this guard a wrong number would
    # be written with no warning.
    if len(nums) != 4:
        return None, f"charge table has {len(nums)} values, expected 4: {nums}"

    pieces, _boxes, rate, amount = nums
    if rate != amount:
        return None, (f"rate {rate} != amount {amount}: not the single "
                      "flat-fee layout this parser knows")
    if pieces != int(pieces):
        return None, f"piece count {pieces} is not whole"

    # The memo must prove the header: its itemized fees must sum to the total.
    fees = []
    for ln in lines[i:]:
        m = re.match(r"^(.+?)\s+\$([\d,]+\.?\d*)$", ln)
        if m:
            fees.append((m.group(1).strip(), _money(m.group(2))))
    fee_sum = sum(f for _name, f in fees)
    if abs(fee_sum - amount) > TOLERANCE:
        return None, f"fee lines sum {fee_sum:.2f} != total {amount:.2f}"

    # The invoice's own printed total must agree with the charge line too.
    # This catches a second charge line that the collection window above
    # would have flattened.
    printed = [_money(ln) for ln in lines
               if re.fullmatch(r"\$[\d,]+\.\d{2}", ln)]
    if not printed or abs(printed[0] - amount) > TOLERANCE:
        got = f"{printed[0]:.2f}" if printed else "none"
        return None, f"printed total ({got}) != charge line {amount:.2f}"

    return {"invoice": invoice, "pieces": int(pieces), "total": amount,
            "fees": fees}, None


def _show(record: ParsedInvoice | None, reason: str | None) -> str:
    """One readable line per parsed invoice, for the demo below."""
    if record is None:
        return f"SKIPPED: {reason}"
    fees = " + ".join(f"{name} {fee:.2f}" for name, fee in record["fees"])
    return (f"PROVEN {record['invoice']}: pieces {record['pieces']}, "
            f"total {record['total']:.2f} = {fees}")


if __name__ == "__main__":
    good = (
        "Invoice #\nF-1001\nDescription\nPieces\nKilo\nFull Boxes\nRate\n"
        "Amount\nFumigation Fee\n1\n0.25\n120.00\n120.00\n"
        "CLIENT NORTHSTAR FLORAL\nFUMIGATION $80.00\nHANDLING $40.00\n"
        "$120.00\n$120.00\n$0.00\n"
    )
    record, reason = parse_service_invoice(good)
    print(_show(record, reason))
    assert reason is None
    assert record["total"] == 120.0 and record["pieces"] == 1

    tampered = good.replace("HANDLING $40.00", "HANDLING $45.00")
    record, reason = parse_service_invoice(tampered)
    print(_show(record, reason))
    assert record is None and reason.startswith("fee lines sum")
