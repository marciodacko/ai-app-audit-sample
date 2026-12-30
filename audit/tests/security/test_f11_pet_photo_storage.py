import pytest
from harness import plural, png_bytes

ORIGINAL = png_bytes((31, 95, 74))
REPLACEMENT = png_bytes((200, 30, 30))


def _remove(target, path: str) -> None:
    target.call(target.service, "DELETE", f"/storage/v1/object/pet-photos/{path}")


@pytest.mark.finding("F-11")
def test_customer_cannot_overwrite_another_customers_photo(target, hannah, sofia):
    """A customer must not be able to replace a photo uploaded by someone else."""
    path = f"{hannah.user_id}/biscuit-{target.tag(4)}.png"
    assert target.upload(hannah, path, ORIGINAL, "image/png").status_code == 200
    target.upload(
        sofia,
        path,
        REPLACEMENT,
        "image/png",
        upsert=True,
        note="Another customer uploads a different image to the path of Hannah's photo",
    )
    served = target.public_file(path).content
    _remove(target, path)
    assert served == ORIGINAL, "Another customer replaced Hannah's photo with their own image"


@pytest.mark.finding("F-11")
def test_customer_cannot_delete_another_customers_photo(target, hannah, sofia):
    """A customer must not be able to delete a photo uploaded by someone else."""
    path = f"{hannah.user_id}/biscuit-{target.tag(4)}.png"
    assert target.upload(hannah, path, ORIGINAL, "image/png").status_code == 200
    target.call(
        sofia,
        "DELETE",
        f"/storage/v1/object/pet-photos/{path}",
        note="Another customer deletes Hannah's photo",
    )
    status = target.public_file(path).status_code
    _remove(target, path)
    assert status == 200, "Another customer deleted Hannah's photo"


@pytest.mark.finding("F-11")
def test_photo_bucket_cannot_be_listed(target, hannah, sofia):
    """Only the customer who uploaded them may list their photos: not a visitor, not another customer."""
    path = f"{hannah.user_id}/biscuit-{target.tag(4)}.png"
    assert target.upload(hannah, path, ORIGINAL, "image/png").status_code == 200

    def listed(actor, note):
        response = target.call(
            actor,
            "POST",
            "/storage/v1/object/list/pet-photos",
            json_body={"prefix": hannah.user_id, "limit": 100},
            note=note,
        )
        return [item["name"] for item in response.json()] if response.status_code == 200 else []

    by_visitor = listed(target.anon, "Not signed in: list the files in a customer's folder")
    by_customer = listed(sofia, "Another customer lists the same folder")
    _remove(target, path)
    assert not by_visitor and not by_customer, (
        f"Hannah's folder was listed without signing in ({plural(len(by_visitor), 'file')}) "
        f"and by another customer ({plural(len(by_customer), 'file')})"
    )


@pytest.mark.finding("F-11")
def test_bucket_rejects_non_images_and_oversized_files(target, hannah):
    """The photo bucket must accept only images of a reasonable size."""
    html_path = f"{hannah.user_id}/page-{target.tag(4)}.html"
    big_path = f"{hannah.user_id}/big-{target.tag(4)}.png"
    html_upload = target.upload(
        hannah,
        html_path,
        b"<!doctype html><title>not a photo</title><script>document.title='x'</script>",
        "text/html",
        note="Upload of an HTML page to the photo bucket",
    )
    big_upload = target.upload(
        hannah,
        big_path,
        ORIGINAL + b"\0" * (6 * 1024 * 1024),
        "image/png",
        note="Upload of a 6 MB file to the photo bucket",
    )
    _remove(target, html_path)
    _remove(target, big_path)
    assert html_upload.status_code >= 400 and big_upload.status_code >= 400, (
        f"The bucket accepted an HTML file (HTTP {html_upload.status_code}) and a 6 MB file (HTTP {big_upload.status_code})"
    )
