"""Small HTTP harness for the access-control tests.

Every request goes through `Target.call`, which records what was sent and what came back.
The report prints those records as the proof of each finding, so nothing in the report
is typed by hand.

Attack steps only use what a real attacker has: the public (publishable) key that ships in
the browser bundle and, where stated, an ordinary account. The service-role key is used for
test setup and for checking the result, and those steps are labelled as such.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import struct
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

import httpx

DEMO_PASSWORD = "grooming-demo-2026"
JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
SECRET_KEY_PATTERN = re.compile(r"sb_secret_[A-Za-z0-9_-]{8,}")
SENSITIVE_KEYS = {"access_token", "refresh_token", "provider_token", "password", "encrypted_password"}


def plural(number: int, noun: str, many: str | None = None) -> str:
    """'1 booking', '3 bookings'."""
    return f"{number} {noun if number == 1 else many or noun + 's'}"


def usd(cents: int) -> str:
    """8500 -> '$85.00'."""
    return f"${cents / 100:,.2f}"


@dataclass(frozen=True)
class Actor:
    """Who is sending a request."""

    label: str
    token: str | None = None  # bearer token; None means "publishable key only"
    user_id: str | None = None
    email: str | None = None
    apikey: str | None = None  # overrides the publishable key (used for the service role)
    privileged: bool = False  # True for the harness itself (setup and result checks)


def _redact(value):
    """Remove tokens and keys from anything that goes into the evidence file."""
    if isinstance(value, dict):
        return {k: ("<redacted>" if k in SENSITIVE_KEYS else _redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        value = JWT_PATTERN.sub("<jwt redacted>", value)
        value = SECRET_KEY_PATTERN.sub("<secret key redacted>", value)
        return value if len(value) <= 160 else value[:157] + "..."
    return value


def _summarize(response: httpx.Response) -> dict:
    """Short, safe description of a response body."""
    try:
        body = response.json()
    except ValueError:
        text = response.text.strip()
        return {"text": _redact(text[:200])} if text else {}
    if isinstance(body, list):
        return {"rows": len(body), "sample": _redact(body[:3])}
    if isinstance(body, dict) and isinstance(body.get("users"), list):
        users = body["users"]
        return {"accounts": len(users), "sample": [u.get("email") for u in users[:4]]}
    if isinstance(body, dict) and ("access_token" in body or "confirmation_sent_at" in body or "identities" in body):
        # Auth responses are long: keep only what matters for the proof.
        user = body.get("user") or body
        return {
            "session": "issued (signed in)" if body.get("access_token") else "none",
            "user": {
                "email": user.get("email"),
                "email_confirmed_at": user.get("email_confirmed_at"),
            },
        }
    return {"body": _redact(body)}


class Target:
    """The app under test: one local Supabase stack plus the built frontend."""

    def __init__(self, env: dict[str, str], app_dir: Path):
        self.api = env["API_URL"].rstrip("/")
        self.mail = env["MAILPIT_URL"].rstrip("/")
        self.publishable_key = env["ANON_KEY"]
        self.app_dir = app_dir
        self.http = httpx.Client(timeout=40)
        self.steps: list[dict] | None = None
        self.anon = Actor("anonymous visitor (public key only)")
        self.service = Actor(
            "test harness (service role)",
            token=env["SERVICE_ROLE_KEY"],
            apikey=env["SERVICE_ROLE_KEY"],
            privileged=True,
        )
        self._sessions: dict[str, Actor] = {}
        self._cache: dict[str, object] = {}
        # A recorded run (scripts/reproduce.sh, scripts/check_each_commit.sh) sets AUDIT_STATE
        # and starts from a rebuilt database, so it can use the same made-up names every time.
        self._fixed_names = bool(os.environ.get("AUDIT_STATE"))
        self._test = ""
        self._serial = 0

    def begin_test(self, name: str) -> None:
        self._test, self._serial = name, 0

    def tag(self, size: int = 3) -> str:
        """A short suffix that makes a made-up address or file name unique.

        Random by default, so the suite can run again and again on the same database.
        In a recorded run it is derived from the test's name instead: both runs then send
        the same addresses, and the report can print one request next to its two responses.
        """
        if not self._fixed_names:
            return secrets.token_hex(size)
        self._serial += 1
        return hashlib.sha256(f"{self._test}:{self._serial}".encode()).hexdigest()[: size * 2]

    def auth_version(self) -> str | None:
        """Version of the auth server, as its health endpoint reports it."""
        try:
            body = self.http.get(f"{self.api}/auth/v1/health", headers={"apikey": self.publishable_key}).json()
        except (httpx.HTTPError, ValueError):
            return None
        return body.get("version")

    # ------------------------------------------------------------------ core
    def call(
        self,
        actor: Actor,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: object = None,
        content: bytes | None = None,
        headers: dict | None = None,
        prefer: str | None = None,
        note: str | None = None,
    ) -> httpx.Response:
        """Send one request as `actor` and record it. Steps with a `note` appear in the report."""
        apikey = actor.apikey or self.publishable_key
        request_headers = {"apikey": apikey, "Authorization": f"Bearer {actor.token or apikey}"}
        if prefer:
            request_headers["Prefer"] = prefer
        if headers:
            request_headers.update(headers)
        request = self.http.build_request(
            method,
            self.api + path,
            params=params,
            json=json_body,
            content=content,
            headers=request_headers,
        )
        response = self.http.send(request)
        if self.steps is not None:
            shown_path = unquote(request.url.raw_path.decode())
            step = {
                "actor": actor.label,
                "privileged": actor.privileged,
                "method": method,
                "path": shown_path,
                "status": response.status_code,
                "note": note,
                "response": _summarize(response),
            }
            if json_body is not None:
                step["request_body"] = _redact(json_body)
            elif content is not None:
                step["request_body"] = f"<{len(content)} bytes, {request_headers.get('Content-Type', 'binary')}>"
            self.steps.append(step)
        return response

    def observe(self, note: str, details: dict, *, actor: str = "", method: str = "CHECK") -> None:
        """Record evidence that is not a single HTTP request (a scan of the bundle, a count, a step in a mailbox)."""
        if self.steps is not None:
            self.steps.append(
                {"actor": actor, "privileged": False, "method": method, "path": "", "status": None, "note": note, "response": _redact(details)}
            )

    def rows(self, actor: Actor, table: str, *, note: str | None = None, **params) -> list[dict]:
        """GET rows from a table or view. Errors (401, 403, 404) count as "no rows"."""
        response = self.call(actor, "GET", f"/rest/v1/{table}", params=params, note=note)
        body = response.json() if response.status_code == 200 else []
        return body if isinstance(body, list) else []

    def admin_rows(self, table: str, **params) -> list[dict]:
        """Read with the service role: used to check what really happened in the database."""
        response = self.call(self.service, "GET", f"/rest/v1/{table}", params=params)
        response.raise_for_status()
        return response.json()

    def admin_insert(self, table: str, row: dict | list) -> list[dict]:
        response = self.call(self.service, "POST", f"/rest/v1/{table}", json_body=row, prefer="return=representation")
        response.raise_for_status()
        return response.json()

    def admin_delete(self, table: str, **params) -> None:
        self.call(self.service, "DELETE", f"/rest/v1/{table}", params=params)

    # ------------------------------------------------------------- accounts
    def login(self, email: str, label: str, password: str = DEMO_PASSWORD) -> Actor:
        """Sign in with e-mail and password, like the login form does."""
        if email in self._sessions:
            return self._sessions[email]
        response = self.call(
            self.anon,
            "POST",
            "/auth/v1/token",
            params={"grant_type": "password"},
            json_body={"email": email, "password": password},
        )
        if response.status_code != 200:
            raise AssertionError(f"Could not sign in as {email}: {response.status_code} {response.text[:200]}")
        body = response.json()
        actor = Actor(label, token=body["access_token"], user_id=body["user"]["id"], email=email)
        self._sessions[email] = actor
        return actor

    def try_login(self, email: str, password: str, *, note: str | None = None) -> httpx.Response:
        return self.call(
            self.anon,
            "POST",
            "/auth/v1/token",
            params={"grant_type": "password"},
            json_body={"email": email, "password": password},
            note=note,
        )

    def sign_up(self, email: str, password: str, full_name: str, *, extra: dict | None = None, note: str | None = None) -> httpx.Response:
        """Public sign-up, exactly what the form in the app sends."""
        data = {"full_name": full_name, "phone": "+1 202 555 0190"}
        data.update(extra or {})
        return self.call(
            self.anon,
            "POST",
            "/auth/v1/signup",
            json_body={"email": email, "password": password, "data": data},
            note=note,
        )

    def register_visitor(self, name: str, *, note: str | None = None) -> Actor:
        """A brand-new person signs up through the public form and ends up signed in.

        If the project requires e-mail confirmation, the person opens the confirmation
        e-mail in their own mailbox (the local mail catcher) and then signs in.
        """
        email = f"{name}.{self.tag()}@visitor.example"
        password = "Visitor-7" + secrets.token_hex(6)
        response = self.sign_up(email, password, name.replace(".", " ").title(), note=note)
        if response.status_code >= 300:
            raise AssertionError(f"Sign-up failed: {response.status_code} {response.text[:200]}")
        body = response.json()
        label = f"new account '{name}' (signed up through the public form)"
        if body.get("access_token"):
            actor = Actor(label, token=body["access_token"], user_id=body["user"]["id"], email=email)
        else:
            self.confirm_from_mailbox(email)
            actor = self.login(email, label, password)
            if note:
                self.observe(
                    "The new account opens the confirmation link in its own mailbox and signs in",
                    {"email_confirmed": True},
                    actor=label,
                    method="MAIL",
                )
        self._sessions[email] = actor
        return actor

    def confirm_from_mailbox(self, email: str) -> None:
        """Open the confirmation link that was e-mailed to `email` (read from the local mail catcher)."""
        deadline = time.time() + 15
        link = None
        while time.time() < deadline and link is None:
            found = self.http.get(f"{self.mail}/api/v1/search", params={"query": f"to:{email}"}).json()
            for message in found.get("messages", []):
                detail = self.http.get(f"{self.mail}/api/v1/message/{message['ID']}").json()
                match = re.search(r'href="([^"]*/auth/v1/verify[^"]*)"', detail.get("HTML", ""))
                if match:
                    link = html.unescape(match.group(1))
                    break
            if link is None:
                time.sleep(0.5)
        if link is None:
            raise AssertionError(f"No confirmation e-mail arrived for {email}")
        self.http.get(link, follow_redirects=False)

    # --------------------------------------------------------------- lookups
    def salon(self, slug: str) -> dict:
        key = f"salon:{slug}"
        if key not in self._cache:
            self._cache[key] = self.admin_rows("salons", slug=f"eq.{slug}", select="id,name,slug,owner_id")[0]
        return self._cache[key]  # type: ignore[return-value]

    def service_of(self, salon_id: str, name: str) -> dict:
        key = f"service:{salon_id}:{name}"
        if key not in self._cache:
            self._cache[key] = self.admin_rows("services", salon_id=f"eq.{salon_id}", name=f"eq.{name}", select="id,name,price_cents")[0]
        return self._cache[key]  # type: ignore[return-value]

    def new_slot(self, salon_id: str, *, capacity: int = 2, days_ahead: int = 10) -> dict:
        """Create an empty future slot for one test (setup, service role)."""
        starts_at = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + days_ahead * 86400 + secrets.randbelow(3600)))
        return self.admin_insert("slots", {"salon_id": salon_id, "starts_at": starts_at, "capacity": capacity})[0]

    def new_booking(self, salon_slug: str, customer: Actor, *, service_name: str, pet_name: str = "Testy") -> dict:
        """Create a booking directly in the database (setup, service role)."""
        salon = self.salon(salon_slug)
        service = self.service_of(salon["id"], service_name)
        slot = self.new_slot(salon["id"])
        return self.admin_insert(
            "bookings",
            {
                "salon_id": salon["id"],
                "slot_id": slot["id"],
                "service_id": service["id"],
                "customer_id": customer.user_id,
                "pet_name": pet_name,
                "pet_notes": "Created by the test harness.",
                "price_cents": service["price_cents"],
            },
        )[0]

    def booking_payload(self, salon_slug: str, customer: Actor, *, service_name: str, slot: dict | None = None, **overrides) -> dict:
        """The JSON body the booking form sends."""
        salon = self.salon(salon_slug)
        service = self.service_of(salon["id"], service_name)
        slot = slot or self.new_slot(salon["id"])
        payload = {
            "salon_id": salon["id"],
            "slot_id": slot["id"],
            "service_id": service["id"],
            "customer_id": customer.user_id,
            "pet_name": "Testy",
            "pet_notes": "Booked by an automated test.",
            "photo_path": None,
            "price_cents": service["price_cents"],
        }
        payload.update(overrides)
        # The fields a test tampers with go first: the report prints the start of the body.
        lead = [key for key in overrides if key not in ("pet_name", "pet_notes")]
        return {**{key: payload[key] for key in lead}, **payload}

    # --------------------------------------------------------------- storage
    def upload(self, actor: Actor, path: str, data: bytes, content_type: str, *, upsert: bool = False, note: str | None = None) -> httpx.Response:
        return self.call(
            actor,
            "POST",
            f"/storage/v1/object/pet-photos/{path}",
            content=data,
            headers={"Content-Type": content_type, "x-upsert": "true" if upsert else "false"},
            note=note,
        )

    def public_file(self, path: str) -> httpx.Response:
        return self.http.get(f"{self.api}/storage/v1/object/public/pet-photos/{path}")

    # ---------------------------------------------------------------- bundle
    def privileged_keys_in_bundle(self) -> list[dict]:
        """Look for service-role JWTs and secret keys in the files the browser downloads."""
        dist = self.app_dir / "dist"
        if not dist.is_dir():
            raise AssertionError(f"{dist} does not exist. Build the frontend first (npm run build).")
        found = []
        for file in sorted(dist.rglob("*")):
            if not file.is_file() or file.suffix not in {".js", ".html", ".css", ".map", ".json"}:
                continue
            text = file.read_text(errors="ignore")
            for token in sorted(set(JWT_PATTERN.findall(text))):
                payload = token.split(".")[1]
                try:
                    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
                except ValueError:
                    continue
                if claims.get("role") == "service_role":
                    found.append({"file": str(file.relative_to(self.app_dir)), "kind": "service-role key (JWT)", "claims": claims, "key": token})
            for token in sorted(set(SECRET_KEY_PATTERN.findall(text))):
                found.append({"file": str(file.relative_to(self.app_dir)), "kind": "secret key", "claims": {}, "key": token})
        return found

    # ---------------------------------------------------------------- stripe
    def webhook_secret(self) -> str:
        """Signing secret of the local webhook, read from the app's functions/.env (if any)."""
        env_file = self.app_dir / "supabase" / "functions" / ".env"
        if env_file.is_file():
            for line in env_file.read_text().splitlines():
                if line.startswith("STRIPE_WEBHOOK_SECRET="):
                    return line.split("=", 1)[1].strip()
        return "no-secret-configured"

    def stripe_event(self, booking_id: str, amount_cents: int, *, event_id: str | None = None) -> dict:
        """A `checkout.session.completed` event shaped like the one Stripe sends."""
        return {
            "id": event_id or "evt_test_" + self.tag(8),
            "object": "event",
            "type": "checkout.session.completed",
            "created": int(time.time()),
            "data": {
                "object": {
                    "id": "cs_test_" + self.tag(8),
                    "object": "checkout.session",
                    "client_reference_id": booking_id,
                    "payment_status": "paid",
                    "amount_total": amount_cents,
                    "currency": "usd",
                }
            },
        }

    def post_webhook(self, event: dict, *, secret: str | None = None, note: str | None = None) -> httpx.Response:
        """POST an event to the webhook. With `secret`, sign it the way Stripe does."""
        payload = json.dumps(event, separators=(",", ":")).encode()
        headers = {"Content-Type": "application/json"}
        if secret is not None:
            timestamp = str(int(time.time()))
            digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
            headers["Stripe-Signature"] = f"t={timestamp},v1={digest}"
        request = self.http.build_request("POST", f"{self.api}/functions/v1/payment-webhook", content=payload, headers=headers)
        response = self.http.send(request)
        if self.steps is not None:
            if secret is None:
                sender = "anyone on the internet (no Stripe-Signature header)"
            elif secret == self.webhook_secret():
                sender = "Stripe (event signed with the endpoint's secret)"
            else:
                sender = "anyone on the internet (signature made with a made-up secret)"
            self.steps.append(
                {
                    "actor": sender,
                    "privileged": False,
                    "method": "POST",
                    "path": "/functions/v1/payment-webhook",
                    "status": response.status_code,
                    "note": note,
                    "request_body": _redact(event),
                    "response": _summarize(response),
                }
            )
        return response


def png_bytes(color: tuple[int, int, int] = (31, 95, 74)) -> bytes:
    """A valid 8x8 PNG, built without any image library."""
    row = b"\x00" + bytes(color) * 8
    raw = row * 8

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
