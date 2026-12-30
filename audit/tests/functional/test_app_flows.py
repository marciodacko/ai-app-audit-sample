"""The requests behind what real users do in the app. They must pass before and after the fixes."""

import secrets

import pytest
from harness import png_bytes


@pytest.mark.functional
def test_visitor_can_browse_salons_services_and_free_times(target, salon_a):
    """Without signing in, a visitor sees salons, services and how many spots each time slot has left."""
    salons = target.rows(target.anon, "salons", select="name,slug,city")
    services = target.rows(target.anon, "services", salon_id=f"eq.{salon_a['id']}", active="eq.true", select="name,price_cents")
    times = target.rows(target.anon, "slot_availability", salon_id=f"eq.{salon_a['id']}", select="slot_id,starts_at,capacity,spots_left")
    assert len(salons) == 2 and len(services) == 3
    assert times and all(row["spots_left"] <= row["capacity"] for row in times)
    assert any(row["spots_left"] > 0 for row in times)


@pytest.mark.functional
def test_customer_can_book_see_and_cancel(target):
    """A new customer signs up, books, sees the booking and cancels it."""
    customer = target.register_visitor("casey")
    payload = target.booking_payload("alder-street", customer, service_name="Bath & brush", pet_name="Waffles")
    created = target.call(customer, "POST", "/rest/v1/bookings", json_body=payload, prefer="return=representation")
    assert created.status_code == 201, created.text
    mine = target.rows(customer, "bookings", select="id,pet_name,price_cents,status,paid")
    assert len(mine) == 1 and mine[0]["price_cents"] == 4500 and mine[0]["paid"] is False
    cancelled = target.call(
        customer,
        "PATCH",
        "/rest/v1/bookings",
        params={"id": f"eq.{mine[0]['id']}"},
        json_body={"status": "cancelled"},
        prefer="return=representation",
    )
    assert cancelled.status_code == 200 and cancelled.json()[0]["status"] == "cancelled"


@pytest.mark.functional
def test_customer_can_edit_their_own_profile(target):
    """A customer can change their name and phone number."""
    customer = target.register_visitor("riley")
    updated = target.call(
        customer,
        "PATCH",
        "/rest/v1/profiles",
        params={"id": f"eq.{customer.user_id}"},
        json_body={"full_name": "Riley Example", "phone": "+1 202 555 0155"},
        prefer="return=representation",
    )
    assert updated.status_code == 200 and updated.json()[0]["phone"] == "+1 202 555 0155"


@pytest.mark.functional
def test_groomer_works_with_the_bookings_of_their_own_salon(target, priya, hannah, salon_a):
    """A groomer sees their salon's bookings with customer contact details and records a payment."""
    booking = target.new_booking("alder-street", hannah, service_name="Full groom", pet_name="Biscuit")
    rows = target.rows(priya, "booking_details", salon_id=f"eq.{salon_a['id']}", select="id,customer_name,customer_phone,pet_name")
    assert any(row["id"] == booking["id"] and row["customer_name"] == "Hannah Brooks" for row in rows)
    paid = target.call(
        priya,
        "PATCH",
        "/rest/v1/bookings",
        params={"id": f"eq.{booking['id']}"},
        json_body={"paid": True, "paid_at": "2027-01-04T15:00:00+00:00"},
        prefer="return=representation",
    )
    assert paid.status_code == 200 and paid.json()[0]["paid"] is True
    done = target.call(
        priya,
        "PATCH",
        "/rest/v1/bookings",
        params={"id": f"eq.{booking['id']}"},
        json_body={"status": "completed"},
        prefer="return=representation",
    )
    assert done.status_code == 200 and done.json()[0]["status"] == "completed"


@pytest.mark.functional
def test_owner_exports_customers_and_manages_the_team(target, olivia, salon_a):
    """An owner exports their salon's customers, invites staff and adds a time slot."""
    export = target.call(olivia, "POST", "/rest/v1/rpc/export_salon_customers", json_body={"p_salon_id": salon_a["id"]})
    assert export.status_code == 200
    assert "hannah.brooks@example.com" in {row["email"] for row in export.json()}

    invited = f"casey.{target.tag()}@alder.example"
    invite = target.call(
        olivia,
        "POST",
        "/rest/v1/salon_staff",
        json_body={"salon_id": salon_a["id"], "email": invited, "title": "Bather"},
        prefer="return=representation",
    )
    assert invite.status_code == 201, invite.text
    team = target.rows(olivia, "salon_staff", salon_id=f"eq.{salon_a['id']}", select="email,user_id,title")
    assert invited in {row["email"] for row in team}
    target.admin_delete("salon_staff", email=f"eq.{invited}")

    slot = target.call(
        olivia,
        "POST",
        "/rest/v1/slots",
        json_body={"salon_id": salon_a["id"], "starts_at": "2027-03-01T16:00:00+00:00", "capacity": 3},
        prefer="return=representation",
    )
    assert slot.status_code == 201, slot.text
    target.admin_delete("slots", id=f"eq.{slot.json()[0]['id']}")


@pytest.mark.functional
def test_invited_groomer_joins_the_salon(target, olivia, salon_a):
    """The person who owns an invited e-mail address signs up and becomes staff of that salon."""
    invited = f"jordan.{target.tag()}@alder.example"
    password = "Groomer-7" + secrets.token_hex(6)
    invite = target.call(
        olivia,
        "POST",
        "/rest/v1/salon_staff",
        json_body={"salon_id": salon_a["id"], "email": invited, "title": "Groomer"},
        prefer="return=representation",
    )
    assert invite.status_code == 201, invite.text

    signup = target.sign_up(invited, password, "Jordan Example")
    assert signup.status_code == 200, signup.text
    if not signup.json().get("access_token"):
        target.confirm_from_mailbox(invited)  # the real owner of the address opens the confirmation e-mail
    groomer = target.login(invited, "newly invited groomer", password)

    membership = target.rows(groomer, "salon_staff", user_id=f"eq.{groomer.user_id}", select="salon_id,title")
    bookings = target.rows(groomer, "bookings", salon_id=f"eq.{salon_a['id']}", select="id")
    assert membership and membership[0]["salon_id"] == salon_a["id"]
    assert bookings


@pytest.mark.functional
def test_customer_uploads_a_pet_photo(target, hannah):
    """A customer uploads a photo to their own folder and it opens by its public link."""
    path = f"{hannah.user_id}/photo-{target.tag(4)}.png"
    upload = target.upload(hannah, path, png_bytes(), "image/png")
    assert upload.status_code == 200, upload.text
    served = target.public_file(path)
    assert served.status_code == 200 and served.content == png_bytes()
    target.call(target.service, "DELETE", f"/storage/v1/object/pet-photos/{path}")


@pytest.mark.functional
def test_genuine_payment_event_marks_the_booking_as_paid(target, hannah):
    """A correctly signed Stripe event for the right amount settles the booking, once."""
    booking = target.new_booking("alder-street", hannah, service_name="Full groom")
    event = target.stripe_event(booking["id"], 8500)
    first = target.post_webhook(event, secret=target.webhook_secret())
    assert first.status_code == 200, first.text
    row = target.admin_rows("bookings", id=f"eq.{booking['id']}", select="paid,payment_ref")[0]
    assert row["paid"] is True and row["payment_ref"] == event["data"]["object"]["id"]
    replay = target.post_webhook(event, secret=target.webhook_secret())
    assert replay.status_code == 200
    assert target.admin_rows("bookings", id=f"eq.{booking['id']}", select="paid")[0]["paid"] is True


@pytest.mark.functional
def test_waitlist_works_for_customers_and_the_salon_team(target, hannah, priya, salon_a):
    """A customer joins a waitlist and sees the entry, and the salon team sees it too."""
    slot = target.new_slot(salon_a["id"])
    joined = target.call(
        hannah,
        "POST",
        "/rest/v1/waitlist",
        json_body={
            "slot_id": slot["id"],
            "salon_id": salon_a["id"],
            "customer_id": hannah.user_id,
            "contact_name": "Hannah Brooks",
            "contact_phone": "+1 503 555 0131",
            "pet_name": "Biscuit",
        },
        prefer="return=representation",
    )
    assert joined.status_code == 201, joined.text
    mine = target.rows(hannah, "waitlist", slot_id=f"eq.{slot['id']}", select="id,pet_name")
    team = target.rows(priya, "waitlist", slot_id=f"eq.{slot['id']}", select="id,contact_phone")
    assert len(mine) == 1 and len(team) == 1
    target.admin_delete("waitlist", slot_id=f"eq.{slot['id']}")


@pytest.mark.functional
def test_admin_sees_all_accounts_and_bookings(target, admin, salon_a):
    """The platform admin sees every profile and the bookings of every salon, and can export a salon's customers."""
    profiles = target.rows(admin, "profiles", select="id,email,role")
    bookings = target.rows(admin, "bookings", select="salon_id")
    assert len(profiles) >= 13
    assert len({row["salon_id"] for row in bookings}) == 2
    export = target.call(admin, "POST", "/rest/v1/rpc/export_salon_customers", json_body={"p_salon_id": salon_a["id"]})
    assert export.status_code == 200 and export.json()
