"""Seed copy for public pages. Plain text only; locked rows cannot be patched."""

COPY_BLOCKS = [
    {
        "key": "landing.headline",
        "text": "Find a home near campus, or anywhere in town.",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "landing.subtitle",
        "text": (
            "Browse rooms and houses from verified posters. Students start from "
            "their university. Everyone else starts from the area."
        ),
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "landing.student_title",
        "text": "I'm a student",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "landing.student_body",
        "text": (
            "Hostels, bedsitters, and rooms near your university, from verified "
            "posters."
        ),
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "landing.home_title",
        "text": "I'm looking for a home",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "landing.home_body",
        "text": (
            "Houses and rooms across Nairobi and Kiambu, filtered to your budget."
        ),
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "landing.verified_line",
        "text": "Every listing comes from a verified poster.",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "browse.general_title",
        "text": "General browse",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "browse.general_subtitle",
        "text": "Search by location, then refine with budget and amenities.",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "browse.student_title",
        "text": "Student housing",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "browse.student_subtitle",
        "text": "Pick a university, then filter by distance and budget.",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "shared.self_serve_promise",
        "text": (
            "Every listing comes from a verified poster. If anyone asks you for "
            "money before a viewing, that breaks our rules. Report it in one tap."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "shared.scout_promise_banner",
        "text": (
            "Our promise to every scout-assisted client: you will never be asked "
            "to pay before a verified, accompanied viewing."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "shared.promise_banner",
        "text": (
            "You will never be asked to pay before a verified, accompanied viewing."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "terms.title",
        "text": "Terms of use",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "terms.intro",
        "text": (
            "Nestfind helps seekers find housing from verified posters, and "
            "optionally through a scout-assisted path. By using Nestfind you "
            "agree to use the platform honestly and not to solicit payment "
            "before a viewing."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "terms.self_serve.heading",
        "text": "Self-serve browsing",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "terms.scout.heading",
        "text": "Scout-assisted housing",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "terms.payments.heading",
        "text": "Payments in v1",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "terms.payments.body",
        "text": (
            "Scout service fees and landlord commissions may be recorded "
            "manually by Nestfind ops. Automated M-Pesa STK is not part of v1. "
            "Tenants are never charged a platform commission."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "privacy.title",
        "text": "Privacy",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "privacy.intro",
        "text": (
            "Nestfind uses the information needed to run listings, verification, "
            "and scout assistance. This page describes the current product "
            "controls; it is not a substitute for legal advice."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "privacy.store.heading",
        "text": "What we store",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "privacy.store.account",
        "text": (
            "Account identity, role, email, phone, session cookies, and "
            "password-reset records."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "privacy.store.listing",
        "text": (
            "Listing content and media, including an approximate public pin and "
            "a protected exact pin."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "privacy.store.briefs",
        "text": (
            "Housing briefs, private scout chat messages/attachments, viewing "
            "records, and stage history."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "privacy.store.identity",
        "text": (
            "Poster identity documents for verification — stored in a private "
            "vault and reviewed only by Nestfind admins. A submitted face photo "
            "is used for manual comparison with the ID; Nestfind does not use "
            "live capture, facial recognition, or a biometric vendor in v1."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "privacy.store.reports",
        "text": (
            "Reports, moderation decisions, and the minimum audit events needed "
            "to operate the service."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "privacy.sharing.heading",
        "text": "Sharing",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "privacy.sharing.body",
        "text": (
            "Public listing pages do not show poster or caretaker contact. A "
            "staff-issued, revocable grant with an expiry controls both contact "
            "and an exact pin for the authorised viewing party. Parent/guardian "
            "links are hashed capabilities and expose only a narrow read-only "
            "brief summary — never IDs, emails, chat, or payment fields. "
            "Nestfind may use OpenStreetMap only for already-coarsened public "
            "listing pins; we do not send private chat or exact viewing "
            "coordinates to a map provider."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "privacy.retention.heading",
        "text": "Retention and deletion",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "privacy.retention_body",
        "text": (
            "Verification media is retained for 90 days after a final decision. "
            "Files of removed chat messages and listing photos are deleted right "
            "away. Audit events are retained for two years. Backups may still hold "
            "copies until they expire, within 30 days."
        ),
        "locked": True,
        "max_length": 4000,
    },
    {
        "key": "privacy.erasure_sentence",
        "text": (
            "You can request authenticated account erasure from "
            "POST /api/v1/auth/erasure/ with your password. Erasure anonymises "
            "account data and retains only an expiry-dated legal hold or a "
            "minimal tombstone where required."
        ),
        "locked": True,
        "max_length": 4000,
    },
    {
        "key": "privacy.cookies.heading",
        "text": "Cookies",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "privacy.cookies.body",
        "text": (
            "Essential session cookies keep you signed in and protect account "
            "actions. They stay on whether you accept or reject the cookie "
            "banner. Analytics cookies, used to understand how the site is "
            "used, load only if you choose Accept. Your choice is stored in "
            "this browser; clear site data to see the banner again."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "privacy.contact.heading",
        "text": "Contact",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "disclaimer.title",
        "text": "Verification disclaimer",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "disclaimer.intro",
        "text": (
            "Nestfind verifies poster identity documents before listings go "
            "live. A Verified Poster badge means we reviewed ID materials — it "
            "is not a guarantee of property condition, landlord behaviour, or "
            "lease outcome. It also does not mean Nestfind performed a "
            "live-capture or liveness check."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "disclaimer.covers.heading",
        "text": "What verification covers",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "disclaimer.covers.id",
        "text": (
            "Manual poster ID and submitted face-photo comparison in Nestfind "
            "admin."
        ),
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "disclaimer.covers.student",
        "text": "Optional student verification pathways where applicable.",
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "disclaimer.covers.moderation",
        "text": "Admin moderation of listings before publish.",
        "locked": False,
        "max_length": 4000,
    },
    {
        "key": "disclaimer.promises.heading",
        "text": "Our promises",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "disclaimer.responsibility.heading",
        "text": "Your responsibility",
        "locked": False,
        "max_length": 300,
    },
    {
        "key": "disclaimer.responsibility.body",
        "text": (
            "Always attend a viewing before paying rent or deposits. Use the "
            "one-tap report control if someone asks for money before a viewing "
            "or if a listing looks fake. Nestfind may resolve reports and take "
            "listing action; we do not replace police or legal advice."
        ),
        "locked": False,
        "max_length": 4000,
    },
]

SECTIONS = [
    {
        "page": "terms",
        "heading_key": "terms.self_serve.heading",
        "sort_order": 10,
        "paragraphs": [
            {"copy_key": "shared.self_serve_promise", "style": "paragraph"},
        ],
    },
    {
        "page": "terms",
        "heading_key": "terms.scout.heading",
        "sort_order": 20,
        "paragraphs": [
            {"copy_key": "shared.scout_promise_banner", "style": "paragraph"},
            {"copy_key": "shared.promise_banner", "style": "paragraph"},
        ],
    },
    {
        "page": "terms",
        "heading_key": "terms.payments.heading",
        "sort_order": 30,
        "paragraphs": [
            {"copy_key": "terms.payments.body", "style": "paragraph"},
        ],
    },
    {
        "page": "privacy",
        "heading_key": "privacy.store.heading",
        "sort_order": 10,
        "paragraphs": [
            {"copy_key": "privacy.store.account", "style": "list"},
            {"copy_key": "privacy.store.listing", "style": "list"},
            {"copy_key": "privacy.store.briefs", "style": "list"},
            {"copy_key": "privacy.store.identity", "style": "list"},
            {"copy_key": "privacy.store.reports", "style": "list"},
        ],
    },
    {
        "page": "privacy",
        "heading_key": "privacy.sharing.heading",
        "sort_order": 20,
        "paragraphs": [
            {"copy_key": "privacy.sharing.body", "style": "paragraph"},
        ],
    },
    {
        "page": "privacy",
        "heading_key": "privacy.cookies.heading",
        "sort_order": 40,
        "paragraphs": [
            {"copy_key": "privacy.cookies.body", "style": "paragraph"},
        ],
    },
    {
        "page": "disclaimer",
        "heading_key": "disclaimer.covers.heading",
        "sort_order": 10,
        "paragraphs": [
            {"copy_key": "disclaimer.covers.id", "style": "list"},
            {"copy_key": "disclaimer.covers.student", "style": "list"},
            {"copy_key": "disclaimer.covers.moderation", "style": "list"},
        ],
    },
    {
        "page": "disclaimer",
        "heading_key": "disclaimer.promises.heading",
        "sort_order": 20,
        "paragraphs": [
            {"copy_key": "shared.self_serve_promise", "style": "paragraph"},
            {"copy_key": "shared.scout_promise_banner", "style": "paragraph"},
        ],
    },
    {
        "page": "disclaimer",
        "heading_key": "disclaimer.responsibility.heading",
        "sort_order": 30,
        "paragraphs": [
            {"copy_key": "disclaimer.responsibility.body", "style": "paragraph"},
        ],
    },
]

UTILITIES = [
    {"key": "wifi", "label": "Wi‑Fi", "sort_order": 10},
    {"key": "water", "label": "Water", "sort_order": 20},
    {"key": "power", "label": "Power", "sort_order": 30},
    {"key": "garbage", "label": "Garbage", "sort_order": 40},
]


def seed(apps, schema_editor):
    CopyBlock = apps.get_model("content", "CopyBlock")
    LegalSection = apps.get_model("content", "LegalSection")
    LegalParagraph = apps.get_model("content", "LegalParagraph")
    UtilityOption = apps.get_model("content", "UtilityOption")
    blocks = {}
    for item in COPY_BLOCKS:
        block, _created = CopyBlock.objects.get_or_create(
            key=item["key"],
            defaults={
                "text": item["text"],
                "locked": item["locked"],
                "max_length": item["max_length"],
            },
        )
        blocks[item["key"]] = block
    for item in SECTIONS:
        heading = blocks[item["heading_key"]]
        if LegalSection.objects.filter(heading=heading).exists():
            continue
        section = LegalSection.objects.create(
            page=item["page"],
            heading=heading,
            sort_order=item["sort_order"],
            removable=False,
        )
        for index, paragraph in enumerate(item["paragraphs"]):
            LegalParagraph.objects.create(
                section=section,
                copy=blocks[paragraph["copy_key"]],
                sort_order=index,
                style=paragraph["style"],
            )
    for item in UTILITIES:
        UtilityOption.objects.get_or_create(
            key=item["key"],
            defaults={"label": item["label"], "sort_order": item["sort_order"]},
        )
