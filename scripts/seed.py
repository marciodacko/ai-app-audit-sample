"""Load fictional demo data into the local stack.

Every person, salon, phone number and note below is invented. Phone numbers use the
555-01xx range reserved for fiction and e-mail addresses use reserved example domains.

Run after `npx supabase db reset`:  uv run scripts/seed.py
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta

import httpx
from stack import stack_env

# Shared password of every demo account. Local demo only.
DEMO_PASSWORD = "grooming-demo-2026"

ADMIN = ("Avery Quinn", "admin@groomingbookings.example", "+1 415 555 0100")

SALONS = [
    {
        "key": "A",
        "name": "Alder Street Grooming",
        "slug": "alder-street",
        "city": "Portland, OR",
        "phone": "+1 503 555 0110",
        "owner": ("Olivia Bennett", "olivia@alder.example", "+1 503 555 0111"),
        "staff": [("Priya Shah", "priya@alder.example", "+1 503 555 0112", "Senior groomer")],
        "pending_invites": [("jamie.cole@alder.example", "Groomer")],
        "services": [("Bath & brush", 45, 4500), ("Full groom", 90, 8500), ("Nail trim", 15, 1800)],
    },
    {
        "key": "B",
        "name": "Birch Lane Grooming",
        "slug": "birch-lane",
        "city": "Austin, TX",
        "phone": "+1 512 555 0120",
        "owner": ("Marcus Reed", "marcus@birch.example", "+1 512 555 0121"),
        "staff": [("Tom Becker", "tom@birch.example", "+1 512 555 0122", "Groomer")],
        "pending_invites": [],
        "services": [("Bath & tidy", 45, 5000), ("Full groom", 90, 9500), ("Puppy intro", 30, 3500)],
    },
]

CUSTOMERS = [
    ("Hannah Brooks", "hannah.brooks@example.com", "+1 503 555 0131"),
    ("Daniel Ortiz", "daniel.ortiz@example.com", "+1 503 555 0132"),
    ("Mei Tanaka", "mei.tanaka@example.com", "+1 503 555 0133"),
    ("Lucas Meyer", "lucas.meyer@example.com", "+1 503 555 0134"),
    ("Sofia Rossi", "sofia.rossi@example.com", "+1 512 555 0141"),
    ("Ethan Walker", "ethan.walker@example.com", "+1 512 555 0142"),
    ("Nora Haddad", "nora.haddad@example.com", "+1 512 555 0143"),
    ("Caleb Stone", "caleb.stone@example.com", "+1 512 555 0144"),
]

# (salon, day offset, slot index, customer e-mail, service, pet, notes, status, paid)
BOOKINGS = [
    ("A", -2, 0, "hannah.brooks@example.com", "Full groom", "Biscuit", "Nervous with clippers. Home pickup: side gate code 4417.", "completed", True),
    ("A", -2, 1, "daniel.ortiz@example.com", "Bath & brush", "Rex", "Reactive to other dogs, keep him separate.", "completed", True),
    ("A", 1, 0, "hannah.brooks@example.com", "Bath & brush", "Biscuit", "Nervous with clippers. Home pickup: side gate code 4417.", "confirmed", False),
    ("A", 1, 0, "daniel.ortiz@example.com", "Full groom", "Rex", "Reactive to other dogs, keep him separate.", "confirmed", False),
    ("A", 1, 1, "mei.tanaka@example.com", "Nail trim", "Mochi", "Allergic to oatmeal shampoo.", "confirmed", False),
    ("A", 2, 0, "lucas.meyer@example.com", "Full groom", "Otis", "Senior dog with hip pain. Vet: Dr. Lang, 503 555 0177.", "confirmed", True),
    ("A", 3, 2, "mei.tanaka@example.com", "Bath & brush", "Mochi", "Allergic to oatmeal shampoo.", "confirmed", False),
    ("B", -1, 0, "sofia.rossi@example.com", "Full groom", "Luna", "Owner travels a lot. Call her sister Ana at 512 555 0166 for pickup.", "completed", True),
    ("B", 1, 0, "sofia.rossi@example.com", "Bath & tidy", "Luna", "Owner travels a lot. Call her sister Ana at 512 555 0166 for pickup.", "confirmed", False),
    ("B", 1, 1, "ethan.walker@example.com", "Full groom", "Ziggy", "Bites when nails are trimmed. Muzzle needed.", "confirmed", False),
    ("B", 2, 0, "nora.haddad@example.com", "Bath & tidy", "Pepper", "Drop-off at home: leave the key under the blue pot.", "confirmed", True),
    ("B", 2, 2, "caleb.stone@example.com", "Puppy intro", "Bella", "First visit.", "confirmed", False),
    ("B", 4, 1, "mei.tanaka@example.com", "Puppy intro", "Kiko", "Second dog, very shy.", "confirmed", False),
]

# (salon, day offset, slot index, customer e-mail, pet)
WAITLIST = [
    ("A", 1, 0, "lucas.meyer@example.com", "Otis"),
    ("A", 1, 0, "mei.tanaka@example.com", "Mochi"),
    ("B", 1, 0, "caleb.stone@example.com", "Bella"),
]

SLOT_HOURS_UTC = [(16, 0), (18, 30), (21, 0)]
DAY_OFFSETS = [-2, -1, 1, 2, 3, 4, 5, 6]


def main() -> int:
    env = stack_env()
    api = env["API_URL"]
    key = env["SERVICE_ROLE_KEY"]
    http = httpx.Client(
        base_url=api,
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=30,
    )

    def rest(method: str, path: str, **kwargs):
        headers = {"Prefer": "return=representation"}
        response = http.request(method, f"/rest/v1/{path}", headers=headers, **kwargs)
        if response.status_code >= 300:
            raise SystemExit(f"{method} {path} failed: {response.status_code} {response.text[:400]}")
        return response.json() if response.text else None

    if rest("GET", "salons?select=id&limit=1"):
        print("The database already has salons. Run `npx supabase db reset` first.")
        return 1

    users: dict[str, str] = {}

    def create_user(full_name: str, email: str, phone: str) -> str:
        response = http.post(
            "/auth/v1/admin/users",
            json={
                "email": email,
                "password": DEMO_PASSWORD,
                "email_confirm": True,
                "user_metadata": {"full_name": full_name, "phone": phone},
            },
        )
        if response.status_code >= 300:
            raise SystemExit(f"Could not create {email}: {response.status_code} {response.text[:400]}")
        users[email] = response.json()["id"]
        return users[email]

    # Platform admin
    admin_id = create_user(*ADMIN)
    rest("PATCH", f"profiles?id=eq.{admin_id}", json={"role": "admin"})

    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    salon_ids: dict[str, str] = {}
    service_ids: dict[tuple[str, str], dict] = {}
    slot_ids: dict[tuple[str, int, int], str] = {}

    for salon in SALONS:
        owner_id = create_user(*salon["owner"])
        row = rest(
            "POST",
            "salons",
            json={
                "owner_id": owner_id,
                "name": salon["name"],
                "slug": salon["slug"],
                "city": salon["city"],
                "phone": salon["phone"],
            },
        )[0]
        salon_ids[salon["key"]] = row["id"]

        # Invites first: the sign-up trigger links the account to the invite by e-mail.
        invites = [(email, title) for _, email, _, title in salon["staff"]] + salon["pending_invites"]
        rest(
            "POST",
            "salon_staff",
            json=[{"salon_id": row["id"], "email": email, "title": title} for email, title in invites],
        )
        for full_name, email, phone, _title in salon["staff"]:
            create_user(full_name, email, phone)

        for name, duration, price in salon["services"]:
            service = rest(
                "POST",
                "services",
                json={"salon_id": row["id"], "name": name, "duration_min": duration, "price_cents": price},
            )[0]
            service_ids[(salon["key"], name)] = service

        slots = []
        for offset in DAY_OFFSETS:
            for hour, minute in SLOT_HOURS_UTC:
                starts_at = today + timedelta(days=offset, hours=hour, minutes=minute)
                slots.append({"salon_id": row["id"], "starts_at": starts_at.isoformat(), "capacity": 2})
        created = rest("POST", "slots", json=slots)
        index = 0
        for offset in DAY_OFFSETS:
            for slot_index in range(len(SLOT_HOURS_UTC)):
                slot_ids[(salon["key"], offset, slot_index)] = created[index]["id"]
                index += 1

    for customer in CUSTOMERS:
        create_user(*customer)

    bookings = []
    for salon_key, offset, slot_index, email, service_name, pet, notes, status, paid in BOOKINGS:
        service = service_ids[(salon_key, service_name)]
        slot_start = today + timedelta(days=offset, hours=SLOT_HOURS_UTC[slot_index][0])
        bookings.append(
            {
                "salon_id": salon_ids[salon_key],
                "slot_id": slot_ids[(salon_key, offset, slot_index)],
                "service_id": service["id"],
                "customer_id": users[email],
                "pet_name": pet,
                "pet_notes": notes,
                "price_cents": service["price_cents"],
                "status": status,
                "paid": paid,
                "paid_at": slot_start.isoformat() if paid else None,
            }
        )
    rest("POST", "bookings", json=bookings)

    phones = {email: phone for _, email, phone in CUSTOMERS}
    names = {email: name for name, email, _ in CUSTOMERS}
    rest(
        "POST",
        "waitlist",
        json=[
            {
                "slot_id": slot_ids[(salon_key, offset, slot_index)],
                "salon_id": salon_ids[salon_key],
                "customer_id": users[email],
                "contact_name": names[email],
                "contact_phone": phones[email],
                "pet_name": pet,
            }
            for salon_key, offset, slot_index, email, pet in WAITLIST
        ],
    )

    staff_linked = rest("GET", "salon_staff?select=email,user_id")
    linked = sum(1 for row in staff_linked if row["user_id"])
    print(
        f"Seeded {len(users)} accounts, {len(SALONS)} salons, {len(service_ids)} services, "
        f"{len(slot_ids)} slots, {len(bookings)} bookings, {len(WAITLIST)} waitlist entries. "
        f"Staff rows: {len(staff_linked)} ({linked} linked, {len(staff_linked) - linked} pending)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
