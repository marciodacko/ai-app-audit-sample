import pytest
from harness import plural


@pytest.mark.finding("F-04")
def test_groomer_cannot_read_bookings_of_another_salon(target, priya, salon_b):
    """Staff of one salon must not see the bookings of another salon."""
    rows = target.rows(
        priya,
        "bookings",
        salon_id=f"eq.{salon_b['id']}",
        select="pet_name,pet_notes,status,paid",
        note="A groomer who works only at Salon A asks for the bookings of Salon B",
    )
    assert not rows, f"A groomer of Salon A read {plural(len(rows), 'booking')} of Salon B, including the notes"


@pytest.mark.finding("F-04")
def test_groomer_cannot_change_bookings_of_another_salon(target, priya, sofia):
    """Staff of one salon must not be able to change the bookings of another salon."""
    booking = target.new_booking("birch-lane", sofia, service_name="Bath & tidy")
    target.call(
        priya,
        "PATCH",
        "/rest/v1/bookings",
        params={"id": f"eq.{booking['id']}", "select": "pet_name,status"},
        json_body={"status": "cancelled"},
        prefer="return=representation",
        note="The same groomer cancels a booking that belongs to Salon B",
    )
    status = target.admin_rows("bookings", id=f"eq.{booking['id']}", select="status")[0]["status"]
    assert status == "confirmed", f"A groomer of Salon A changed a Salon B booking to '{status}'"
