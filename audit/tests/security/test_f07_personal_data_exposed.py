import pytest
from harness import plural


@pytest.mark.finding("F-07")
def test_anonymous_cannot_read_profiles(target):
    """Names, e-mail addresses and phone numbers of users must not be readable without signing in."""
    rows = target.rows(
        target.anon,
        "profiles",
        select="full_name,email,phone,role",
        note="Not signed in: read the profiles table",
    )
    assert not rows, (
        f"An anonymous visitor read {plural(len(rows), 'profile')} with name, e-mail address, phone number and role"
    )


@pytest.mark.finding("F-07")
def test_customer_cannot_read_other_peoples_profiles(target, hannah):
    """A customer may read their own profile, not everybody else's."""
    rows = target.rows(
        hannah,
        "profiles",
        select="id,full_name,email,phone",
        note="A customer reads the profiles table",
    )
    others = [row for row in rows if row["id"] != hannah.user_id]
    assert not others, f"A customer read the profiles of {plural(len(others), 'other person', 'other people')}"


@pytest.mark.finding("F-07")
def test_anonymous_cannot_read_staff_and_pending_invites(target):
    """Staff e-mail addresses and pending invitations must not be public."""
    rows = target.rows(
        target.anon,
        "salon_staff",
        select="email,title,user_id",
        note="Not signed in: read the staff table, which includes invitations nobody has accepted yet",
    )
    pending = [row for row in rows if row["user_id"] is None]
    assert not rows, (
        f"An anonymous visitor read {plural(len(rows), 'staff e-mail address', 'staff e-mail addresses')}, "
        f"{plural(len(pending), 'pending invitation')} among them"
    )
