"""
Weight reconstruction -- recovering billing weights the logistics API stored
in a systematically distorted form.

This is a faithful, runnable illustration of the production rule described in
docs/engineering-highlights.md #1. All data here is FICTIONAL.

The distortion: suppliers type each shipment line's TOTAL weight into a field
the platform treats as PER-UNIT, so the platform's stored total
(= unit_weight * cases, per line) is inflated by the case count. The value the
supplier actually entered survives, untouched, in `unit_weight`. The real
billing weight is therefore the SUM of `unit_weight` across a shipment's
lines -- grossed up for sub-full-box shipments, since those are billed as one
full equivalent box.

The rule below was validated against months of already-billed shipments as
ground truth: 470 of 470 exact, max residual 0.04 kg.
"""

from dataclasses import dataclass


LB_TO_KG = 0.453592


@dataclass
class Line:
    """One raw shipment line as the platform's web interface returns it."""
    unit_weight: float          # what the supplier typed -- the LINE total
    unit_dim_weight: float      # dimensional weight per the line
    unit_code: str              # 'kg' or 'lb'
    eq_boxes: float             # full-box equivalents for this line
    cases: int                  # physical case count -- the factor the
                                # platform wrongly multiplies unit_weight by


def _kg(value: float, unit_code: str) -> float:
    return value * LB_TO_KG if unit_code.lower() == "lb" else value


def reconstruct(lines: list[Line]) -> tuple[int, int]:
    """Return (gross_kg, chargeable_kg) for one shipment, rounded to whole
    kilos the way the company's export does (half-up).

    gross      = sum(unit_weight),  grossed up by 1/eq_boxes when the whole
                 shipment is under one full-box equivalent
    chargeable = sum(unit_dim_weight)   -- pure dimensional; may be BELOW
                 gross, so we deliberately do NOT take max(gross, chargeable)

    `cases` is deliberately absent from the rule: multiplying by it is
    exactly the corruption being undone.
    """
    gross = sum(_kg(ln.unit_weight, ln.unit_code) for ln in lines)
    chargeable = sum(_kg(ln.unit_dim_weight, ln.unit_code) for ln in lines)
    eq = sum(ln.eq_boxes for ln in lines)

    if 0 < eq < 1:                      # sub-full-box -> bill one full box
        gross /= eq

    return int(gross + 0.5), int(chargeable + 0.5)


# --------------------------------------------------------------------------- #
# A worked example: a 22-full-box-equivalent shipment packed across 30 cases.
# First the distortion is reproduced from the same rows the cure reads, so the
# nonsensical stored figure isn't taken on faith.
if __name__ == "__main__":
    shipment = [
        Line(unit_weight=48.92, unit_dim_weight=54.10, unit_code="kg",
             eq_boxes=6.5, cases=9),
        Line(unit_weight=16.31, unit_dim_weight=18.02, unit_code="kg",
             eq_boxes=2.0, cases=3),
        Line(unit_weight=122.31, unit_dim_weight=131.4, unit_code="kg",
             eq_boxes=11.5, cases=15),
        Line(unit_weight=24.46, unit_dim_weight=31.5, unit_code="kg",
             eq_boxes=2.0, cases=3),
    ]

    # What the platform stores: each line's total re-multiplied by its case
    # count. Physically impossible for 30 flower cases.
    stored_kg = sum(_kg(ln.unit_weight, ln.unit_code) * ln.cases
                    for ln in shipment)
    stored_lb = stored_kg / LB_TO_KG
    print(f"platform stored total: {stored_lb:,.0f} lb  (corrupted)")
    assert round(stored_lb) == 5285

    gross, chargeable = reconstruct(shipment)
    print(f"reconstructed: gross {gross} kg / chargeable {chargeable} kg")
    assert (gross, chargeable) == (212, 235)

    # The subtle branch: a quarter-box shipment bills as one full box, so the
    # supplier's 12.0 kg entry grosses up by 1/0.25.
    sampler = [Line(unit_weight=12.0, unit_dim_weight=13.9, unit_code="kg",
                    eq_boxes=0.25, cases=1)]
    gross2, chargeable2 = reconstruct(sampler)
    print(f"sub-full-box sampler: gross {gross2} kg / chargeable "
          f"{chargeable2} kg")
    assert (gross2, chargeable2) == (48, 14)
