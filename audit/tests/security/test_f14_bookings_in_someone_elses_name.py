import time

import pytest


def _in_days(days: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + days * 86400))


@pytest.mark.finding("F-14")
def test_new_account_cannot_open_a_salon_and_book_in_someone_elses_name(target, daniel):
    """A new account must not be able to list a salon of its own and put bookings into other people's accounts."""
    stranger = target.register_visitor("morgan", note="A stranger signs up through the public form")
    listing = target.call(
        stranger,
        "POST",
        "/rest/v1/salons",
        params={"select": "id,name,slug"},
        json_body={
            "owner_id": stranger.user_id,
            "name": "Alder Street Grooming",
            "slug": f"alder-street-{target.tag()}",
            "city": "Portland",
        },
        prefer="return=representation",
        note="Step 1: the new account lists a salon of its own, under the name of a real one",
    )
    salon_id = listing.json()[0]["id"] if listing.status_code == 201 else None

    seen = []
    if salon_id:
        service = target.call(
            stranger,
            "POST",
            "/rest/v1/services",
            params={"select": "id,name,payment_link"},
            json_body={
                "salon_id": salon_id,
                "name": "Full groom",
                "price_cents": 8500,
                "payment_link": "https://pay.example/not-the-salon",
            },
            prefer="return=representation",
            note="Step 2: it adds a service with a 'Pay online' link of its own choice",
        )
        slot = target.call(
            stranger,
            "POST",
            "/rest/v1/slots",
            json_body={"salon_id": salon_id, "starts_at": _in_days(9), "capacity": 2},
            prefer="return=representation",
        )
        if service.status_code == 201 and slot.status_code == 201:
            target.call(
                stranger,
                "POST",
                "/rest/v1/bookings",
                params={"select": "pet_name,customer_id"},
                json_body={
                    "salon_id": salon_id,
                    "slot_id": slot.json()[0]["id"],
                    "service_id": service.json()[0]["id"],
                    "customer_id": daniel.user_id,
                    "pet_name": "Rex",
                    "price_cents": 8500,
                },
                prefer="return=representation",
                note="Step 3: it creates a booking in the name of a customer who has never heard of it",
            )
            seen = target.rows(
                daniel,
                "bookings",
                salon_id=f"eq.{salon_id}",
                select="pet_name,salons(name),services(payment_link)",
                note="Step 4: that customer opens 'My bookings'",
            )
        for table, column in (("bookings", "salon_id"), ("slots", "salon_id"), ("services", "salon_id"), ("salons", "id")):
            target.admin_delete(table, **{column: f"eq.{salon_id}"})

    assert salon_id is None and not seen, (
        "A new account listed its own 'Alder Street Grooming'"
        + (" and put a booking with its own payment link into another customer's account" if seen else "")
    )


@pytest.mark.finding("F-14")
def test_salon_owner_cannot_book_in_the_name_of_someone_who_never_booked_there(target, olivia, sofia):
    """A booking is created by its customer: a salon cannot create one in a person's name to read that person's profile."""
    payload = target.booking_payload("alder-street", sofia, service_name="Nail trim", pet_name="Not Sofia's dog")
    target.call(
        olivia,
        "POST",
        "/rest/v1/bookings",
        params={"select": "pet_name,customer_id"},
        json_body=payload,
        prefer="return=representation",
        note="The owner of Salon A creates a booking in the name of a customer of Salon B",
    )
    profile = target.rows(
        olivia,
        "profiles",
        id=f"eq.{sofia.user_id}",
        select="full_name,email,phone",
        note="The same owner then asks for that customer's profile",
    )
    stored = target.admin_rows("bookings", slot_id=f"eq.{payload['slot_id']}", select="id")
    target.admin_delete("bookings", slot_id=f"eq.{payload['slot_id']}")
    assert not stored and not profile, (
        "A salon owner created a booking in the name of someone who never booked there"
        + (" and read that person's name, e-mail address and phone number" if profile else "")
    )
