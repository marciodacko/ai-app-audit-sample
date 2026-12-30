import secrets
import time

import pytest

OPEN = "Open: needs a change to the sign-up flow. See F-13 in the report."


@pytest.mark.finding("F-13")
@pytest.mark.xfail(strict=True, reason=OPEN)
def test_confirmation_link_does_not_hand_the_account_to_a_stranger(target):
    """Opening a confirmation link must not hand the account to whoever typed the address into the sign-up form."""
    email = f"invited.groomer.{target.tag()}@visitor.example"
    strangers_password = "Stranger-7" + secrets.token_hex(6)

    first = target.sign_up(
        email,
        strangers_password,
        "Not The Owner",
        note="Step 1: a stranger signs up with someone else's address and a password of their own choice",
    )
    address_was_checked = first.status_code == 200 and not first.json().get("access_token")
    if address_was_checked:
        target.confirm_from_mailbox(email)
        target.observe(
            "Step 2: the address's real owner, who never signed up, opens the link in the e-mail that sign-up sent",
            {"email_confirmed": True},
            actor="the real owner of the mailbox",
            method="MAIL",
        )

    stranger = target.try_login(email, strangers_password, note="The stranger signs in with the password from step 1")
    if address_was_checked:
        problem = f"One click by the real owner confirmed the account, and the stranger's password opens it (HTTP {stranger.status_code})"
    else:
        problem = f"The address was never checked: the stranger owns an account under someone else's e-mail address (HTTP {stranger.status_code})"
    assert stranger.status_code != 200, problem


@pytest.mark.finding("F-13")
@pytest.mark.xfail(strict=True, reason=OPEN)
def test_password_chosen_by_a_stranger_does_not_survive_confirmation(target):
    """Once someone proves they own a mailbox, nobody else must be able to sign in to that account."""
    email = f"future.customer.{target.tag()}@visitor.example"
    strangers_password = "Stranger-7" + secrets.token_hex(6)
    owners_password = "Owner-7" + secrets.token_hex(6)

    first = target.sign_up(
        email,
        strangers_password,
        "Not The Owner",
        note="Step 1: a stranger signs up with someone else's address and a password of their own choice",
    )
    address_was_checked = first.status_code == 200 and not first.json().get("access_token")
    if address_was_checked:
        time.sleep(1.2)  # the local auth server sends one e-mail per second to the same address

    second = target.sign_up(
        email,
        owners_password,
        "The Real Owner",
        note="Step 2: later the real owner signs up with the same address and a password of their own",
    )
    if address_was_checked:
        target.confirm_from_mailbox(email)
        target.observe(
            "Step 3: the real owner opens the confirmation link that arrived in the mailbox",
            {"email_confirmed": True},
            actor="the real owner of the mailbox",
            method="MAIL",
        )

    stranger = target.try_login(email, strangers_password, note="The stranger signs in with the password from step 1")
    owner = target.try_login(email, owners_password, note="The real owner signs in with their own password")

    if address_was_checked:
        problem = (
            f"After the real owner confirmed the address, the stranger's password works (HTTP {stranger.status_code}) "
            f"and the owner's own password does not (HTTP {owner.status_code})"
        )
    else:
        problem = (
            "The address was never checked: the stranger owns the account "
            f"(HTTP {stranger.status_code}), and the real owner can neither sign up (HTTP {second.status_code}) "
            f"nor sign in (HTTP {owner.status_code})"
        )
    assert stranger.status_code != 200, problem
