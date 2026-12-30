import pytest
from harness import plural


def _export(target, actor, salon_id, note):
    response = target.call(
        actor,
        "POST",
        "/rest/v1/rpc/export_salon_customers",
        json_body={"p_salon_id": salon_id},
        note=note,
    )
    body = response.json() if response.status_code == 200 else []
    return body if isinstance(body, list) else []


@pytest.mark.finding("F-06")
def test_anonymous_cannot_export_customers(target, salon_b):
    """The customer export must refuse callers who are not signed in."""
    rows = _export(target, target.anon, salon_b["id"], "Not signed in: call the customer export with the ID of Salon B")
    assert not rows, (
        f"An anonymous visitor exported {plural(len(rows), 'customer')} of Salon B with e-mail address, "
        "phone number and total spent"
    )


@pytest.mark.finding("F-06")
def test_customer_cannot_export_customers_of_a_salon(target, hannah, salon_b):
    """Only a salon's owner or a platform admin may export its customers."""
    rows = _export(target, hannah, salon_b["id"], "A customer of Salon A calls the export for Salon B")
    assert not rows, f"A customer exported {plural(len(rows), 'customer')} of a salon they have nothing to do with"
