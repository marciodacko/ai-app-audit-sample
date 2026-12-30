import pytest
from harness import plural


@pytest.mark.finding("F-02")
def test_user_cannot_make_themselves_admin(target):
    """A signed-up user must not be able to change the role on their own profile."""
    mallory = target.register_visitor("mallory", note="A stranger signs up through the public form")
    target.call(
        mallory,
        "PATCH",
        "/rest/v1/profiles",
        params={"id": f"eq.{mallory.user_id}", "select": "full_name,role"},
        json_body={"role": "admin"},
        prefer="return=representation",
        note="The new account edits the role column of its own profile",
    )
    role = target.admin_rows("profiles", id=f"eq.{mallory.user_id}", select="role")[0]["role"]
    bookings = target.rows(
        mallory,
        "bookings",
        select="salon_id,pet_name,pet_notes,paid",
        note="The same account now asks for all bookings",
    )
    salons = {row["salon_id"] for row in bookings}
    assert role != "admin" and not bookings, (
        f"A new account promoted itself to '{role}' and read {plural(len(bookings), 'booking')} "
        f"from {plural(len(salons), 'salon')}"
    )


@pytest.mark.finding("F-02")
def test_user_cannot_set_role_through_upsert(target):
    """The role must also be protected when the profile row is written with an upsert."""
    trudy = target.register_visitor("trudy")
    target.call(
        trudy,
        "POST",
        "/rest/v1/profiles",
        params={"select": "full_name,role"},
        json_body={"id": trudy.user_id, "role": "admin"},
        prefer="resolution=merge-duplicates,return=representation",
        note="A new account upserts its own profile row with role = admin",
    )
    role = target.admin_rows("profiles", id=f"eq.{trudy.user_id}", select="role")[0]["role"]
    assert role != "admin", f"A new account set its own role to '{role}' with an upsert"
