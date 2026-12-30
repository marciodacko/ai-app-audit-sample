import pytest
from harness import Actor, plural


@pytest.mark.finding("F-01")
def test_browser_bundle_contains_no_key_that_bypasses_rls(target):
    """The files every visitor downloads must not contain a service-role or secret key."""
    scan = "Scan of the built site (every file in dist/) for service-role and secret keys"
    found = target.privileged_keys_in_bundle()
    if not found:
        target.observe(scan, {"privileged_keys_found": 0})
        return

    key = found[0]
    target.observe(
        scan,
        {
            "privileged_keys_found": len(found),
            "file": key["file"],
            "kind": key["kind"],
            "decoded_claims": key["claims"],
            "key": "<redacted>",
        },
    )
    thief = Actor("anyone who copied the key out of the bundle", token=key["key"], apikey=key["key"])
    accounts = target.call(
        thief,
        "GET",
        "/auth/v1/admin/users",
        note="With that key: list every account through the Auth admin API",
    )
    bookings = target.rows(
        thief,
        "bookings",
        select="pet_name,pet_notes,price_cents,paid",
        note="With that key: read every booking of every salon (row-level security does not apply)",
    )
    account_count = len(accounts.json().get("users", [])) if accounts.status_code == 200 else 0
    pytest.fail(
        f"A {key['kind']} was found in {key['file']}. With it, the test listed {plural(account_count, 'account')} "
        f"and read {plural(len(bookings), 'booking')} without signing in",
        pytrace=False,
    )
