"""Describes every API operation for the generated reference.

Loaded only with config.openapi_settings. The generator stops if a route is
missing here, so a new endpoint cannot ship without documentation.
"""

from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)
from rest_framework import serializers as s
from rest_framework.permissions import AllowAny

from apps.accounts import security_admin_views as security
from apps.accounts import serializers as account_s
from apps.accounts import views as account
from apps.content import views as content
from apps.core import views as core
from apps.listings import serializers as listing_s
from apps.listings import views as listing
from apps.listings.models import ReportStatus, VerificationBadge
from apps.scouts import chat_serializers as chat_s
from apps.scouts import chat_views as chat
from apps.scouts import serializers as scout_s
from apps.scouts import views as scout
from apps.scouts.models import ScoutStage, ViewingStatus
from apps.universities import serializers as university_s
from apps.universities import views as university
from apps.verification import admin_serializers as review_s
from apps.verification import admin_views as review
from apps.verification import serializers as verification_s
from apps.verification import views as verification
from apps.verification.models import VerificationStatus


class BearerAuth(OpenApiAuthenticationExtension):
    target_class = "apps.accounts.authentication.VersionedJWTAuthentication"
    name = "bearerAuth"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}


ACCESS = {
    "IsAdminUser": "staff",
    "IsPoster": "posters",
    "IsVerifiedPoster": "posters who passed the ID check",
    "IsScout": "scouts",
    "IsSeekerOrStudent": "seekers and students",
}

Detail = inline_serializer("Detail", {"detail": s.CharField()})
SignedOut = inline_serializer("SignedOut", {
    "detail": s.CharField(),
    "code": s.CharField(required=False),
    "messages": s.ListField(child=s.DictField(), required=False),
})
INVALID = OpenApiResponse(
    {
        "type": "object",
        "additionalProperties": {
            "oneOf": [
                {"type": "string"},
                {"type": "array", "items": {}},
                {"type": "object"},
            ]
        },
    },
    description="Invalid input: messages per field, or one `detail` message.",
)
ERRORS = {
    400: INVALID,
    401: OpenApiResponse(SignedOut, description="Not signed in, or the session ended."),
    403: OpenApiResponse(Detail, description="Signed in, but not allowed."),
    404: OpenApiResponse(Detail, description="Not found, or not yours to see."),
    409: OpenApiResponse(Detail, description="Conflicts with the current state."),
    429: OpenApiResponse(Detail, description="Too many requests. Try again later."),
    503: OpenApiResponse(Detail, description="Temporarily unavailable."),
}
NO_CONTENT = OpenApiResponse(description="Done. No body.")
_described: set[tuple[type, str]] = set()


def op(view, method, tag, summary, *, body=None, ok=None, status=200, errors=(),
       query=(), note="", operation_id=None, media=None):
    """Describe one operation. Access and rate-limit answers come from the view."""
    permissions = view.permission_classes
    public = not permissions or AllowAny in permissions
    codes = set(errors)
    lines = [note] if note else []
    if public:
        lines.append("**Access:** public.")
    else:
        codes.add(401)
        roles = [ACCESS[p.__name__] for p in permissions if p.__name__ in ACCESS]
        if roles:
            codes.add(403)
        lines.append(f"**Access:** {' and '.join(roles) or 'any signed-in user'}.")
    if view.throttle_classes:
        codes.add(429)
    success = (status, media) if media else status
    responses = {success: ok if ok is not None else NO_CONTENT}
    responses |= {code: ERRORS[code] for code in sorted(codes)}
    schema = extend_schema(
        tags=[tag],
        summary=summary,
        description="\n\n".join(lines),
        request=body,
        responses=responses,
        parameters=list(query),
        operation_id=operation_id,
        **({"auth": []} if public else {}),
    )
    extend_schema_view(**{method: schema})(view)
    _described.add((view, method))


def require_every_operation(endpoints):
    """drf-spectacular hook: refuse to generate an incomplete reference."""
    kept = [e for e in endpoints if e[0].startswith("/api/v1/")]
    missing = [
        f"{method} {path}"
        for path, _, method, callback in kept
        if (callback.cls, method.lower()) not in _described
    ]
    if missing:
        raise RuntimeError(f"Describe these in config/openapi.py: {missing}")
    return kept


def q(name, kind, text, **extra):
    return OpenApiParameter(name, kind, OpenApiParameter.QUERY, description=text, **extra)


def page_of(serializer, name):
    return inline_serializer(
        name,
        {
            "count": s.IntegerField(),
            "page": s.IntegerField(),
            "page_size": s.IntegerField(),
            "results": serializer(many=True),
        },
    )


def file(text):
    return OpenApiResponse(OpenApiTypes.BINARY, description=text)


INT, STR, UUID, BOOL = OpenApiTypes.INT, OpenApiTypes.STR, OpenApiTypes.UUID, OpenApiTypes.BOOL
PAGE = [q("page", INT, "Page number, from 1."), q("page_size", INT, "Results per page, up to 50.")]

# --- Browse -----------------------------------------------------------------

Utility = inline_serializer(
    "Utility",
    {"key": s.CharField(), "label": s.CharField(), "sort_order": s.IntegerField()},
)


def copy_fields():
    # New fields each time: building a serializer empties the dict it is given.
    return {
        "key": s.CharField(),
        "text": s.CharField(),
        "locked": s.BooleanField(),
        "max_length": s.IntegerField(),
    }


CopyBlock = inline_serializer("CopyBlock", copy_fields())
LegalSection = inline_serializer("LegalSection", {
    "id": s.UUIDField(),
    "page": s.CharField(),
    "heading_key": s.CharField(),
    "heading": s.CharField(),
    "heading_locked": s.BooleanField(),
    "heading_max_length": s.IntegerField(),
    "sort_order": s.IntegerField(),
    "removable": s.BooleanField(),
    "paragraphs": inline_serializer(
        "LegalParagraph",
        copy_fields() | {"style": s.CharField(), "sort_order": s.IntegerField()},
        many=True,
    ),
})

op(listing.PublicListingListView, "get", "Browse", "Search published listings",
   ok=page_of(listing_s.PublicListingSerializer, "PublicListingPage"), errors=[400],
   note="Map pins are approximate, unless you hold a disclosure grant for the listing. "
        "Contact details are never included.",
   operation_id="listings_list",
   query=[
       q("mode", STR, "Audience.", enum=["student", "general"]),
       q("university_id", UUID, "Listings linked to this university."),
       q("location", STR, "Text to find in the area name."),
       q("budget_min", INT, "Lowest monthly rent, in KSh."),
       q("budget_max", INT, "Highest monthly rent, in KSh."),
       q("property_type", STR, "Property type ID or slug."),
       q("bedrooms", INT, "Exact number of bedrooms."),
       q("furnished", BOOL, "Furnished or unfurnished only."),
       q("utilities", STR, "Utility key. Repeat to require several.", many=True),
       q("verification_badge", STR, "Trust badge.", enum=VerificationBadge.values),
       q("max_distance_km", OpenApiTypes.DECIMAL,
         "Distance from the campus, 0 to 100. Needs `university_id`."),
       *PAGE,
   ])
op(listing.PublicListingDetailView, "get", "Browse", "Read one published listing",
   ok=listing_s.PublicListingSerializer, errors=[404])
op(listing.PublicListingPhotoView, "get", "Browse", "Get a listing photo",
   media="image/jpeg", ok=file("A cleaned copy of the photo, without metadata."), errors=[404])
op(listing.PublicListingContactView, "get", "Browse", "Read a listing's contact details",
   ok=listing_s.ListingContactSerializer, errors=[403, 404],
   note="Needs an active disclosure grant, unless you are staff or the owner. "
        "Every attempt is recorded, including refused ones.")
op(listing.PublicListingReportView, "post", "Browse", "Report a listing",
   body=listing_s.ReportCreateSerializer, ok=listing_s.ReportSerializer, status=201,
   errors=[400, 404])
op(listing.PropertyTypeListView, "get", "Browse", "List approved property types",
   ok=listing_s.PropertyTypeSerializer(many=True))
op(university.UniversityListView, "get", "Browse", "List active universities",
   ok=university_s.UniversitySerializer(many=True))
op(content.PublicContentView, "get", "Browse", "Read editable site text and utilities",
   ok=inline_serializer("PublicContent", {
       "blocks": type(CopyBlock)(many=True),
       "sections": type(LegalSection)(many=True),
       "utilities": type(Utility)(many=True),
   }))
op(scout.PublicBriefShareView, "get", "Browse", "Open a guardian share link",
   ok=scout_s.PublicBriefShareSerializer, errors=[404],
   note="A read-only summary for a parent or guardian. Links expire and can be revoked.")

# --- Account ----------------------------------------------------------------

op(account.RegisterView, "post", "Account", "Create an account",
   body=account_s.RegisterSerializer, ok=Detail, status=202, errors=[400],
   note="Gives the same answer for new and existing emails, so it never reveals "
        "who has an account.")
op(account.LoginView, "post", "Account", "Sign in",
   body=account_s.LoginSerializer,
   ok=inline_serializer("LoginResult", {
       "access": s.CharField(), "refresh": s.CharField(), "user": account_s.UserSerializer(),
   }),
   errors=[400],
   note="Limited per IP address and per account. The web app moves both tokens into "
        "`HttpOnly` cookies and returns only `user` to the browser.")
op(account.RefreshView, "post", "Account", "Renew a session",
   body=inline_serializer("Refresh", {"refresh": s.CharField()}),
   ok=inline_serializer("RefreshResult", {"access": s.CharField(), "refresh": s.CharField()}),
   errors=[400, 401], note="Each refresh token works once.")
op(account.LogoutView, "post", "Account", "Sign out everywhere",
   body=inline_serializer("Logout", {"refresh": s.CharField(required=False)}),
   status=204, note="Ends every session of the account.")
op(account.MeView, "get", "Account", "Read your own account", ok=account_s.UserSerializer)
op(account.PasswordResetRequestView, "post", "Account", "Request a password reset email",
   body=account_s.PasswordResetRequestSerializer, ok=Detail, errors=[400],
   note="Gives the same answer whether or not the account exists.")
op(account.PasswordResetConfirmView, "post", "Account", "Set a new password",
   body=account_s.PasswordResetConfirmSerializer,
   ok=inline_serializer("PasswordResetResult", {
       "detail": s.CharField(), "login_grace": s.CharField(allow_null=True),
   }),
   errors=[400], note="Ends every session of the account.")
op(account.ErasureView, "post", "Account", "Erase your account",
   body=account_s.ErasureSerializer, status=204, errors=[400, 409],
   note="Removes personal data. Reports and audit records are kept for two years "
        "under an anonymous reference (ADR-017).")

# --- Poster -----------------------------------------------------------------

op(verification.VerificationApplyView, "post", "Poster", "Send ID documents for review",
   body=verification_s.VerificationApplySerializer,
   ok=inline_serializer("VerificationSubmitted", {
       "id": s.UUIDField(), "status": s.ChoiceField(VerificationStatus.choices),
       "has_approval_letter": s.BooleanField(),
   }),
   status=201, errors=[400, 503],
   note="Documents go to private storage that no public address can reach.")
op(verification.VerificationStatusView, "get", "Poster", "Check your verification",
   ok=verification_s.VerificationStatusSerializer)
op(listing.PosterPropertyTypeListView, "get", "Poster", "List property types you can use",
   ok=listing_s.PropertyTypeSerializer(many=True))
op(listing.PosterListingListCreateView, "get", "Poster", "List your listings",
   ok=listing_s.ListingSerializer(many=True), operation_id="poster_listings_list")
op(listing.PosterListingListCreateView, "post", "Poster", "Create a draft listing",
   body=listing_s.ListingWriteSerializer, ok=listing_s.ListingSerializer, status=201,
   errors=[400])
op(listing.PosterListingDetailView, "get", "Poster", "Read one of your listings",
   ok=listing_s.ListingSerializer, errors=[404])
op(listing.PosterListingDetailView, "patch", "Poster", "Edit a listing",
   body=listing_s.ListingWriteSerializer(partial=True), ok=listing_s.ListingSerializer,
   errors=[400, 404])
op(listing.PosterListingPhotoView, "post", "Poster", "Upload a listing photo",
   body=listing_s.ListingPhotoUploadSerializer, ok=listing_s.ListingPhotoSerializer,
   status=201, errors=[400, 404, 503],
   note="Needs a verified account. Hidden data, such as GPS location, is removed.")
op(listing.PosterListingPhotoPreviewView, "get", "Poster", "Preview an unpublished photo",
   media="image/jpeg", ok=file("The photo, for its owner or staff."), errors=[404])
op(listing.PosterListingSubmitView, "post", "Poster", "Send a listing for review",
   ok=listing_s.ListingSerializer, errors=[400, 404])
op(listing.PosterListingCancelEditView, "post", "Poster", "Undo an edit and republish",
   ok=listing_s.ListingSerializer, errors=[400, 404, 409],
   note="Refused with 409 while a moderation hold is active.")

# --- Seeker -----------------------------------------------------------------

Brief = scout_s.ScoutBriefSerializer
Viewing = inline_serializer("ViewingState", {
    "id": s.UUIDField(), "status": s.ChoiceField(ViewingStatus.choices),
})

op(scout.SeekerBriefListCreateView, "get", "Seeker", "List your briefs",
   ok=Brief(many=True), operation_id="seeker_briefs_list")
op(scout.SeekerBriefListCreateView, "post", "Seeker", "Submit a housing brief",
   body=scout_s.ScoutBriefCreateSerializer, ok=Brief, status=201, errors=[400])
op(scout.SeekerBriefDetailView, "get", "Seeker", "Follow one brief", ok=Brief, errors=[404])
op(scout.SeekerBriefShareView, "post", "Seeker", "Create or replace a guardian link",
   ok=scout_s.BriefShareLinkSerializer, errors=[404],
   note="The link is shown once. A new link cancels the old one.")
op(scout.SeekerBriefShareView, "delete", "Seeker", "Revoke the guardian link",
   status=204, errors=[404])
op(scout.SeekerViewingConfirmView, "post", "Seeker", "Confirm that a viewing happened",
   ok=inline_serializer("ViewingConfirmed", {
       "id": s.UUIDField(), "status": s.ChoiceField(ViewingStatus.choices),
       "confirmed": s.BooleanField(),
   }),
   errors=[400, 404])

# --- Scout ------------------------------------------------------------------

op(scout.ScoutBriefListView, "get", "Scout", "List briefs assigned to you",
   ok=Brief(many=True),
   query=[q("stage", STR, "Only briefs at this stage.", enum=ScoutStage.values)])
op(scout.ScoutBriefStageUpdateView, "patch", "Scout", "Move a brief to its next stage",
   body=scout_s.ScoutStageUpdateSerializer, ok=Brief, errors=[400, 404])
op(scout.ScoutViewingCreateView, "post", "Scout", "Schedule a viewing",
   body=scout_s.ViewingScheduleSerializer,
   ok=inline_serializer("ViewingScheduled", {
       "id": s.UUIDField(), "status": s.ChoiceField(ViewingStatus.choices),
       "listing_id": s.UUIDField(), "scheduled_for": s.DateTimeField(),
   }),
   status=201, errors=[400, 404])
op(scout.ScoutViewingAttendView, "post", "Scout", "Record that you attended a viewing",
   body=scout_s.ViewingAttendanceSerializer, ok=Viewing, errors=[400, 404],
   note="The client confirms separately. Both are needed to complete the viewing.")

# --- Chat -------------------------------------------------------------------

op(chat.BriefChatView, "get", "Chat", "Read messages",
   ok=chat_s.ChatMessageSerializer(many=True), errors=[400, 404],
   note="A newly assigned scout sees messages only from their assignment date.",
   operation_id="briefs_chat_list",
   query=[q("after", UUID, "Only messages after this one."),
          q("limit", INT, "How many messages to return, up to 100.")])
op(chat.BriefChatView, "post", "Chat", "Send a message, location or file",
   body={"application/json": chat_s.ChatTextCreateSerializer,
         "multipart/form-data": chat_s.ChatAttachmentCreateSerializer},
   ok=chat_s.ChatMessageSerializer, status=201, errors=[400, 404, 503])
op(chat.BriefChatFileView, "get", "Chat", "Download an attachment",
   media="application/octet-stream", ok=file("The file."), errors=[404])

# --- Staff: trust -----------------------------------------------------------

TRUST = "Staff: trust"
Application = review_s.AdminVerificationDetailSerializer
Grant = listing_s.DisclosureGrantSerializer

op(review.AdminPendingVerificationListView, "get", TRUST, "List waiting applications",
   ok=review_s.AdminVerificationListSerializer(many=True))
op(review.AdminVerificationDetailView, "get", TRUST, "Read an application",
   ok=Application, errors=[404])
op(review.AdminVerificationFileView, "get", TRUST, "Open an identity document",
   media="application/octet-stream", ok=file("The document. Never cached."), errors=[404],
   note="`field` is `id_front`, `id_back`, `selfie` or `approval_letter`. "
        "Every attempt is recorded.")
op(review.AdminVerificationApproveView, "post", TRUST, "Approve an application",
   body=review_s.AdminVerificationApproveSerializer, ok=Application, errors=[400, 404])
op(review.AdminVerificationRejectView, "post", TRUST, "Reject an application",
   body=review_s.AdminVerificationRejectSerializer, ok=Application, errors=[400, 404])
op(review.AdminVerificationRevokeView, "post", TRUST, "Revoke a past approval",
   body=review_s.AdminVerificationRevokeSerializer, ok=Application, errors=[400, 404],
   note="Also unpublishes the poster's listings.")
op(listing.AdminPendingListingListView, "get", TRUST, "List listings waiting for review",
   ok=listing_s.AdminListingSerializer(many=True))
op(listing.AdminPublishedListingListView, "get", TRUST, "Find a published listing",
   ok=listing_s.ListingSerializer(many=True),
   query=[q("query", STR, "Text to find in the title.")])
op(listing.AdminListingDetailView, "get", TRUST, "Read any listing",
   ok=listing_s.ListingSerializer, errors=[404])
op(listing.AdminListingApproveView, "post", TRUST, "Approve and publish a listing",
   body=listing_s.ListingApproveSerializer, ok=listing_s.ListingSerializer, errors=[400, 404],
   note="Needs a completed checklist. Contact details found in public text also need "
        "a written reason.")
op(listing.AdminListingRejectView, "post", TRUST, "Reject a listing",
   body=listing_s.ListingRejectSerializer, ok=listing_s.ListingSerializer, errors=[400, 404])
op(listing.AdminDisclosureSubjectSearchView, "get", TRUST, "Find people for a disclosure grant",
   ok=listing_s.DisclosureSubjectSerializer(many=True), errors=[400],
   query=[q("query", STR, "At least 3 characters of the email.", required=True),
          q("role", STR, "Limit by role.", enum=["recipient", "seeker", "student", "scout"])])
op(listing.AdminListingDisclosureGrantView, "get", TRUST, "List a listing's disclosure grants",
   ok=Grant(many=True), errors=[404])
op(listing.AdminListingDisclosureGrantView, "post", TRUST, "Grant access to contact details",
   body=listing_s.DisclosureGrantCreateSerializer, ok=Grant(many=True), status=201,
   errors=[400, 404],
   note="Creates one grant for the seeker and one for the scout. Each expires after "
        "seven days and can be revoked alone.")
op(listing.AdminDisclosureGrantRevokeView, "post", TRUST, "Revoke a disclosure grant",
   body=listing_s.DisclosureGrantRevokeSerializer, ok=Grant, errors=[400, 404])
op(listing.AdminReportListView, "get", TRUST, "List reports",
   ok=page_of(listing_s.ReportSerializer, "ReportPage"), errors=[400],
   query=[q("status", STR, "Only reports with this status.", enum=ReportStatus.values), *PAGE])
op(listing.AdminReportResolveView, "post", TRUST, "Decide on a report",
   body=listing_s.ReportResolveSerializer, ok=listing_s.ReportSerializer, errors=[400, 404],
   note="Taking a listing down sets a hold that only staff can clear.")
op(security.LoginCapListView, "get", TRUST, "List accounts under password attack",
   ok=inline_serializer("LoginCapList", {
       "results": inline_serializer("LoginCap", {
           "key_prefix": s.CharField(),
           "first_seen": s.DateTimeField(),
           "last_seen": s.DateTimeField(),
           "count": s.IntegerField(),
           "backoff_s": s.IntegerField(),
           "window_ends_at": s.DateTimeField(),
           "registered": s.BooleanField(),
           "expires_at": s.DateTimeField(),
       }, many=True),
   }),
   errors=[503], note="Accounts appear as short anonymous keys, never as emails.")
op(security.LoginCapLookupView, "post", TRUST, "Check whether one account is locked out",
   body=security.LoginCapLookupSerializer,
   ok=inline_serializer("LoginCapState", {
       "key_prefix": s.CharField(), "at_cap": s.BooleanField(),
   }),
   errors=[400, 503])

# --- Staff: briefs ----------------------------------------------------------

BRIEFS = "Staff: briefs"
AdminBrief = scout_s.AdminScoutBriefSerializer
Reason = scout_s.AdminFinanceReasonSerializer

op(scout.AdminBriefListView, "get", BRIEFS, "List all briefs", ok=AdminBrief(many=True))
op(scout.AdminUnassignedBriefListView, "get", BRIEFS, "List briefs without a scout",
   ok=AdminBrief(many=True))
op(scout.AdminScoutListView, "get", BRIEFS, "List active scouts",
   ok=inline_serializer("ScoutAccount", {"id": s.UUIDField(), "email": s.EmailField()},
                        many=True))
op(scout.AdminAssignScoutView, "post", BRIEFS, "Assign or replace a scout",
   body=scout_s.AssignScoutSerializer, ok=Brief, errors=[400, 404],
   note="Replacing a scout ends the previous scout's access at once.")
op(scout.AdminViewingOverrideCompleteView, "post", BRIEFS, "Complete a viewing for the client",
   body=scout_s.ViewingStaffOverrideSerializer, ok=Viewing, errors=[400, 404])
for view, summary, body, note in (
    (scout.AdminQuoteServiceFeeView, "Quote the service fee",
     scout_s.ServiceFeeQuoteSerializer, ""),
    (scout.AdminMarkServiceFeePaidView, "Record the service fee as paid", Reason,
     "Refused until a viewing is complete."),
    (scout.AdminReverseServiceFeePaidView, "Undo a service fee payment", Reason, ""),
    (scout.AdminConfirmLeaseView, "Confirm that a lease was signed", Reason, ""),
    (scout.AdminReverseLeaseView, "Undo a lease confirmation", Reason, ""),
    (scout.AdminSetCommissionAmountView, "Set the landlord commission",
     scout_s.CommissionAmountSerializer, ""),
    (scout.AdminClearCommissionAmountView, "Clear the landlord commission", Reason, ""),
    (scout.AdminMarkCommissionPaidView, "Record the commission as paid", Reason, ""),
    (scout.AdminReverseCommissionPaidView, "Undo a commission payment", Reason, ""),
):
    op(view, "post", BRIEFS, summary, body=body, ok=AdminBrief, errors=[400, 404],
       note=f"{note} The reason is kept in the audit log.".strip())

# --- Staff: site ------------------------------------------------------------

SITE = "Staff: site"
PropertyType = listing_s.PropertyTypeSerializer

op(content.AdminCopyBlockView, "patch", SITE, "Edit a text block",
   body=inline_serializer("CopyBlockWrite", {"text": s.CharField()}), ok=CopyBlock,
   errors=[400, 404], note="Locked safety text cannot be changed.")
op(content.AdminLegalSectionListView, "post", SITE, "Add a section to a legal page",
   body=inline_serializer("LegalSectionWrite", {
       "page": s.ChoiceField(sorted(content.LEGAL_PAGES)),
       "heading": s.CharField(max_length=content.HEADING_MAX),
       "body": s.CharField(max_length=content.BODY_MAX),
   }),
   ok=LegalSection, status=201, errors=[400])
op(content.AdminLegalSectionDetailView, "delete", SITE, "Remove an added section",
   status=204, errors=[404])
op(content.AdminUtilityCreateView, "post", SITE, "Add a utility",
   body=inline_serializer("UtilityWrite", {"label": s.CharField(max_length=80)}),
   ok=Utility, status=201, errors=[400])
op(university.AdminUniversityListCreateView, "get", SITE, "List all universities",
   ok=university_s.UniversitySerializer(many=True))
op(university.AdminUniversityListCreateView, "post", SITE, "Add a university",
   body=university_s.UniversityWriteSerializer, ok=university_s.UniversitySerializer,
   status=201, errors=[400])
op(university.AdminUniversityDetailView, "patch", SITE, "Edit a university",
   body=university_s.UniversityWriteSerializer(partial=True),
   ok=university_s.UniversitySerializer, errors=[400, 404])
op(listing.AdminPropertyTypeCreateView, "post", SITE, "Add a property type",
   body=inline_serializer("PropertyTypeWrite", {"name": s.CharField(max_length=100)}),
   ok=PropertyType, status=201, errors=[400])
op(listing.AdminPendingPropertyTypeListView, "get", SITE, "List suggested property types",
   ok=PropertyType(many=True))
op(listing.AdminPropertyTypeApproveView, "post", SITE, "Approve a suggested property type",
   ok=PropertyType, errors=[400, 404])
op(listing.AdminPropertyTypeRejectView, "post", SITE, "Reject a suggested property type",
   ok=PropertyType, errors=[400, 404])

# --- System -----------------------------------------------------------------

op(core.HealthView, "get", "System", "Check that the API is up",
   ok=inline_serializer("Health", {"status": s.CharField()}))
