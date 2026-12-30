from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.mark.finding("F-12")
def test_slot_cannot_be_overbooked(target, hannah, daniel, mei, lucas, salon_a):
    """A time slot with capacity 2 must never hold more than 2 confirmed bookings."""
    slot = target.new_slot(salon_a["id"], capacity=2)
    customers = [hannah, daniel, mei, lucas]
    jobs = [
        (customer, target.booking_payload("alder-street", customer, service_name="Nail trim", slot=slot, pet_name=f"Pet {index}"))
        for index, customer in enumerate(customers * 2)
    ]

    def book(job):
        customer, payload = job
        return target.call(customer, "POST", "/rest/v1/bookings", json_body=payload, prefer="return=minimal").status_code

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        statuses = list(pool.map(book, jobs))

    active = target.admin_rows("bookings", slot_id=f"eq.{slot['id']}", status="eq.confirmed", select="id")
    answers = ", ".join(f"{count} × HTTP {status}" for status, count in sorted(Counter(statuses).items()))
    target.observe(
        "8 booking requests sent at the same moment by 4 customers, for one time slot with capacity 2",
        {"responses": answers, "capacity of the time slot": 2, "confirmed bookings in it afterward": len(active)},
    )
    assert len(active) <= 2, f"A time slot with capacity 2 ended up with {len(active)} confirmed bookings"


@pytest.mark.finding("F-12")
def test_server_refuses_bookings_the_form_would_never_send(target, hannah, salon_a, salon_b):
    """A booking must be for a time slot in the future and for a service of the same salon."""
    past_slot = target.new_slot(salon_a["id"], days_ahead=-2)
    past = target.booking_payload("alder-street", hannah, service_name="Nail trim", slot=past_slot)
    target.call(
        hannah,
        "POST",
        "/rest/v1/bookings",
        json_body=past,
        prefer="return=minimal",
        note="A customer books a time slot that started two days ago",
    )

    mixed = target.booking_payload("alder-street", hannah, service_name="Nail trim")
    mixed["service_id"] = target.service_of(salon_b["id"], "Puppy intro")["id"]
    target.call(
        hannah,
        "POST",
        "/rest/v1/bookings",
        json_body=mixed,
        prefer="return=minimal",
        note="A customer books a time slot at Salon A with a service that only Salon B offers",
    )

    in_the_past = target.admin_rows("bookings", slot_id=f"eq.{past_slot['id']}", select="id")
    two_salons = target.admin_rows("bookings", slot_id=f"eq.{mixed['slot_id']}", select="id")
    stored = len(in_the_past) + len(two_salons)
    assert stored == 0, (
        f"The server stored {stored} of 2 bookings the form would never send "
        f"(time slot in the past: {len(in_the_past)}, service of another salon: {len(two_salons)})"
    )
