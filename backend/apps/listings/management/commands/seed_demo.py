from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone
from PIL import Image

from apps.accounts.models import Role, User
from apps.listings.models import (
    Listing,
    ListingPhoto,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    VerificationBadge,
)
from apps.universities.models import University


def _demo_png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (64, 64), color=(34, 139, 87)).save(buf, format="PNG")
    return buf.getvalue()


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


class Command(BaseCommand):
    help = "Seed Nairobi/Kiambu universities, property types, and published demo listings."

    def handle(self, *args, **options):
        for name in SYSTEM_PROPERTY_TYPES:
            PropertyType.objects.get_or_create(
                slug=name.lower().replace(" ", "-"),
                defaults={"name": name, "is_system": True},
            )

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
            unis.append(uni)

        poster, created = User.objects.get_or_create(
            email="demo.poster@nestfind.local",
            defaults={
                "role": Role.POSTER,
                "poster_type": "landlord",
                "is_verified_poster": True,
                "is_staff": False,
            },
        )
        if created:
            poster.set_password("DemoPoster123!")
            poster.save()
        else:
            poster.is_verified_poster = True
            poster.role = Role.POSTER
            poster.save(update_fields=["is_verified_poster", "role"])

        scout, scout_created = User.objects.get_or_create(
            email="demo.scout@nestfind.local",
            defaults={"role": Role.SCOUT, "is_staff": False},
        )
        if scout_created:
            scout.set_password("DemoScout123!")
            scout.save()
        else:
            scout.role = Role.SCOUT
            scout.save(update_fields=["role"])

        seeker, seeker_created = User.objects.get_or_create(
            email="demo.seeker@nestfind.local",
            defaults={"role": Role.SEEKER, "is_staff": False},
        )
        if seeker_created:
            seeker.set_password("DemoSeeker123!")
            seeker.save()
        else:
            seeker.role = Role.SEEKER
            seeker.save(update_fields=["role"])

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
            # Re-fetch and leave at scouting for demo UI.
            brief.refresh_from_db()
            assert brief.current_stage == ScoutStage.SCOUTING

        bedsitter = PropertyType.objects.get(slug="bedsitter")
        one_bed = PropertyType.objects.get(slug="1-bedroom")
        uon, ku = unis[0], unis[1]

        demos = [
            {
                "title": "Sunny bedsitter near UoN Main Campus",
                "description": "Self-contained bedsitter with wifi. Walking distance to Gate A.",
                "property_type": bedsitter,
                "rent_ksh": 12000,
                "deposit_ksh": 12000,
                "advance_ksh": 12000,
                "bedrooms": 0,
                "is_furnished": True,
                "utilities": {"water": True, "wifi": True, "electricity": True},
                "location_text": "Nairobi CBD / University Way",
                "lat": "-1.2805",
                "lng": "36.8170",
                "visibility": ListingVisibility.BOTH,
                "university": uon,
                "caretaker_name": "Joseph Mwangi",
                "caretaker_phone": "+254700111222",
                "viewing_scheduled_at": timezone.now(),
            },
            {
                "title": "1BR flat in Kahawa Sukari (KU)",
                "description": "Quiet 1-bedroom for students near Kenyatta University.",
                "property_type": one_bed,
                "rent_ksh": 18000,
                "deposit_ksh": 18000,
                "advance_ksh": None,
                "bedrooms": 1,
                "is_furnished": False,
                "utilities": {"water": True, "wifi": False, "electricity": True},
                "location_text": "Kahawa Sukari, Kiambu",
                "lat": "-1.1850",
                "lng": "36.9300",
                "visibility": ListingVisibility.STUDENT,
                "university": ku,
                "caretaker_name": "Ann Wanjiku",
                "caretaker_phone": "+254700333444",
                "viewing_scheduled_at": None,
            },
            {
                "title": "General bedsitter in Westlands",
                "description": "Open to all seekers. Near matatu stage.",
                "property_type": bedsitter,
                "rent_ksh": 15000,
                "deposit_ksh": None,
                "advance_ksh": 5000,
                "bedrooms": 0,
                "is_furnished": True,
                "utilities": {"water": True, "wifi": True, "electricity": True},
                "location_text": "Westlands, Nairobi",
                "lat": "-1.2670",
                "lng": "36.8110",
                "visibility": ListingVisibility.GENERAL,
                "university": None,
                "caretaker_name": "",
                "caretaker_phone": "",
                "viewing_scheduled_at": None,
            },
        ]

        created_count = 0
        for demo in demos:
            listing, was_created = Listing.objects.get_or_create(
                poster=poster,
                title=demo["title"],
                defaults={
                    **demo,
                    "status": ListingStatus.PUBLISHED,
                    "verification_badge": VerificationBadge.VERIFIED_POSTER,
                    "published_at": timezone.now(),
                },
            )
            if was_created:
                created_count += 1
                if not listing.photos.exists():
                    photo = ListingPhoto(listing=listing, sort_order=0)
                    photo.image.save(
                        "demo.png",
                        ContentFile(_demo_png_bytes()),
                        save=True,
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {len(unis)} universities, "
                f"{PropertyType.objects.filter(is_system=True).count()} system types, "
                f"{created_count} new published listings "
                f"(demo poster: {poster.email} / DemoPoster123!; "
                f"scout: {scout.email} / DemoScout123!; "
                f"seeker: {seeker.email} / DemoSeeker123!)."
            )
        )
