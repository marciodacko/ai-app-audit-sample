import pytest
from harness import plural


@pytest.mark.finding("F-05")
def test_anonymous_cannot_read_booking_details(target):
    """The dashboard view with customer contact details must not be readable without signing in."""
    rows = target.rows(
        target.anon,
        "booking_details",
        select="customer_name,customer_email,customer_phone,pet_name,pet_notes",
        note="Not signed in: read the view the salon dashboard uses",
    )
    assert not rows, (
        f"An anonymous visitor read {plural(len(rows), 'booking')} with customer names, e-mail addresses, "
        "phone numbers and notes"
    )


@pytest.mark.finding("F-05")
def test_customer_sees_only_their_own_rows_in_booking_details(target, hannah):
    """Through the view, a customer may see their own bookings and nothing else."""
    rows = target.rows(
        hannah,
        "booking_details",
        select="customer_email,pet_name,salon_id",
        note="A customer reads the same view",
    )
    others = [row for row in rows if row["customer_email"] != hannah.email]
    assert not others, f"A customer read {plural(len(others), 'booking')} that belong to other customers"
