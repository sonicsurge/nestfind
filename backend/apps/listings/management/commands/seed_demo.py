import os
import secrets
import stat
import tempfile
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from apps.accounts.models import Role, User
from apps.core.media import normalize_public_image
from apps.listings.models import (
    Listing,
    ListingPhoto,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    Report,
    ReportReason,
    ReportStatus,
    VerificationBadge,
)
from apps.universities.models import University
from apps.verification.models import VerificationApplication, VerificationStatus


def _store_seed_photo(listing: Listing, *, sort_order: int, payload: bytes) -> None:
    source = SimpleUploadedFile("seed.png", payload, content_type="image/png")
    normalized = normalize_public_image(source)
    photo = ListingPhoto(listing=listing, sort_order=sort_order)
    photo.quarantine_image.save("seed.upload", ContentFile(payload), save=False)
    photo.normalized_image.save("seed.jpg", normalized, save=False)
    if listing.status == ListingStatus.PUBLISHED:
        photo.normalized_image.open("rb")
        try:
            derivative = ContentFile(photo.normalized_image.read())
        finally:
            photo.normalized_image.close()
        photo.published_image.save("approved.jpg", derivative, save=False)
    photo.save()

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
        "area": "Nairobi CBD",
        "offsets": [
            (-0.004, 0.003),
            (-0.008, -0.002),
            (0.006, 0.005),
            (-0.002, 0.009),
            (0.010, -0.004),
            (-0.012, 0.001),
            (0.003, -0.008),
        ],
    },
    {
        "name": "Kenyatta University",
        "slug": "kenyatta-university",
        "campus_lat": "-1.1800",
        "campus_lng": "36.9360",
        "area": "Kahawa Sukari, Kiambu",
        "offsets": [
            (-0.005, 0.004),
            (0.007, -0.003),
            (-0.009, -0.006),
            (0.004, 0.008),
            (-0.002, 0.011),
            (0.011, 0.002),
            (-0.006, -0.009),
        ],
    },
    {
        "name": "Jomo Kenyatta University of Agriculture and Technology",
        "slug": "jkuat",
        "campus_lat": "-1.0910",
        "campus_lng": "37.0140",
        "area": "Juja, Kiambu",
        "offsets": [
            (-0.006, 0.003),
            (0.005, -0.005),
            (-0.003, 0.008),
            (0.009, 0.001),
            (-0.010, -0.004),
            (0.002, 0.010),
            (0.007, -0.008),
        ],
    },
    {
        "name": "Mount Kenya University",
        "slug": "mount-kenya-university",
        "campus_lat": "-1.0450",
        "campus_lng": "37.0830",
        "area": "Thika, Kiambu",
        "offsets": [
            (-0.004, 0.005),
            (0.006, -0.002),
            (-0.008, 0.003),
            (0.003, 0.009),
            (-0.001, -0.007),
            (0.010, 0.004),
            (-0.007, -0.006),
        ],
    },
)

GENERAL_AREAS = (
    ("Westlands, Nairobi", "-1.2670", "36.8110"),
    ("Kilimani, Nairobi", "-1.2900", "36.7870"),
    ("South B, Nairobi", "-1.3120", "36.8370"),
    ("Ruiru, Kiambu", "-1.1480", "36.9680"),
    ("Thika Road corridor, Nairobi", "-1.2200", "36.8900"),
    ("Lavington, Nairobi", "-1.2780", "36.7680"),
    ("Kasarani, Nairobi", "-1.2205", "36.8960"),
    ("Ngong Road, Nairobi", "-1.3100", "36.7800"),
    ("Parklands, Nairobi", "-1.2600", "36.8200"),
    ("Syokimau, Machakos", "-1.3580", "36.9100"),
    ("Rongai, Kajiado", "-1.3960", "36.7550"),
)

PROPERTY_SLUGS = (
    "bedsitter",
    "studio",
    "1-bedroom",
    "2-bedroom",
    "shared-room",
)

BEDROOMS_BY_SLUG = {
    "bedsitter": 0,
    "studio": 0,
    "1-bedroom": 1,
    "2-bedroom": 2,
    "shared-room": 1,
}

UTIL_PATTERNS = (
    {"wifi": True, "water": True, "power": True, "garbage": False},
    {"wifi": True, "water": True, "power": True, "garbage": True},
    {"wifi": False, "water": True, "power": True, "garbage": True},
    {"wifi": True, "water": True, "power": False, "garbage": False},
    {"wifi": True, "water": False, "power": True, "garbage": True},
)

COLORS = (
    (47, 111, 94),
    (70, 95, 120),
    (120, 90, 60),
    (80, 110, 130),
    (95, 75, 110),
    (60, 100, 85),
    (110, 85, 70),
    (55, 85, 105),
)

# This command creates predictable, privileged fixture identities.  Treat a
# collision with *any* of them as a reused database rather than mutating an
# account that a person (or another fixture) may already control.
RESERVED_DEMO_EMAILS = (
    "demo.admin@nestfind.local",
    "demo.poster@nestfind.local",
    "demo.scout@nestfind.local",
    "demo.seeker@nestfind.local",
    "demo.student@nestfind.local",
    "demo.poster.pending@nestfind.local",
    "demo.poster.letter@nestfind.local",
)


def _demo_png_bytes(title: str, color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (640, 480), color=color)
    draw = ImageDraw.Draw(img)
    # Subtle lighter panel
    draw.rectangle((24, 24, 616, 456), outline=(255, 255, 255), width=3)
    try:
        font = ImageFont.load_default()
    except OSError:
        font = None
    label = title[:42]
    draw.text((40, 210), label, fill=(255, 255, 255), font=font)
    draw.text((40, 240), "Nestfind demo listing", fill=(230, 240, 235), font=font)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _badge_for(index: int, *, student: bool) -> str:
    cycle = index % 3
    if cycle == 0:
        return VerificationBadge.VERIFIED_POSTER
    if cycle == 1 and student:
        return VerificationBadge.STUDENT_VERIFIED
    if cycle == 1:
        return VerificationBadge.VERIFIED_POSTER
    return VerificationBadge.NONE


def _generate_fixture_password() -> str:
    """Return a 32-character URL-safe random password suitable for demo fixtures."""
    return secrets.token_urlsafe(24)


class Command(BaseCommand):
    help = "Seed Nairobi/Kiambu universities, property types, and published demo listings."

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

        # All or nothing: an interrupted seed must leave a database that can be
        # seeded again, never demo accounts whose passwords were not saved.
        with transaction.atomic():
            self._seed(options)

    def _seed(self, options):
        for name in SYSTEM_PROPERTY_TYPES:
            PropertyType.objects.get_or_create(
                slug=name.lower().replace(" ", "-"),
                defaults={"name": name, "is_system": True},
            )

        types = {
            slug: PropertyType.objects.get(slug=slug) for slug in PROPERTY_SLUGS
        }

        unis = []
        for row in UNIVERSITIES:
            uni, _ = University.objects.update_or_create(
                slug=row["slug"],
                defaults={
                    "name": row["name"],
                    "campus_lat": row["campus_lat"],
                    "campus_lng": row["campus_lng"],
                    "is_active": True,
                },
            )
            unis.append((uni, row))

        # Generate a unique random password for every fixture in this run.
        # These passwords are never stored in source or printed to stdout/logs.
        poster_pw = _generate_fixture_password()
        scout_pw = _generate_fixture_password()
        seeker_pw = _generate_fixture_password()
        admin_pw = _generate_fixture_password()
        student_pw = _generate_fixture_password()
        pending_pw = _generate_fixture_password()
        letter_pw = _generate_fixture_password()

        poster, created = User.objects.get_or_create(
            email="demo.poster@nestfind.local",
            defaults={
                "role": Role.POSTER,
                "poster_type": "landlord",
                "is_verified_poster": True,
                # Student-housing demo inventory needs Student Verified (Trust §4.3).
                "is_student_verified": True,
                "is_staff": False,
            },
        )
        if created:
            poster.set_password(poster_pw)
            poster.save()
        else:
            poster.is_verified_poster = True
            poster.is_student_verified = True
            poster.role = Role.POSTER
            poster.save(
                update_fields=["is_verified_poster", "is_student_verified", "role"]
            )

        scout, scout_created = User.objects.get_or_create(
            email="demo.scout@nestfind.local",
            defaults={"role": Role.SCOUT, "is_staff": False},
        )
        if scout_created:
            scout.set_password(scout_pw)
            scout.save()
        else:
            scout.role = Role.SCOUT
            scout.save(update_fields=["role"])

        seeker, seeker_created = User.objects.get_or_create(
            email="demo.seeker@nestfind.local",
            defaults={"role": Role.SEEKER, "is_staff": False},
        )
        if seeker_created:
            seeker.set_password(seeker_pw)
            seeker.save()
        else:
            seeker.role = Role.SEEKER
            seeker.save(update_fields=["role"])

        admin_user = User.objects.create_superuser(
            email="demo.admin@nestfind.local",
            password=admin_pw,
        )

        student, student_created = User.objects.get_or_create(
            email="demo.student@nestfind.local",
            defaults={
                "role": Role.STUDENT,
                "is_staff": False,
                "university": unis[0][0],
            },
        )
        if student_created:
            student.set_password(student_pw)
            student.save()
        else:
            student.role = Role.STUDENT
            if student.university_id is None:
                student.university = unis[0][0]
            student.save(update_fields=["role", "university"])

        # Demo posters for /dashboard/admin/verification — always re-queue pending
        # apps after approve/reject so the admin queue stays usable across seed runs.
        pending_posters = (
            (
                "demo.poster.pending@nestfind.local",
                pending_pw,
                False,
            ),
            (
                "demo.poster.letter@nestfind.local",
                letter_pw,
                True,
            ),
        )
        for email, password, with_letter in pending_posters:
            pending_poster, created_poster = User.objects.get_or_create(
                email=email,
                defaults={
                    "role": Role.POSTER,
                    "poster_type": "landlord",
                    "is_verified_poster": False,
                    "is_student_verified": False,
                    "is_staff": False,
                },
            )
            if created_poster:
                pending_poster.set_password(password)
                pending_poster.save()
            else:
                pending_poster.role = Role.POSTER
                pending_poster.is_verified_poster = False
                pending_poster.is_student_verified = False
                pending_poster.save(
                    update_fields=[
                        "role",
                        "is_verified_poster",
                        "is_student_verified",
                    ]
                )

            app = (
                VerificationApplication.objects.filter(
                    user=pending_poster, status=VerificationStatus.PENDING
                )
                .order_by("-created_at")
                .first()
            )
            color = COLORS[0] if not with_letter else COLORS[1]
            if app is None:
                app = VerificationApplication(user=pending_poster)
                app.id_front.save(
                    "front.png",
                    ContentFile(_demo_png_bytes(f"ID front {email}", color)),
                    save=False,
                )
                app.id_back.save(
                    "back.png",
                    ContentFile(_demo_png_bytes(f"ID back {email}", color)),
                    save=False,
                )
                app.selfie.save(
                    "selfie.png",
                    ContentFile(_demo_png_bytes(f"Selfie {email}", color)),
                    save=False,
                )
                if with_letter:
                    app.approval_letter.save(
                        "letter.png",
                        ContentFile(
                            _demo_png_bytes(f"Approval letter {email}", color)
                        ),
                        save=False,
                    )
                app.status = VerificationStatus.PENDING
                app.save()
            elif with_letter and not app.approval_letter:
                app.approval_letter.save(
                    "letter.png",
                    ContentFile(_demo_png_bytes(f"Approval letter {email}", color)),
                    save=True,
                )
            elif not with_letter and app.approval_letter:
                app.approval_letter.delete(save=False)
                app.approval_letter = None
                app.save(update_fields=["approval_letter", "updated_at"])

        from apps.scouts.models import ScoutBrief, ScoutStage
        from apps.scouts.services import assign_scout, create_brief

        if not ScoutBrief.objects.filter(client=seeker).exists():
            brief = create_brief(
                client=seeker,
                validated_data={
                    "budget_min_ksh": 15000,
                    "budget_max_ksh": 25000,
                    "preferred_areas": "Kilimani, South B",
                    "must_haves": {"wifi": True, "furnished": True},
                    "move_in_date": None,
                },
            )
            assign_scout(brief, scout=scout, assigned_by=poster)
            brief.refresh_from_db()
            assert brief.current_stage == ScoutStage.SCOUTING

        # Leave this one unassigned so /dashboard/admin has a row to assign.
        if not ScoutBrief.objects.filter(client=student).exists():
            create_brief(
                client=student,
                validated_data={
                    "budget_min_ksh": 8000,
                    "budget_max_ksh": 15000,
                    "preferred_areas": "Roysambu, Kahawa",
                    "must_haves": {"water": True},
                    "move_in_date": None,
                },
            )

        demos: list[dict] = []

        # ~28 student-only listings near campuses (7 per university).
        student_titles = (
            "Bedsitter near campus gate",
            "Quiet studio for students",
            "1BR flat walking distance",
            "Shared room with wifi",
            "Furnished bedsitter",
            "2BR flatshare near campus",
            "Budget studio off main road",
        )
        idx = 0
        for uni, meta in unis:
            base_lat = float(meta["campus_lat"])
            base_lng = float(meta["campus_lng"])
            short = {
                "university-of-nairobi": "UoN",
                "kenyatta-university": "KU",
                "jkuat": "JKUAT",
                "mount-kenya-university": "MKU",
            }[meta["slug"]]
            for i, offset in enumerate(meta["offsets"]):
                slug = PROPERTY_SLUGS[i % len(PROPERTY_SLUGS)]
                title = f"[Seed] {short} {student_titles[i]} ({i + 1})"
                rent = 9000 + (i * 1500) + (idx % 4) * 500
                demos.append(
                    {
                        "title": title,
                        "description": (
                            f"Student housing near {uni.name}. "
                            f"Filter-ready demo listing in {meta['area']}."
                        ),
                        "property_type": types[slug],
                        "rent_ksh": rent,
                        "deposit_ksh": rent if i % 2 == 0 else None,
                        "advance_ksh": rent // 2 if i % 3 == 0 else None,
                        "bedrooms": BEDROOMS_BY_SLUG[slug],
                        "is_furnished": i % 2 == 0,
                        "utilities": UTIL_PATTERNS[i % len(UTIL_PATTERNS)],
                        "location_text": meta["area"],
                        "lat": f"{base_lat + offset[0]:.4f}",
                        "lng": f"{base_lng + offset[1]:.4f}",
                        "visibility": ListingVisibility.STUDENT,
                        "university": uni,
                        "verification_badge": _badge_for(idx, student=True),
                        "caretaker_name": "Campus caretaker",
                        "caretaker_phone": f"+254700{100000 + idx}",
                        "viewing_scheduled_at": None,
                        "color": COLORS[idx % len(COLORS)],
                    }
                )
                idx += 1

        # ~22 general-only listings across Nairobi/Kiambu areas.
        general_titles = (
            "Open bedsitter near matatu stage",
            "Bright studio with balcony",
            "Family 1BR flat",
            "Spacious 2BR apartment",
            "Shared room in quiet estate",
            "Modern bedsitter",
            "City studio close to shops",
            "1BR with parking access",
            "Affordable bedsitter",
            "Corner 2BR unit",
            "Compact studio",
            "Furnished 1BR walk-up",
            "Estate bedsitter",
            "Airy shared room",
            "Ground-floor 1BR",
            "Upper 2BR with view",
            "Simple bedsitter",
            "Renovated studio",
            "Quiet 1BR annex",
            "Wide 2BR for sharers",
            "Westlands-ready bedsitter",
            "Kilimani studio loft",
        )
        for i, title_stub in enumerate(general_titles):
            area, lat, lng = GENERAL_AREAS[i % len(GENERAL_AREAS)]
            slug = PROPERTY_SLUGS[i % len(PROPERTY_SLUGS)]
            rent = 11000 + (i * 1200)
            demos.append(
                {
                    "title": f"[Seed] {title_stub} ({i + 1})",
                    "description": (
                        f"General listing in {area}. Open to all seekers."
                    ),
                    "property_type": types[slug],
                    "rent_ksh": rent,
                    "deposit_ksh": rent if i % 2 else None,
                    "advance_ksh": 5000 if i % 3 == 0 else None,
                    "bedrooms": BEDROOMS_BY_SLUG[slug],
                    "is_furnished": i % 3 != 0,
                    "utilities": UTIL_PATTERNS[i % len(UTIL_PATTERNS)],
                    "location_text": area,
                    "lat": lat,
                    "lng": lng,
                    "visibility": ListingVisibility.GENERAL,
                    "university": None,
                    "verification_badge": _badge_for(i, student=False),
                    "caretaker_name": "",
                    "caretaker_phone": "",
                    "viewing_scheduled_at": None,
                    "color": COLORS[(i + 3) % len(COLORS)],
                }
            )

        # A deliberately photo-rich public fixture for the listing detail gallery.
        # Six images exercise the desktop mosaic (hero + four tiles) and the
        # remaining image in the "Show all photos" dialog.
        demos.append(
            {
                "title": "[Seed] Six-photo 2BR house in Kilimani",
                "description": (
                    "Synthetic gallery demo: a furnished two-bedroom house in "
                    "Kilimani with six labelled views."
                ),
                "property_type": types["2-bedroom"],
                "rent_ksh": 52000,
                "deposit_ksh": 52000,
                "advance_ksh": 10000,
                "bedrooms": 2,
                "is_furnished": True,
                "utilities": {"wifi": True, "water": True, "power": True, "garbage": True},
                "location_text": "Kilimani, Nairobi",
                "lat": "-1.2890",
                "lng": "36.7860",
                "visibility": ListingVisibility.GENERAL,
                "university": None,
                "verification_badge": VerificationBadge.VERIFIED_POSTER,
                "caretaker_name": "Kilimani caretaker",
                "caretaker_phone": "+254700999999",
                "viewing_scheduled_at": None,
                "color": COLORS[0],
                "photos": (
                    ("Kilimani house exterior", COLORS[0]),
                    ("Kilimani house living room", COLORS[1]),
                    ("Kilimani house kitchen", COLORS[2]),
                    ("Kilimani house main bedroom", COLORS[3]),
                    ("Kilimani house second bedroom", COLORS[4]),
                    ("Kilimani house balcony", COLORS[5]),
                ),
            }
        )

        # Retire legacy mixed-visibility demo titles so dashboards stay separated.
        Listing.objects.filter(
            poster=poster,
            title__in=[
                "Sunny bedsitter near UoN Main Campus",
                "1BR flat in Kahawa Sukari (KU)",
                "General bedsitter in Westlands",
            ],
        ).update(status=ListingStatus.ARCHIVED)

        created_count = 0
        updated_count = 0
        for demo in demos:
            color = demo.pop("color")
            badge = demo.pop("verification_badge")
            photo_specs = demo.pop("photos", ((demo["title"], color),))
            listing, was_created = Listing.objects.get_or_create(
                poster=poster,
                title=demo["title"],
                defaults={
                    **demo,
                    "status": ListingStatus.PUBLISHED,
                    "verification_badge": badge,
                    "published_at": timezone.now(),
                },
            )
            if was_created:
                created_count += 1
            else:
                for key, value in demo.items():
                    setattr(listing, key, value)
                listing.status = ListingStatus.PUBLISHED
                listing.verification_badge = badge
                if not listing.published_at:
                    listing.published_at = timezone.now()
                listing.save()
                updated_count += 1

            existing_orders = set(listing.photos.values_list("sort_order", flat=True))
            for sort_order, (photo_title, photo_color) in enumerate(photo_specs):
                if sort_order not in existing_orders:
                    _store_seed_photo(
                        listing,
                        sort_order=sort_order,
                        payload=_demo_png_bytes(photo_title, photo_color),
                    )

        # Retire the original single pending demo title in favour of the batch below.
        Listing.objects.filter(
            poster=poster,
            title="[Seed] Pending review bedsitter",
        ).update(status=ListingStatus.ARCHIVED)

        pending_titles = (
            "Pending bedsitter near campus",
            "Pending quiet studio",
            "Pending 1BR for review",
            "Pending shared room",
            "Pending furnished bedsitter",
            "Pending 2BR walk-up",
            "Pending budget studio",
            "Pending city bedsitter",
            "Pending estate annex",
            "Pending loft studio",
            "Pending corner 1BR",
            "Pending bright bedsitter",
            "Pending student flatshare",
            "Pending ground-floor studio",
            "Pending upper 2BR",
            "Pending simple bedsitter",
            "Pending renovated studio",
            "Pending quiet 1BR",
            "Pending wide shared room",
            "Pending Westlands bedsitter",
            "Pending Kilimani studio",
            "Pending South B 1BR",
            "Pending Ruiru bedsitter",
            "Pending Thika Road studio",
            "Pending Lavington 1BR",
            "Pending Kasarani bedsitter",
            "Pending Ngong Road studio",
            "Pending Parklands 1BR",
            "Pending Syokimau bedsitter",
            "Pending Rongai studio",
        )
        pending_created_n = 0
        for i, stub in enumerate(pending_titles):
            slug = PROPERTY_SLUGS[i % len(PROPERTY_SLUGS)]
            student_mode = i % 2 == 0
            if student_mode:
                uni, meta = unis[i % len(unis)]
                location_text = meta["area"]
                lat = uni.campus_lat
                lng = uni.campus_lng
                visibility = ListingVisibility.STUDENT
                university = uni
            else:
                area, lat, lng = GENERAL_AREAS[i % len(GENERAL_AREAS)]
                location_text = area
                visibility = ListingVisibility.GENERAL
                university = None
            rent = 10000 + (i * 700)
            title = f"[Seed] {stub} ({i + 1})"
            pending, was_created = Listing.objects.get_or_create(
                poster=poster,
                title=title,
                defaults={
                    "description": (
                        f"Waiting in the admin moderation queue. Demo pending "
                        f"listing {i + 1} of {len(pending_titles)}."
                    ),
                    "property_type": types[slug],
                    "rent_ksh": rent,
                    "deposit_ksh": rent if i % 2 == 0 else None,
                    "advance_ksh": 5000 if i % 3 == 0 else None,
                    "bedrooms": BEDROOMS_BY_SLUG[slug],
                    "is_furnished": i % 3 != 0,
                    "utilities": UTIL_PATTERNS[i % len(UTIL_PATTERNS)],
                    "location_text": location_text,
                    "lat": lat,
                    "lng": lng,
                    "visibility": visibility,
                    "university": university,
                    "verification_badge": VerificationBadge.VERIFIED_POSTER,
                    "status": ListingStatus.PENDING_REVIEW,
                },
            )
            if was_created:
                created_count += 1
                pending_created_n += 1
            else:
                pending.status = ListingStatus.PENDING_REVIEW
                pending.property_type = types[slug]
                pending.rent_ksh = rent
                pending.deposit_ksh = rent if i % 2 == 0 else None
                pending.advance_ksh = 5000 if i % 3 == 0 else None
                pending.bedrooms = BEDROOMS_BY_SLUG[slug]
                pending.is_furnished = i % 3 != 0
                pending.utilities = UTIL_PATTERNS[i % len(UTIL_PATTERNS)]
                pending.location_text = location_text
                pending.lat = lat
                pending.lng = lng
                pending.visibility = visibility
                pending.university = university
                pending.verification_badge = VerificationBadge.VERIFIED_POSTER
                pending.published_at = None
                pending.save()
                updated_count += 1
            if not pending.photos.exists():
                _store_seed_photo(
                    pending,
                    sort_order=0,
                    payload=_demo_png_bytes(pending.title, COLORS[i % len(COLORS)]),
                )

        report_listing = (
            Listing.objects.filter(poster=poster, status=ListingStatus.PUBLISHED)
            .order_by("created_at")
            .first()
        )
        if report_listing and not Report.objects.filter(
            listing=report_listing,
            reporter=seeker,
            status=ReportStatus.OPEN,
        ).exists():
            Report.objects.create(
                listing=report_listing,
                reporter=seeker,
                reason=ReportReason.PAY_BEFORE_VIEWING,
                details="Demo report: poster asked for rent before a viewing.",
                status=ReportStatus.OPEN,
            )

        student_n = Listing.objects.filter(
            status=ListingStatus.PUBLISHED,
            visibility=ListingVisibility.STUDENT,
        ).count()
        general_n = Listing.objects.filter(
            status=ListingStatus.PUBLISHED,
            visibility=ListingVisibility.GENERAL,
        ).count()
        pending_n = Listing.objects.filter(
            status=ListingStatus.PENDING_REVIEW,
        ).count()
        pending_verifications = VerificationApplication.objects.filter(
            status=VerificationStatus.PENDING,
        ).count()

        # Write credentials to a 0600 file — never to stdout or logs.
        creds_path = options.get("credentials_out")
        if creds_path:
            creds_file = creds_path
            fd = os.open(creds_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        else:
            fd, creds_file = tempfile.mkstemp(prefix="nestfind-demo-creds-")
            os.chmod(creds_file, stat.S_IRUSR | stat.S_IWUSR)

        try:
            creds_content = (
                f"NESTFIND_DEMO_ADMIN_EMAIL={admin_user.email}\n"
                f"NESTFIND_DEMO_ADMIN_PASSWORD={admin_pw}\n"
                f"NESTFIND_DEMO_POSTER_EMAIL={poster.email}\n"
                f"NESTFIND_DEMO_POSTER_PASSWORD={poster_pw}\n"
                f"NESTFIND_DEMO_SCOUT_EMAIL={scout.email}\n"
                f"NESTFIND_DEMO_SCOUT_PASSWORD={scout_pw}\n"
                f"NESTFIND_DEMO_SEEKER_EMAIL={seeker.email}\n"
                f"NESTFIND_DEMO_SEEKER_PASSWORD={seeker_pw}\n"
                f"NESTFIND_DEMO_STUDENT_EMAIL={student.email}\n"
                f"NESTFIND_DEMO_STUDENT_PASSWORD={student_pw}\n"
                f"NESTFIND_DEMO_PENDING_EMAIL=demo.poster.pending@nestfind.local\n"
                f"NESTFIND_DEMO_PENDING_PASSWORD={pending_pw}\n"
                f"NESTFIND_DEMO_LETTER_EMAIL=demo.poster.letter@nestfind.local\n"
                f"NESTFIND_DEMO_LETTER_PASSWORD={letter_pw}\n"
            )
            os.write(fd, creds_content.encode())
        finally:
            os.close(fd)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {len(unis)} universities, "
                f"{PropertyType.objects.filter(is_system=True).count()} system types, "
                f"{created_count} new / {updated_count} updated listings "
                f"(published student={student_n}, general={general_n}, "
                f"pending={pending_n}, pending batch new={pending_created_n}, "
                f"verification pending={pending_verifications}). "
                f"Credentials written to: {creds_file}"
            )
        )
