"""Fill an empty database with a believable demo: homes, people and their history.

The content lives in apps/listings/demo. The story runs through the same services
as the real app, so it cannot show a state that real users could not reach.
"""

import os
import secrets
import stat
import tempfile
from datetime import timedelta
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from apps.accounts.models import Role, User
from apps.core.media import normalize_public_image
from apps.listings.demo import listings as demo
from apps.listings.models import (
    Listing,
    ListingPhoto,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    PropertyTypeStatus,
    Report,
    ReportReason,
    ReportStatus,
)
from apps.listings.services import create_disclosure_grant, resolve_report
from apps.scouts import chat_services as chat
from apps.scouts import services as scouting
from apps.scouts.models import GuardianUpdateCode, ScoutStage
from apps.universities.models import University
from apps.verification.models import (
    MANUAL_REVIEW_ATTESTATION_KEYS,
    VerificationApplication,
)
from apps.verification.services import approve_application

PHOTO_DIR = Path(demo.__file__).parent / "photos"

SYSTEM_PROPERTY_TYPES = (
    "Bedsitter",
    "Studio",
    "1 Bedroom",
    "2 Bedroom",
    "Shared room",
)

UNIVERSITIES = (
    {
        "name": "University of Nairobi",
        "slug": "university-of-nairobi",
        "campus_lat": "-1.2795",
        "campus_lng": "36.8163",
    },
    {
        "name": "Kenyatta University",
        "slug": "kenyatta-university",
        "campus_lat": "-1.1800",
        "campus_lng": "36.9360",
    },
    {
        "name": "Jomo Kenyatta University of Agriculture and Technology",
        "slug": "jkuat",
        "campus_lat": "-1.0910",
        "campus_lng": "37.0140",
    },
    {
        "name": "Mount Kenya University",
        "slug": "mount-kenya-university",
        "campus_lat": "-1.0450",
        "campus_lng": "37.0830",
    },
)

BEDROOMS = {"bedsitter": 0, "studio": 0, "1-bedroom": 1, "2-bedroom": 2, "shared-room": 1}

# Accounts that visitors can sign in to: key, email, role.
LOGINS = (
    ("ADMIN", "demo.admin@nestfind.local", Role.ADMIN),
    ("POSTER", "demo.poster@nestfind.local", Role.POSTER),
    ("SCOUT", "demo.scout@nestfind.local", Role.SCOUT),
    ("SEEKER", "demo.seeker@nestfind.local", Role.SEEKER),
    ("STUDENT", "demo.student@nestfind.local", Role.STUDENT),
    ("PENDING", "demo.poster.pending@nestfind.local", Role.POSTER),
    ("LETTER", "demo.poster.letter@nestfind.local", Role.POSTER),
)
# Clients who only fill the scout and staff screens. Nobody can sign in as them.
CLIENTS = (
    "amina@nestfind.local",
    "brian@nestfind.local",
    "cheptoo@nestfind.local",
    "daudi@nestfind.local",
    "esther@nestfind.local",
)

# This command creates predictable, privileged fixture identities.  Treat a
# collision with *any* of them as a reused database rather than mutating an
# account that a person (or another fixture) may already control.
RESERVED_DEMO_EMAILS = (*(email for _, email, _ in LOGINS), *CLIENTS)


def _specimen(title: str) -> bytes:
    """A drawn stand-in for an identity document. It imitates no real document."""
    image = Image.new("RGB", (960, 600), "#eef3f0")
    draw = ImageDraw.Draw(image)
    big, small = ImageFont.load_default(44), ImageFont.load_default(26)
    draw.rectangle((0, 0, 960, 96), fill="#2f6f5e")
    draw.text((40, 24), "SPECIMEN", fill="white", font=big)
    draw.ellipse((110, 180, 270, 340), fill="#b9cbc3")
    draw.rounded_rectangle((70, 350, 310, 520), 60, fill="#b9cbc3")
    draw.text((380, 180), title, fill="#1d2b26", font=big)
    for y, width in ((270, 460), (320, 380), (370, 420)):
        draw.rounded_rectangle((380, y, 380 + width, y + 18), 9, fill="#c9d6d0")
    draw.text((380, 460), "Demo image. Not a real document.", fill="#5b6b65", font=small)
    buffer = BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _generate_fixture_password() -> str:
    """Return a 32-character URL-safe random password suitable for demo fixtures."""
    return secrets.token_urlsafe(24)


class Command(BaseCommand):
    help = "Load the demo homes, accounts and activity into an empty database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--credentials-out",
            dest="credentials_out",
            default=None,
            help=(
                "Path to write the generated demo credentials. "
                "The file is created with mode 0600. "
                "Defaults to a temporary file when not set."
            ),
        )
        parser.add_argument(
            "--if-needed",
            action="store_true",
            help="Keep existing demo data and exit successfully instead of refusing.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not os.getenv("NESTFIND_TESTING") == "1":
            raise CommandError(
                "seed_demo is restricted to an explicitly isolated development or test environment."
            )

        # When production_settings is active, NESTFIND_TESTING=1 alone is not
        # sufficient. The QEMU bootstrap must also create a root-owned rehearsal
        # marker file. This prevents seed_demo from running on a VPS by setting
        # a single environment variable.
        if os.getenv("DJANGO_SETTINGS_MODULE") == "config.production_settings":
            marker_path = os.getenv(
                "NESTFIND_REHEARSAL_MARKER", "/etc/nestfind/rehearsal.marker"
            )
            if not os.path.isfile(marker_path):
                raise CommandError(
                    "seed_demo refuses to run under production_settings without "
                    "the QEMU rehearsal marker at "
                    f"{marker_path}. "
                    "The rehearsal marker is created only by deploy/qemu/vm-bootstrap.sh. "
                    "Set NESTFIND_REHEARSAL_MARKER to override the path in tests."
                )

        if any(
            User.objects.filter(email__iexact=email).exists()
            for email in RESERVED_DEMO_EMAILS
        ):
            if options.get("if_needed"):
                self.stdout.write("Demo data is already loaded; keeping it.")
                return
            raise CommandError(
                "Refusing to seed: a reserved demo identity already exists. "
                "Use a fresh isolated database."
            )

        # Demo people have no mailboxes, so their notifications go nowhere.
        email_backend = settings.EMAIL_BACKEND
        settings.EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
        try:
            # All or nothing: an interrupted seed must leave a database that can be
            # seeded again, never demo accounts whose passwords were not saved.
            with transaction.atomic():
                self._seed(options)
        finally:
            settings.EMAIL_BACKEND = email_backend

    def _seed(self, options):
        self.now = timezone.now()
        self.types = {}
        for name in SYSTEM_PROPERTY_TYPES:
            kind, _ = PropertyType.objects.get_or_create(
                name=name, defaults={"is_system": True, "created_by": None}
            )
            self.types[kind.slug] = kind
        self.campuses = {
            row["slug"]: University.objects.update_or_create(
                slug=row["slug"], defaults={**row, "is_active": True}
            )[0]
            for row in UNIVERSITIES
        }

        people, passwords = self._people()
        self._verifications(people)
        homes = [
            self._listing(people["POSTER"], number, row, ListingStatus.PUBLISHED)
            for number, row in enumerate(demo.PUBLISHED)
        ]
        for number, row in enumerate(demo.PENDING):
            self._listing(people["POSTER"], number, row, ListingStatus.PENDING_REVIEW)
        rejected = self._listing(people["POSTER"], 0, demo.REJECTED, ListingStatus.REJECTED)
        rejected.rejection_reason = demo.REJECTION_REASON
        rejected.save(update_fields=["rejection_reason"])
        self._listing(people["POSTER"], 0, demo.DRAFT, ListingStatus.DRAFT)
        PropertyType.objects.create(
            name="Container home",
            created_by=people["POSTER"],
            status=PropertyTypeStatus.PENDING,
        )

        by_title = {listing.title: listing for listing in homes}
        self._reports(people, by_title)
        guardian_link = self._briefs(people, by_title)

        path = self._save_logins(options.get("credentials_out"), passwords, guardian_link)
        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {len(homes)} published homes, "
                f"{len(demo.PENDING)} waiting for review, "
                f"{ListingPhoto.objects.count()} photos. "
                f"Credentials written to: {path}"
            )
        )

    def _ago(self, days: float):
        return self.now - timedelta(days=days)

    def _at_ten(self, days: int):
        """10:00 local time, a number of days from today."""
        day = timezone.localtime(self.now) + timedelta(days=days)
        return day.replace(hour=10, minute=0, second=0, microsecond=0)

    def _people(self):
        people, passwords = {}, {}
        for key, email, role in LOGINS:
            password = passwords[key] = _generate_fixture_password()
            if role == Role.ADMIN:
                people[key] = User.objects.create_superuser(email=email, password=password)
                continue
            extra = {}
            if role == Role.POSTER:
                extra["poster_type"] = "landlord"
            if role == Role.STUDENT:
                extra["university"] = self.campuses["university-of-nairobi"]
            people[key] = User.objects.create_user(
                email=email, password=password, role=role, **extra
            )
        people["POSTER"].phone = "+254 700 000 010"
        people["POSTER"].save(update_fields=["phone"])
        for email in CLIENTS:
            people[email.split("@")[0]] = User.objects.create_user(
                email=email, password=None, role=Role.SEEKER
            )
        return people, passwords

    def _verifications(self, people):
        """Two applications wait for staff; the main poster's was approved earlier."""
        for key, with_letter in (("PENDING", False), ("LETTER", True), ("POSTER", True)):
            application = VerificationApplication(user=people[key])
            documents = [("id_front", "ID front"), ("id_back", "ID back"), ("selfie", "Selfie")]
            if with_letter:
                documents.append(("approval_letter", "University letter"))
            for field, title in documents:
                getattr(application, field).save(
                    f"{field}.png", ContentFile(_specimen(title)), save=False
                )
            application.save()
            if key == "POSTER":
                approve_application(
                    application,
                    reviewer=people["ADMIN"],
                    attestation=dict.fromkeys(MANUAL_REVIEW_ATTESTATION_KEYS, True),
                )
                people[key].refresh_from_db()

    def _listing(self, poster, number: int, row: dict, status: str) -> Listing:
        lat, lng = demo.AREAS[row["area"]]
        campus = self.campuses.get(row["campus"])
        # Spread homes in the same area, so their map pins do not overlap.
        shift = ((number * 5) % 9 - 4) * 0.0015
        rent = row["rent"]
        listing = Listing.objects.create(
            poster=poster,
            title=row["title"],
            description=row["text"],
            property_type=self.types[row["kind"]],
            rent_ksh=rent,
            deposit_ksh=rent if row["deposit"] else None,
            bedrooms=BEDROOMS[row["kind"]],
            is_furnished=row["furnished"],
            utilities=row["utilities"],
            location_text=row["area"],
            lat=f"{float(lat) + shift:.6f}",
            lng=f"{float(lng) - shift:.6f}",
            caretaker_name="Demo caretaker",
            caretaker_phone=f"+254 700 000 {100 + number}",
            visibility=ListingVisibility.STUDENT if campus else ListingVisibility.GENERAL,
            university=campus,
            verification_badge=row["badge"],
            status=status,
            published_at=(
                self._ago(row["days"]) if status == ListingStatus.PUBLISHED else None
            ),
        )
        Listing.objects.filter(pk=listing.pk).update(created_at=self._ago(row["days"] + 1))
        for order, name in enumerate(row["photos"]):
            self._photo(listing, order, (PHOTO_DIR / f"{name}.jpg").read_bytes())
        return listing

    def _photo(self, listing: Listing, order: int, payload: bytes) -> None:
        upload = SimpleUploadedFile("photo.jpg", payload, content_type="image/jpeg")
        cleaned = normalize_public_image(upload).read()
        photo = ListingPhoto(listing=listing, sort_order=order)
        photo.quarantine_image.save("photo.jpg", ContentFile(payload), save=False)
        photo.normalized_image.save("photo.jpg", ContentFile(cleaned), save=False)
        if listing.status == ListingStatus.PUBLISHED:
            photo.published_image.save("photo.jpg", ContentFile(cleaned), save=False)
        photo.save()

    def _reports(self, people, homes):
        Report.objects.create(
            listing=homes["Budget bedsitter, short walk to KU"],
            reporter=people["SEEKER"],
            reason=ReportReason.PAY_BEFORE_VIEWING,
            details="The person who answered asked for one month's rent before a viewing.",
        )
        settled = Report.objects.create(
            listing=homes["Shared room for two, bicycle parking"],
            reporter=people["amina"],
            reason=ReportReason.OTHER,
            details="The bicycle area was locked when I visited.",
        )
        resolve_report(
            settled,
            reviewer=people["ADMIN"],
            status=ReportStatus.WARNED,
            reason="Asked the poster to keep the bicycle area open during the day.",
        )

    def _briefs(self, people, homes) -> str:
        """One brief at every stage. The demo seeker's brief carries the full story."""
        admin, scout = people["ADMIN"], people["SCOUT"]

        def start(client, low, high, areas, days, **must_haves):
            brief = scouting.create_brief(
                client=client,
                validated_data={
                    "budget_min_ksh": low,
                    "budget_max_ksh": high,
                    "preferred_areas": areas,
                    "must_haves": must_haves,
                    "move_in_date": (self.now + timedelta(days=21)).date(),
                },
            )
            brief.days = days
            return brief

        def advance(brief, stage, note, update=None):
            extra = {"guardian_update": update} if update else {}
            scouting.update_brief_stage(
                brief, stage=stage, notes=note, updated_by=scout, **extra
            )

        def viewing(brief, listing, days_from_now, *, completed=False):
            record = scouting.schedule_viewing(
                brief=brief,
                actor=scout,
                listing_id=listing.id,
                scheduled_for=self._at_ten(days_from_now),
            )
            if completed:
                record = scouting.record_viewing_attendance(
                    viewing=record,
                    actor=scout,
                    evidence_note="Met the client at the gate and walked through every room.",
                )
                scouting.confirm_viewing(viewing=record, client=brief.client)

        def finish(brief):
            """Spread the history over the past days instead of one second."""
            logs = list(brief.stage_logs.order_by("created_at"))
            for step, log in enumerate(logs):
                share = step / len(logs)
                log.created_at = self._ago(brief.days * (1 - share))
                type(log).objects.filter(pk=log.pk).update(created_at=log.created_at)
            times = {"created_at": self._ago(brief.days)}
            if brief.assigned_scout_id:
                # A scout reads the chat from this moment on (ADR-009).
                times["scout_assigned_at"] = logs[1].created_at
            type(brief).objects.filter(pk=brief.pk).update(**times)

        # Waiting for a scout
        finish(start(people["STUDENT"], 8000, 15000, "Ngara, Parklands", 1, wifi=True, water=True))
        finish(start(people["amina"], 25000, 40000, "South B, South C", 2, parking=True))

        # Scouting
        brief = start(people["brian"], 15000, 22000, "Kasarani, Ruiru", 5, wifi=True)
        scouting.assign_scout(brief, scout=scout, assigned_by=admin)
        advance(brief, ScoutStage.SCOUTING, "Called four caretakers in Kasarani. Two rooms fit.",
                GuardianUpdateCode.SEARCH_STARTED)
        finish(brief)

        # Viewings: the demo seeker
        first = homes["One-bedroom with polished floors"]
        second = homes["Modern one-bedroom, leafy living room"]
        main = start(people["SEEKER"], 35000, 50000, "South C, Ngong Road", 9,
                     wifi=True, water=True, furnished=True)
        scouting.assign_scout(main, scout=scout, assigned_by=admin)
        advance(main, ScoutStage.SCOUTING, "Shortlisted three furnished homes within budget.",
                GuardianUpdateCode.HOMES_SHORTLISTED)
        advance(main, ScoutStage.VIEWINGS, "Two viewings arranged with the caretakers.",
                GuardianUpdateCode.VIEWING_SCHEDULED)
        viewing(main, first, -2, completed=True)
        viewing(main, second, 2)
        scouting.quote_service_fee(
            main, amount=2500, actor=admin, reason="Standard fee for one completed search."
        )
        create_disclosure_grant(
            listing=second,
            seeker=people["SEEKER"],
            assigned_scout=scout,
            issuer=admin,
            scheduled_for=self._at_ten(2),
        )
        self._conversation(main, people["SEEKER"], scout, second)
        finish(main)

        # Negotiation
        brief = start(people["cheptoo"], 28000, 36000, "Ruaka", 14, parking=True)
        scouting.assign_scout(brief, scout=scout, assigned_by=admin)
        advance(brief, ScoutStage.VIEWINGS, "The client prefers a new block with a lift.")
        viewing(brief, homes["New apartment with city-size windows"], -4, completed=True)
        advance(brief, ScoutStage.NEGOTIATION, "Asked for the deposit to be split over two months.",
                GuardianUpdateCode.NEGOTIATION_IN_PROGRESS)
        finish(brief)

        # Documentation
        brief = start(people["daudi"], 30000, 38000, "Syokimau", 20, water=True)
        scouting.assign_scout(brief, scout=scout, assigned_by=admin)
        advance(brief, ScoutStage.VIEWINGS, "Viewed two flats close to the station.")
        viewing(brief, homes["Two-bedroom near the railway station"], -9, completed=True)
        advance(brief, ScoutStage.NEGOTIATION, "Rent agreed, with the first month at half price.")
        advance(brief, ScoutStage.DOCUMENTATION, "Lease draft shared. Checking the names and dates.",
                GuardianUpdateCode.DOCUMENTATION_IN_PROGRESS)
        finish(brief)

        # Completed, with the money side recorded
        brief = start(people["esther"], 40000, 50000, "South B", 34, water=True)
        scouting.assign_scout(brief, scout=scout, assigned_by=admin)
        advance(brief, ScoutStage.VIEWINGS, "Three homes viewed in one afternoon.")
        viewing(brief, homes["Two-bedroom flat with a white kitchen"], -20, completed=True)
        advance(brief, ScoutStage.NEGOTIATION, "The landlord agreed to repaint before move-in.")
        advance(brief, ScoutStage.DOCUMENTATION, "Lease signed by both sides.")
        advance(brief, ScoutStage.COMPLETED, "Keys handed over.", GuardianUpdateCode.SEARCH_COMPLETED)
        because = {"actor": admin, "reason": "Checked against the signed lease."}
        scouting.quote_service_fee(brief, amount=2500, **because)
        scouting.mark_service_fee_paid(brief, **because)
        scouting.confirm_lease(brief, **because)
        scouting.set_commission_amount(brief, amount=22500, **because)
        scouting.mark_commission_paid(brief, **because)
        finish(brief)

        return scouting.share_public_url(
            scouting.create_or_rotate_share(main)._issued_share_token
        )

    def _conversation(self, brief, client, scout, listing):
        brief.refresh_from_db()
        thread = chat.get_or_create_thread(brief)
        lines = (
            (scout, "Hello! I found three furnished homes that fit your budget.", 6.0),
            (client, "Great, thank you. Is water reliable in South C?", 5.9),
            (scout, "Yes, that block has a borehole and a backup tank.", 5.8),
            (client, "I liked the first one, but I would like to compare it with Ngong Road.", 1.6),
            (scout, "Good idea. I have booked a viewing there this week, at 10 in the morning.", 1.5),
        )
        for sender, body, days in lines:
            message = chat.post_text_message(thread=thread, sender=sender, body=body)
            type(message).objects.filter(pk=message.pk).update(created_at=self._ago(days))
        place = chat.post_location_message(
            thread=thread, sender=scout, lat=listing.lat, lng=listing.lng,
            label="Meeting point: main gate",
        )
        type(place).objects.filter(pk=place.pk).update(created_at=self._ago(1.4))

    def _save_logins(self, path, passwords, guardian_link) -> str:
        """Write the logins to a 0600 file, never to stdout or logs."""
        if path:
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        else:
            handle, path = tempfile.mkstemp(prefix="nestfind-demo-creds-")
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
        lines = []
        for key, email, _ in LOGINS:
            lines.append(f"NESTFIND_DEMO_{key}_EMAIL={email}")
            lines.append(f"NESTFIND_DEMO_{key}_PASSWORD={passwords[key]}")
        lines.append(f"NESTFIND_DEMO_GUARDIAN_LINK={guardian_link}")
        with os.fdopen(handle, "w") as file:
            file.write("\n".join(lines) + "\n")
        return path
