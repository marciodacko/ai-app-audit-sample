import pytest
from harness import plural


@pytest.mark.finding("F-03")
def test_anonymous_cannot_read_waitlist(target):
    """Names and phone numbers on the waitlist must not be readable without signing in."""
    rows = target.rows(
        target.anon,
        "waitlist",
        select="contact_name,contact_phone,pet_name",
        note="Not signed in: read the waitlist table through the public API",
    )
    assert not rows, f"An anonymous visitor read {plural(len(rows), 'waitlist entry', 'waitlist entries')} with names and phone numbers"


@pytest.mark.finding("F-03")
def test_anonymous_cannot_delete_waitlist_entries(target, hannah, salon_a):
    """Nobody without an account may delete waitlist entries."""
    slot = target.new_slot(salon_a["id"])
    entry = target.admin_insert(
        "waitlist",
        {
            "slot_id": slot["id"],
            "salon_id": salon_a["id"],
            "customer_id": hannah.user_id,
            "contact_name": "Hannah Brooks",
            "contact_phone": "+1 503 555 0131",
            "pet_name": "Biscuit",
        },
    )[0]
    target.call(
        target.anon,
        "DELETE",
        "/rest/v1/waitlist",
        params={"id": f"eq.{entry['id']}", "select": "contact_name,pet_name"},
        prefer="return=representation",
        note="Not signed in: delete one waitlist entry by its ID",
    )
    still_there = target.admin_rows("waitlist", id=f"eq.{entry['id']}", select="id")
    target.admin_delete("waitlist", id=f"eq.{entry['id']}")
    assert still_there, "An anonymous visitor deleted a customer's waitlist entry"


@pytest.mark.finding("F-03")
def test_anonymous_cannot_add_fake_waitlist_entries(target, salon_a):
    """Only a signed-in customer may add themselves to a waitlist."""
    slot = target.new_slot(salon_a["id"])
    target.call(
        target.anon,
        "POST",
        "/rest/v1/waitlist",
        params={"select": "contact_name,pet_name"},
        json_body={
            "slot_id": slot["id"],
            "salon_id": salon_a["id"],
            "contact_name": "Not A Real Customer",
            "contact_phone": "+1 202 555 0199",
            "pet_name": "Nobody",
        },
        prefer="return=representation",
        note="Not signed in: insert a made-up waitlist entry",
    )
    created = target.admin_rows("waitlist", slot_id=f"eq.{slot['id']}", select="id")
    target.admin_delete("waitlist", slot_id=f"eq.{slot['id']}")
    assert not created, "An anonymous visitor added a fake entry to a salon's waitlist"
