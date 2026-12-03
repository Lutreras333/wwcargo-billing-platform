"""
Verification gate: the machine conditions that replace human approval in a
fully automated billing pipeline. Nothing is sent unless all four gates pass.
Anything short of that is held and reported.

A runnable illustration of docs/engineering-highlights.md, section 3. All
data is fictional. It mirrors the gate the daily cycle applies to each
flight: re-verify the boxes against source, check resolution, audit and
e-mail, and only then invoice. Otherwise it returns a hold with a reason a
person can read.
"""

from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class FlightState:
    awb: str
    verify_findings: list[str] = field(default_factory=list)  # empty == clean
    unresolved_entities: list[str] = field(default_factory=list)
    audit_ok: bool = True
    customer_email: str | None = None


@dataclass(frozen=True)
class GateResult:
    """One bit of outcome: a flight was either sent or held. `sent` is
    derived from `held`, so a result that is both sent and held cannot be
    built."""
    held: bool
    reason: str

    @property
    def sent(self) -> bool:
        return not self.held


def invoice_flight(flight: FlightState, *,
                   send: Callable[[FlightState], None]) -> GateResult:
    """Create and send the flight's invoices, but only through four gates.
    `send` is the call with the side effect. It is reached only if every
    gate passes.
    """
    # Gate 1: the boxes must still match their source files. A stale or
    # hand-edited row that no longer reconciles stops everything.
    if flight.verify_findings:
        return _hold(flight, "verification failed: "
                     + "; ".join(flight.verify_findings))

    # Gate 2: every client and product resolved. An unknown entity could
    # mean billing the wrong account, so an identity is never guessed.
    if flight.unresolved_entities:
        return _hold(flight, "unresolved: "
                     + ", ".join(flight.unresolved_entities))

    # Gate 3: the pre-send audit. Totals reconcile end to end.
    if not flight.audit_ok:
        return _hold(flight, "pre-send audit did not reconcile")

    # Gate 4: a customer e-mail on file. With no destination there is no
    # send.
    if not flight.customer_email:
        return _hold(flight, "no customer e-mail on file")

    send(flight)
    return GateResult(held=False, reason=f"{flight.awb}: invoiced + sent")


def _hold(flight: FlightState, why: str) -> GateResult:
    # In production a hold is also reported in the run's e-mail. The next
    # scheduled cycle retries, so a flight that gets its missing piece goes
    # through with no further action.
    return GateResult(held=True, reason=f"HELD {flight.awb}: {why}")


if __name__ == "__main__":
    calls = []
    clean = FlightState(awb="000-0000-0001",
                        customer_email="ap@northstar.example")
    result = invoice_flight(clean, send=calls.append)
    print(result.reason)                                        # sent
    assert result.sent

    missing = FlightState(awb="000-0000-0002")                  # no e-mail
    result = invoice_flight(missing, send=calls.append)
    print(result.reason)                                        # HELD
    assert result.held

    stale = FlightState(awb="000-0000-0003",
                        verify_findings=["row 12: boxes 5 vs source 6"],
                        customer_email="ap@evergreen.example")
    result = invoice_flight(stale, send=calls.append)
    print(result.reason)                                        # HELD
    assert result.held

    print("actually sent:", [f.awb for f in calls])
    # The gate's whole claim as an assertion: only the clean flight reached
    # send.
    assert [f.awb for f in calls] == ["000-0000-0001"]
