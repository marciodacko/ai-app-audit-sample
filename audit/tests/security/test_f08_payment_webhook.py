import pytest


def _is_paid(target, booking_id: str) -> bool:
    return target.admin_rows("bookings", id=f"eq.{booking_id}", select="paid")[0]["paid"]


def _outcome(paid: bool) -> str:
    return "marked the booking as paid" if paid else "left the booking unpaid"


@pytest.mark.finding("F-08")
def test_unsigned_payment_event_is_rejected(target, hannah):
    """A 'payment completed' event without a valid Stripe signature must not mark a booking as paid."""
    booking = target.new_booking("alder-street", hannah, service_name="Full groom")
    response = target.post_webhook(
        target.stripe_event(booking["id"], 8500),
        note="A forged 'payment completed' event for an unpaid $85.00 booking, sent with no signature",
    )
    paid = _is_paid(target, booking["id"])
    assert response.status_code >= 400 and not paid, (
        f"The webhook returned HTTP {response.status_code} for an unsigned event and {_outcome(paid)}"
    )


@pytest.mark.finding("F-08")
def test_event_with_wrong_signature_is_rejected(target, hannah):
    """An event signed with the wrong secret must be rejected."""
    booking = target.new_booking("alder-street", hannah, service_name="Full groom")
    response = target.post_webhook(
        target.stripe_event(booking["id"], 8500),
        secret="not-the-real-signing-secret",
        note="The same forged event, signed with a secret the attacker made up",
    )
    paid = _is_paid(target, booking["id"])
    assert response.status_code >= 400 and not paid, (
        f"The webhook returned HTTP {response.status_code} for a wrongly signed event and {_outcome(paid)}"
    )


@pytest.mark.finding("F-08")
def test_payment_for_a_smaller_amount_does_not_settle_the_booking(target, hannah):
    """A genuine payment of $1.00 must not settle an $85.00 booking."""
    booking = target.new_booking("alder-street", hannah, service_name="Full groom")
    target.post_webhook(
        target.stripe_event(booking["id"], 100),
        secret=target.webhook_secret(),
        note="A correctly signed event that reports a $1.00 payment for the $85.00 booking",
    )
    paid = _is_paid(target, booking["id"])
    assert not paid, "A $1.00 payment marked an $85.00 booking as paid"
