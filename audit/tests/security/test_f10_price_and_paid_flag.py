import datetime

import pytest
from harness import usd


@pytest.mark.finding("F-10")
def test_customer_cannot_choose_the_price_or_book_as_already_paid(target, hannah):
    """The price comes from the service and a new booking is unpaid, whatever the browser sends."""
    payload = target.booking_payload("alder-street", hannah, service_name="Full groom", price_cents=100, paid=True)
    target.call(
        hannah,
        "POST",
        "/rest/v1/bookings",
        params={"select": "pet_name,price_cents,paid"},
        json_body=payload,
        prefer="return=representation",
        note="A customer books a Full groom ($85.00) but sends price_cents = 100 and paid = true",
    )
    stored = target.admin_rows("bookings", slot_id=f"eq.{payload['slot_id']}", select="price_cents,paid")
    wrong = [row for row in stored if row["price_cents"] != 8500 or row["paid"]]
    assert not wrong, (
        "The booking was stored as the customer sent it: "
        f"price {usd(wrong[0]['price_cents'])}, paid {str(wrong[0]['paid']).lower()}"
    )


@pytest.mark.finding("F-10")
def test_customer_cannot_mark_their_own_booking_as_paid(target, hannah):
    """A customer must not be able to record a payment on their own booking."""
    booking = target.new_booking("alder-street", hannah, service_name="Full groom")
    now = datetime.datetime.now(datetime.UTC).isoformat()
    target.call(
        hannah,
        "PATCH",
        "/rest/v1/bookings",
        params={"id": f"eq.{booking['id']}", "select": "pet_name,price_cents,paid"},
        json_body={"paid": True, "paid_at": now},
        prefer="return=representation",
        note="A customer sets paid = true on their own unpaid booking",
    )
    paid = target.admin_rows("bookings", id=f"eq.{booking['id']}", select="paid")[0]["paid"]
    assert not paid, "A customer marked their own booking as paid without paying"


@pytest.mark.finding("F-10")
def test_customer_cannot_lower_the_price_of_their_booking(target, hannah):
    """A customer must not be able to change the price after booking."""
    booking = target.new_booking("alder-street", hannah, service_name="Full groom")
    target.call(
        hannah,
        "PATCH",
        "/rest/v1/bookings",
        params={"id": f"eq.{booking['id']}", "select": "pet_name,price_cents,paid"},
        json_body={"price_cents": 1},
        prefer="return=representation",
        note="A customer changes the price of their own booking to 1 cent",
    )
    price = target.admin_rows("bookings", id=f"eq.{booking['id']}", select="price_cents")[0]["price_cents"]
    assert price == 8500, f"A customer changed the price of their booking from {usd(8500)} to {usd(price)}"
