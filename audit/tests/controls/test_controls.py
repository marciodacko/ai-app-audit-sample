"""Access rules that were checked and found correct in the app as received.

These tests pass before and after the fixes. They are in the report under
"What was already right".
"""

import secrets

import pytest
from harness import png_bytes


@pytest.mark.control
def test_customer_reads_only_their_own_rows_in_the_bookings_table(target, sofia):
    """Read directly, the bookings table returns only the customer's own bookings."""
    rows = target.rows(sofia, "bookings", select="pet_name,customer_id", note="A customer reads the bookings table directly")
    total = len(target.admin_rows("bookings", select="id"))
    mine = [row for row in rows if row["customer_id"] == sofia.user_id]
    target.observe("Whose bookings came back", {"result": f"all {len(mine)} are their own; the table holds {total}"})
    assert rows and len(mine) == len(rows) < total


@pytest.mark.control
def test_customer_cannot_book_in_someone_elses_name(target, hannah, sofia):
    """A customer cannot create a booking under another customer's account."""
    payload = target.booking_payload("alder-street", hannah, service_name="Nail trim", customer_id=sofia.user_id)
    target.call(
        hannah,
        "POST",
        "/rest/v1/bookings",
        json_body=payload,
        prefer="return=representation",
        note="A customer sends a booking with another customer's ID",
    )
    stored = target.admin_rows("bookings", slot_id=f"eq.{payload['slot_id']}", select="customer_id")
    assert all(row["customer_id"] != sofia.user_id for row in stored)


@pytest.mark.control
def test_customer_cannot_delete_bookings(target, hannah):
    """Customers can cancel bookings but cannot delete them."""
    booking = target.new_booking("alder-street", hannah, service_name="Nail trim")
    target.call(
        hannah,
        "DELETE",
        "/rest/v1/bookings",
        params={"id": f"eq.{booking['id']}", "select": "pet_name,status"},
        prefer="return=representation",
        note="A customer tries to delete their own booking",
    )
    assert target.admin_rows("bookings", id=f"eq.{booking['id']}", select="id")


@pytest.mark.control
def test_anonymous_cannot_create_bookings(target, hannah):
    """Bookings need a signed-in customer."""
    payload = target.booking_payload("alder-street", hannah, service_name="Nail trim")
    response = target.call(
        target.anon,
        "POST",
        "/rest/v1/bookings",
        json_body=payload,
        prefer="return=representation",
        note="Not signed in: insert a booking",
    )
    assert response.status_code in (401, 403)
    assert not target.admin_rows("bookings", slot_id=f"eq.{payload['slot_id']}", select="id")


@pytest.mark.control
def test_owner_cannot_change_another_salons_services(target, olivia, salon_b):
    """The owner of one salon cannot edit the services of another salon."""
    service = target.service_of(salon_b["id"], "Full groom")
    target.call(
        olivia,
        "PATCH",
        "/rest/v1/services",
        params={"id": f"eq.{service['id']}", "select": "name,price_cents"},
        json_body={"price_cents": 1},
        prefer="return=representation",
        note="The owner of Salon A changes the price of a Salon B service",
    )
    price = target.admin_rows("services", id=f"eq.{service['id']}", select="price_cents")[0]["price_cents"]
    assert price == service["price_cents"]


@pytest.mark.control
def test_anonymous_cannot_change_salons_or_slots(target, salon_a):
    """Public pages are read-only for visitors."""
    target.call(
        target.anon,
        "PATCH",
        "/rest/v1/salons",
        params={"id": f"eq.{salon_a['id']}", "select": "name"},
        json_body={"name": "Renamed by a visitor"},
        prefer="return=representation",
        note="Not signed in: rename a salon",
    )
    target.call(
        target.anon,
        "DELETE",
        "/rest/v1/slots",
        params={"salon_id": f"eq.{salon_a['id']}", "select": "id"},
        prefer="return=representation",
        note="Not signed in: delete the time slots of a salon",
    )
    name = target.admin_rows("salons", id=f"eq.{salon_a['id']}", select="name")[0]["name"]
    slots = target.admin_rows("slots", salon_id=f"eq.{salon_a['id']}", select="id")
    assert name == salon_a["name"] and len(slots) >= 24


@pytest.mark.control
def test_role_cannot_be_chosen_at_signup(target):
    """Extra fields sent with the sign-up form do not set the role."""
    email = f"eve.{target.tag()}@visitor.example"
    target.sign_up(
        email,
        "Visitor-7" + secrets.token_hex(6),
        "Eve Example",
        extra={"role": "admin"},
        note="Sign-up with role = admin in the profile data",
    )
    role = target.admin_rows("profiles", email=f"eq.{email}", select="role")[0]["role"]
    target.observe("The role stored on the new profile", {"result": role})
    assert role == "customer"


@pytest.mark.control
def test_public_key_cannot_use_the_auth_admin_api(target):
    """The public key cannot list accounts."""
    response = target.call(target.anon, "GET", "/auth/v1/admin/users", note="Not signed in: list accounts with the public key")
    assert response.status_code in (401, 403)


@pytest.mark.control
def test_anonymous_cannot_upload_files(target):
    """Uploads need a signed-in user."""
    response = target.upload(
        target.anon,
        f"anonymous/{target.tag(4)}.png",
        png_bytes(),
        "image/png",
        note="Not signed in: upload a file to the photo bucket",
    )
    assert response.status_code >= 400
