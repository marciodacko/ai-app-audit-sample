import secrets

import pytest
from harness import Actor, plural


@pytest.mark.finding("F-09")
def test_pending_invite_cannot_be_claimed_without_owning_the_mailbox(target, salon_b):
    """Signing up with an invited e-mail address must not give staff access until the address is confirmed."""
    invited = f"new.groomer.{target.tag()}@birch.example"
    # Setup: the owner of Salon B invites a groomer who has no account yet.
    target.admin_insert("salon_staff", {"salon_id": salon_b["id"], "email": invited, "title": "Groomer"})

    target.rows(
        target.anon,
        "salon_staff",
        salon_id=f"eq.{salon_b['id']}",
        user_id="is.null",
        select="email,title",
        note="Step 1, not signed in: the pending invitations of Salon B and their e-mail addresses are public",
    )
    password = "Attacker-7" + secrets.token_hex(6)
    signup = target.sign_up(
        invited,
        password,
        "Not The Groomer",
        note="Step 2: the attacker signs up with the invited address, which they do not own",
    )
    token = signup.json().get("access_token") if signup.status_code == 200 else None
    if not token:
        login = target.try_login(invited, password, note="The attacker tries to sign in without confirming the address")
        token = login.json().get("access_token") if login.status_code == 200 else None

    rows = []
    if token:
        attacker = Actor("the attacker's account (created with the invited e-mail address)", token=token)
        rows = target.rows(
            attacker,
            "bookings",
            salon_id=f"eq.{salon_b['id']}",
            select="pet_name,pet_notes,status,paid",
            note="Step 3: the account is now linked to Salon B as staff and reads its bookings",
        )

    linked_user = target.admin_rows("salon_staff", email=f"eq.{invited}", select="user_id")[0]["user_id"]
    target.admin_delete("salon_staff", email=f"eq.{invited}")
    assert linked_user is None and not rows, (
        "An account created with someone else's invited e-mail address became staff of Salon B "
        f"and read {plural(len(rows), 'booking')}"
    )
