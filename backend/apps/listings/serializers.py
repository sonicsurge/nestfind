from datetime import datetime
from typing import TypedDict

from django.db import transaction
from django.urls import reverse
from rest_framework import serializers
from rest_framework.exceptions import APIException

from apps.accounts.models import Role, User
from apps.core.media import (
    MediaValidationError,
    coerce_mpo_content_type,
    normalize_public_image,
    sanitise_private_image,
)
from apps.core.reservations import (
    listing_byte_reservation,
    persistence_checkpoint,
    store_reserved_upload,
)
from apps.listings.models import (
    Listing,
    ListingDisclosureGrant,
    ListingPhoto,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    Report,
    ReportReason,
    ReportStatus,
)
from apps.listings.services import (
    MODERATION_HOLD_MESSAGE,
    ModerationHeldError,
    PropertyTypeNameError,
    build_edit_snapshot,
    discard_unused_pending_types,
    move_in_total,
    public_pin_payload,
    public_text_disclosure_findings,
    publish_listing_media,
    resolve_custom_property_type,
    restore_listing_publication,
    revoke_listing_media,
    validate_custom_property_type_name,
)
from apps.universities.models import University


class ModerationHoldConflict(APIException):
    status_code = 409
    default_detail = MODERATION_HOLD_MESSAGE
    default_code = "moderation_hold"


class PropertyTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = PropertyType
        # No created_by: creator identity never reaches public or poster lists.
        fields = ("id", "name", "slug", "is_system", "status", "created_at")
        read_only_fields = fields


class ListingPhotoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = ListingPhoto
        fields = ("id", "url", "sort_order", "uploaded_at")
        read_only_fields = fields

    def get_url(self, obj: ListingPhoto) -> str:
        audience = self.context.get("photo_audience", "owner")
        if audience == "public":
            if not obj.published_image:
                return ""
            url = reverse(
                "public-listing-photo",
                kwargs={"listing_id": obj.listing_id, "photo_id": obj.id},
            )
        elif not (obj.normalized_image or obj.quarantine_image or obj.image):
            return ""
        else:
            url = reverse(
                "poster-listing-photo-preview",
                kwargs={"listing_id": obj.listing_id, "photo_id": obj.id},
            )
        # Keep the route same-origin so the Next BFF can attach its HttpOnly
        # session cookie to protected preview requests.
        return url


class ListingSerializer(serializers.ModelSerializer):
    """Owner / admin serializer — exact coords and caretaker fields."""

    photos = ListingPhotoSerializer(many=True, read_only=True)
    property_type = PropertyTypeSerializer(read_only=True)
    property_type_id = serializers.UUIDField(read_only=True)
    university_id = serializers.UUIDField(allow_null=True, read_only=True)
    poster_id = serializers.UUIDField(read_only=True)
    move_in_total = serializers.SerializerMethodField()
    pin_precision = serializers.SerializerMethodField()
    can_cancel_edit = serializers.SerializerMethodField()
    moderation_hold = serializers.SerializerMethodField()
    public_text_findings = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = (
            "id",
            "poster_id",
            "title",
            "description",
            "property_type",
            "property_type_id",
            "rent_ksh",
            "deposit_ksh",
            "advance_ksh",
            "move_in_total",
            "bedrooms",
            "is_furnished",
            "utilities",
            "location_text",
            "lat",
            "lng",
            "pin_precision",
            "caretaker_name",
            "caretaker_phone",
            "viewing_scheduled_at",
            "visibility",
            "university_id",
            "verification_badge",
            "student_eligible_override",
            "student_eligibility_reason",
            "student_eligibility_marked_at",
            "status",
            "rejection_reason",
            "can_cancel_edit",
            "moderation_hold",
            "public_text_findings",
            "photos",
            "created_at",
            "updated_at",
            "published_at",
        )
        read_only_fields = fields

    def get_move_in_total(self, obj: Listing) -> int:
        return move_in_total(obj)

    def get_pin_precision(self, obj: Listing) -> str:
        if obj.lat is None or obj.lng is None:
            return "none"
        return "exact"

    def get_moderation_hold(self, obj: Listing) -> bool:
        # Boolean only: no staff identity, source, or internal reason text.
        return obj.moderation_hold_at is not None

    def get_can_cancel_edit(self, obj: Listing) -> bool:
        if obj.moderation_hold_at is not None:
            return False
        return (
            obj.status == ListingStatus.DRAFT
            and bool(obj.edit_snapshot)
            and isinstance(obj.edit_snapshot, dict)
            and obj.edit_snapshot.get("from_status")
            in (ListingStatus.PUBLISHED, ListingStatus.ARCHIVED)
        )

    def get_public_text_findings(self, obj: Listing) -> list[dict[str, str]]:
        return public_text_disclosure_findings(obj)


class AdminListingSerializer(ListingSerializer):
    """Staff-only extension of ListingSerializer.

    Adds ``open_report_count`` sourced from a queryset annotation.  This field
    must NEVER appear on ``ListingSerializer`` itself, so poster and public
    responses never carry it (PR-9.57 scope contract).
    """

    open_report_count = serializers.IntegerField(read_only=True)

    class Meta(ListingSerializer.Meta):
        fields = ListingSerializer.Meta.fields + ("open_report_count",)
        read_only_fields = fields


class PublicListingSerializer(serializers.ModelSerializer):
    """Public browse — fuzzed pin until unlock; never includes phones."""

    photos = serializers.SerializerMethodField()
    property_type = PropertyTypeSerializer(read_only=True)
    property_type_id = serializers.UUIDField(read_only=True)
    university_id = serializers.UUIDField(allow_null=True, read_only=True)
    poster_id = serializers.UUIDField(read_only=True)
    move_in_total = serializers.SerializerMethodField()
    lat = serializers.SerializerMethodField()
    lng = serializers.SerializerMethodField()
    pin_precision = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = (
            "id",
            "poster_id",
            "title",
            "description",
            "property_type",
            "property_type_id",
            "rent_ksh",
            "deposit_ksh",
            "advance_ksh",
            "move_in_total",
            "bedrooms",
            "is_furnished",
            "utilities",
            "location_text",
            "lat",
            "lng",
            "pin_precision",
            "visibility",
            "university_id",
            "verification_badge",
            "status",
            "photos",
            "created_at",
            "updated_at",
            "published_at",
        )
        read_only_fields = fields

    def _pin(self, obj: Listing) -> dict:
        request = self.context.get("request")
        viewer = getattr(request, "user", None) if request is not None else None
        return public_pin_payload(obj, viewer)

    def get_move_in_total(self, obj: Listing) -> int:
        return move_in_total(obj)

    def get_lat(self, obj: Listing) -> float | None:
        return self._pin(obj)["lat"]

    def get_lng(self, obj: Listing) -> float | None:
        return self._pin(obj)["lng"]

    def get_pin_precision(self, obj: Listing) -> str:
        return self._pin(obj)["pin_precision"]

    def get_photos(self, obj: Listing) -> list[dict]:
        photos = [photo for photo in obj.photos.all() if photo.published_image]
        return ListingPhotoSerializer(
            photos,
            many=True,
            context={**self.context, "photo_audience": "public"},
        ).data


class ListingContactSerializer(serializers.Serializer):
    phone = serializers.CharField()
    email = serializers.EmailField()
    caretaker_name = serializers.CharField(required=False, allow_blank=True)
    caretaker_phone = serializers.CharField(required=False, allow_blank=True)
    access_expires_at = serializers.DateTimeField(required=False, allow_null=True)


class ListingApproveSerializer(serializers.Serializer):
    checklist = serializers.DictField()
    override_reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    student_eligible_override = serializers.BooleanField(required=False, allow_null=True)
    student_eligibility_reason = serializers.CharField(
        required=False, allow_blank=True, max_length=2000
    )

    def validate_checklist(self, value):
        required = {
            "photos_match_description",
            "rent_plausible",
            "location_matches_area",
            "visibility_correct",
        }
        if not required.issubset(value) or not all(value.get(key) is True for key in required):
            raise serializers.ValidationError("Complete every moderation checklist item.")
        return {key: True for key in required}

    def validate(self, attrs):
        if attrs.get("student_eligible_override") is True:
            reason = (attrs.get("student_eligibility_reason") or "").strip()
            if len(reason) < 10:
                raise serializers.ValidationError(
                    {
                        "student_eligibility_reason": (
                            "Provide a reason of at least 10 characters when marking "
                            "student eligibility."
                        )
                    }
                )
            attrs["student_eligibility_reason"] = reason
        return attrs


class DisclosureSubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "role")
        read_only_fields = fields


class DisclosureGrantSerializer(serializers.ModelSerializer):
    seeker_email = serializers.EmailField(source="seeker.email", read_only=True)
    assigned_scout_email = serializers.EmailField(
        source="assigned_scout.email", read_only=True
    )
    issued_by_email = serializers.EmailField(source="issued_by.email", read_only=True)
    revoked_by_email = serializers.EmailField(
        source="revoked_by.email", read_only=True, allow_null=True
    )
    active = serializers.BooleanField(source="is_active", read_only=True)

    class Meta:
        model = ListingDisclosureGrant
        fields = (
            "id",
            "party",
            "pair_id",
            "seeker",
            "seeker_email",
            "assigned_scout",
            "assigned_scout_email",
            "issued_by",
            "issued_by_email",
            "scheduled_for",
            "issued_at",
            "expires_at",
            "revoked_at",
            "revoked_by",
            "revoked_by_email",
            "revocation_reason",
            "active",
        )
        read_only_fields = fields


class DisclosureGrantCreateSerializer(serializers.Serializer):
    seeker_id = serializers.UUIDField()
    assigned_scout_id = serializers.UUIDField()
    scheduled_for = serializers.DateTimeField()

    def validate(self, attrs):
        try:
            seeker = User.objects.get(pk=attrs.pop("seeker_id"))
        except User.DoesNotExist as exc:
            raise serializers.ValidationError({"seeker_id": "Recipient not found."}) from exc
        try:
            assigned_scout = User.objects.get(pk=attrs.pop("assigned_scout_id"))
        except User.DoesNotExist as exc:
            raise serializers.ValidationError({"assigned_scout_id": "Scout not found."}) from exc
        if seeker.role not in (Role.SEEKER, Role.STUDENT):
            raise serializers.ValidationError({"seeker_id": "Recipient must be a Seeker or Student."})
        if assigned_scout.role != Role.SCOUT:
            raise serializers.ValidationError({"assigned_scout_id": "Assigned user must be a Scout."})
        attrs["seeker"] = seeker
        attrs["assigned_scout"] = assigned_scout
        return attrs


class DisclosureGrantRevokeSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=3, max_length=2000)


class ReportCreateSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=ReportReason.choices)
    details = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=2000
    )

    def create(self, validated_data):
        from apps.listings.services import ReportQuotaError, submit_listing_report

        try:
            return submit_listing_report(
                listing=self.context["listing"],
                reporter=self.context["request"].user,
                reason=validated_data["reason"],
                details=(validated_data.get("details") or "").strip(),
            )
        except ReportQuotaError as exc:
            raise serializers.ValidationError({"non_field_errors": [str(exc)]}) from exc


class PriorEnforcement(TypedDict):
    action: str
    created_at: datetime


class ReportSerializer(serializers.ModelSerializer):
    listing_id = serializers.UUIDField(read_only=True)
    listing_title = serializers.SerializerMethodField()
    reporter_id = serializers.SerializerMethodField()
    reporter_email = serializers.SerializerMethodField()
    subject_erased = serializers.SerializerMethodField()
    resolved_by_id = serializers.UUIDField(allow_null=True, read_only=True)
    prior_enforcement = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = (
            "id",
            "listing_id",
            "listing_title",
            "reporter_id",
            "reporter_email",
            "subject_erased",
            "reason",
            "details",
            "status",
            "resolved_by_id",
            "created_at",
            "prior_enforcement",
        )
        read_only_fields = fields

    def get_listing_title(self, obj: Report) -> str:
        return "Subject erased" if obj.listing.poster_tombstone_digest else obj.listing.title

    def get_reporter_id(self, obj: Report) -> str | None:
        return str(obj.reporter_id) if obj.reporter_id else None

    def get_reporter_email(self, obj: Report) -> str:
        # ADR-017: an erased reporter is shown as a tombstone label only.
        return obj.reporter.email if obj.reporter_id else "Reporter erased"

    def get_subject_erased(self, obj: Report) -> bool:
        return bool(obj.listing.poster_tombstone_digest)

    def get_prior_enforcement(self, obj: Report) -> list[PriorEnforcement]:
        """Moderator context only: no reporter or report-detail disclosure."""
        if not self.context.get("moderator"):
            return []
        grouped = self.context.get("prior_by_poster")
        if grouped is not None:
            return [
                {"action": item["action"], "created_at": item["created_at"]}
                for item in grouped.get(obj.listing.poster_id, [])
                if item["report_id"] != obj.id
            ][:20]
        from apps.listings.models import ReportEnforcementEvent, ReportStatus

        return list(
            ReportEnforcementEvent.objects.filter(
                report__listing__poster_id=obj.listing.poster_id,
                action__in=(ReportStatus.WARNED, ReportStatus.TAKEN_DOWN),
            )
            .exclude(report_id=obj.id)
            .order_by("-created_at")
            .values("action", "created_at")[:20]
        )


class ReportResolveSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            ReportStatus.WARNED,
            ReportStatus.TAKEN_DOWN,
            ReportStatus.DISMISSED,
            ReportStatus.RESTORED,
        ]
    )
    reason = serializers.CharField(min_length=10, max_length=2000)


class ListingWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=4000
    )
    property_type_id = serializers.UUIDField(required=False, allow_null=True)
    custom_property_type_name = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    rent_ksh = serializers.IntegerField(min_value=0)
    deposit_ksh = serializers.IntegerField(
        min_value=0, required=False, allow_null=True
    )
    advance_ksh = serializers.IntegerField(
        min_value=0, required=False, allow_null=True
    )
    bedrooms = serializers.IntegerField(min_value=0, required=False, default=0)
    is_furnished = serializers.BooleanField(required=False, default=False)
    utilities = serializers.JSONField(required=False, default=dict)
    location_text = serializers.CharField(max_length=255)
    lat = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    lng = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    caretaker_name = serializers.CharField(
        max_length=120, required=False, allow_blank=True, default=""
    )
    caretaker_phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True, default=""
    )
    viewing_scheduled_at = serializers.DateTimeField(
        required=False, allow_null=True
    )
    status = serializers.ChoiceField(
        choices=[
            ListingStatus.PUBLISHED,
            ListingStatus.ARCHIVED,
            ListingStatus.DRAFT,
        ],
        required=False,
    )
    visibility = serializers.ChoiceField(
        choices=ListingVisibility.choices,
        required=False,
        default=ListingVisibility.GENERAL,
    )
    university_id = serializers.UUIDField(required=False, allow_null=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.partial:
            for field in self.fields.values():
                field.required = False

    def validate_utilities(self, value):
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise serializers.ValidationError("utilities must be an object.")
        if len(value) > 20:
            raise serializers.ValidationError("utilities has too many keys.")
        for key, item in value.items():
            if (
                not isinstance(key, str)
                or not key
                or len(key) > 40
                or not isinstance(item, bool)
            ):
                raise serializers.ValidationError("utilities keys and values are invalid.")
        import json

        if len(json.dumps(value)) > 2000:
            raise serializers.ValidationError("utilities is too large.")
        return value

    def validate(self, attrs):
        custom_name = (attrs.get("custom_property_type_name") or "").strip()
        property_type_id = attrs.get("property_type_id")
        instance = getattr(self, "instance", None)

        type_keys_present = (
            "property_type_id" in attrs or "custom_property_type_name" in attrs
        )
        if custom_name:
            try:
                custom_name = validate_custom_property_type_name(custom_name)
            except PropertyTypeNameError as exc:
                raise serializers.ValidationError(
                    {"custom_property_type_name": str(exc)}
                ) from exc
            attrs["property_type"] = None
            attrs["custom_property_type_name"] = custom_name
        elif property_type_id:
            try:
                attrs["property_type"] = PropertyType.objects.get(pk=property_type_id)
            except PropertyType.DoesNotExist as exc:
                raise serializers.ValidationError(
                    {"property_type_id": "Unknown property type."}
                ) from exc
        elif instance is None:
            raise serializers.ValidationError(
                {
                    "property_type_id": (
                        "Provide property_type_id or custom_property_type_name."
                    )
                }
            )
        elif not type_keys_present:
            attrs["property_type"] = instance.property_type

        if "university_id" in attrs:
            university_id = attrs.get("university_id")
            if university_id:
                try:
                    attrs["university"] = University.objects.get(pk=university_id)
                except University.DoesNotExist as exc:
                    raise serializers.ValidationError(
                        {"university_id": "Unknown university."}
                    ) from exc
            else:
                attrs["university"] = None
        elif instance is not None:
            attrs["university"] = instance.university
        else:
            attrs["university"] = None

        visibility = attrs.get(
            "visibility",
            instance.visibility if instance else ListingVisibility.GENERAL,
        )
        university = attrs.get("university")
        if visibility in (ListingVisibility.STUDENT, ListingVisibility.BOTH):
            if not university:
                raise serializers.ValidationError(
                    {
                        "university_id": (
                            "Student or both visibility requires a university."
                        )
                    }
                )
        return attrs

    def _resolve_property_type(self, validated_data, user, replacing=None):
        custom_name = (
            validated_data.pop("custom_property_type_name", None) or ""
        ).strip()
        property_type = validated_data.pop("property_type", None)
        validated_data.pop("property_type_id", None)
        validated_data.pop("university_id", None)
        if custom_name:
            try:
                return resolve_custom_property_type(
                    user, custom_name, replacing=replacing
                )
            except PropertyTypeNameError as exc:
                raise serializers.ValidationError(
                    {"custom_property_type_name": str(exc)}
                ) from exc
        return property_type

    def create(self, validated_data):
        # status is always DRAFT on create; reject any client-supplied value so
        # we return 400 instead of a TypeError from a duplicate keyword argument.
        if "status" in validated_data:
            raise serializers.ValidationError(
                {"status": "Status cannot be set on create."}
            )
        user = self.context["request"].user
        university = validated_data.pop("university", None)
        property_type = self._resolve_property_type(validated_data, user)
        return Listing.objects.create(
            poster=user,
            property_type=property_type,
            university=university,
            status=ListingStatus.DRAFT,
            **validated_data,
        )

    def update(self, instance: Listing, validated_data):
        editable = instance.status in (ListingStatus.DRAFT, ListingStatus.REJECTED)
        # Published/archived: pin unlock (viewing_scheduled_at) and offline toggle only.
        if not editable:
            allowed = {"viewing_scheduled_at", "status"}
            other_keys = {
                k for k in self.initial_data.keys() if k not in allowed
            }
            if other_keys:
                raise serializers.ValidationError(
                    "Only viewing_scheduled_at and status "
                    "(published/archived/draft) can be updated on published "
                    "or archived listings."
                )
            if not (
                "viewing_scheduled_at" in self.initial_data
                or "status" in self.initial_data
            ):
                raise serializers.ValidationError(
                    "Only draft or rejected listings can be edited."
                )
            if instance.status not in (
                ListingStatus.PUBLISHED,
                ListingStatus.ARCHIVED,
            ):
                raise serializers.ValidationError(
                    "Only draft or rejected listings can be edited."
                )

            update_fields = ["updated_at"]
            previous_status = instance.status
            if "viewing_scheduled_at" in self.initial_data:
                instance.viewing_scheduled_at = validated_data.get(
                    "viewing_scheduled_at"
                )
                update_fields.append("viewing_scheduled_at")
            if "status" in self.initial_data:
                next_status = validated_data.get("status")
                allowed_next = {
                    ListingStatus.PUBLISHED,
                    ListingStatus.ARCHIVED,
                    ListingStatus.DRAFT,
                }
                if next_status not in allowed_next:
                    raise serializers.ValidationError(
                        {
                            "status": (
                                "Published or archived listings may only move "
                                "between published, archived, and draft."
                            )
                        }
                    )
                allowed_transitions = {
                    (ListingStatus.PUBLISHED, ListingStatus.ARCHIVED),
                    (ListingStatus.ARCHIVED, ListingStatus.PUBLISHED),
                    (ListingStatus.PUBLISHED, ListingStatus.DRAFT),
                    (ListingStatus.ARCHIVED, ListingStatus.DRAFT),
                }
                if instance.status == next_status:
                    pass
                elif (instance.status, next_status) in allowed_transitions:
                    if (
                        next_status == ListingStatus.DRAFT
                        and not instance.edit_snapshot
                    ):
                        instance.edit_snapshot = build_edit_snapshot(instance)
                        update_fields.append("edit_snapshot")
                    if next_status == ListingStatus.PUBLISHED:
                        try:
                            return restore_listing_publication(instance)
                        except ModerationHeldError as exc:
                            raise ModerationHoldConflict(MODERATION_HOLD_MESSAGE) from exc
                        except ValueError as exc:
                            raise serializers.ValidationError({"status": str(exc)}) from exc
                    instance.status = next_status
                    update_fields.append("status")
                else:
                    raise serializers.ValidationError(
                        {
                            "status": (
                                "Published or archived listings may only move "
                                "between published, archived, and draft."
                            )
                        }
                    )
            with transaction.atomic():
                instance.save(update_fields=update_fields)
                if instance.status != ListingStatus.PUBLISHED:
                    revoke_listing_media(instance)
                elif previous_status != ListingStatus.PUBLISHED:
                    publish_listing_media(instance)
            return instance

        user = self.context["request"].user
        instance.university = validated_data.pop("university", instance.university)

        has_type_change = (
            "property_type_id" in self.initial_data
            or "custom_property_type_name" in self.initial_data
        )
        if has_type_change:
            instance.property_type = self._resolve_property_type(
                validated_data, user, replacing=instance.property_type
            )
        else:
            validated_data.pop("property_type", None)
            validated_data.pop("property_type_id", None)
            validated_data.pop("custom_property_type_name", None)

        for field in (
            "title",
            "description",
            "rent_ksh",
            "deposit_ksh",
            "advance_ksh",
            "bedrooms",
            "is_furnished",
            "utilities",
            "location_text",
            "lat",
            "lng",
            "caretaker_name",
            "caretaker_phone",
            "viewing_scheduled_at",
            "visibility",
        ):
            if field in validated_data:
                setattr(instance, field, validated_data[field])

        if instance.status == ListingStatus.REJECTED:
            instance.status = ListingStatus.DRAFT
            instance.rejection_reason = ""
        instance.save()
        if has_type_change:
            discard_unused_pending_types(user)
        return instance


class ListingPhotoUploadSerializer(serializers.Serializer):
    image = serializers.ImageField()
    sort_order = serializers.IntegerField(min_value=0, required=False)

    def validate(self, attrs):
        try:
            # DRF/Django ImageField labels multi-picture JPEGs image/mpo (PR-9.64).
            coerce_mpo_content_type(attrs["image"])
            # Sanitise the original before storage so quarantine_image is free of
            # EXIF, GPS, XMP and JPEG COM metadata (ADR-011 PR-9.63 / NF-SEC-066).
            attrs["sanitised_original"] = sanitise_private_image(attrs["image"])
            attrs["normalized_image"] = normalize_public_image(attrs["image"])
        except MediaValidationError as exc:
            raise serializers.ValidationError({"image": str(exc)}) from exc
        return attrs

    def create(self, validated_data):
        listing: Listing = self.context["listing"]
        sanitised = validated_data["sanitised_original"]
        normalized = validated_data["normalized_image"]
        # Reserve against the sanitised original + normalized derivative sizes
        # (ADR-011 PR-9.62 / PR-9.63): the sanitised file is not necessarily
        # the same size as the raw upload.
        additional = int(getattr(sanitised, "size", 0) or 0) + int(
            getattr(normalized, "size", 0) or 0
        )
        try:
            with listing_byte_reservation(listing.poster, additional) as session:
                photo = ListingPhoto(listing=listing)
                store_reserved_upload(session, photo, "quarantine_image", sanitised)
                store_reserved_upload(session, photo, "normalized_image", normalized)
                with transaction.atomic():
                    User.objects.select_for_update().get(pk=listing.poster_id)
                    locked = Listing.objects.select_for_update().get(pk=listing.pk)
                    if locked.photos.count() >= ListingPhoto.MAX_PHOTOS:
                        raise serializers.ValidationError(
                            f"At most {ListingPhoto.MAX_PHOTOS} photos per listing."
                        )
                    persistence_checkpoint()
                    sort_order = validated_data.get("sort_order")
                    if sort_order is None:
                        sort_order = locked.photos.count()
                    photo.listing = locked
                    photo.sort_order = sort_order
                    photo.save()
                return photo
        except MediaValidationError as exc:
            raise serializers.ValidationError({"image": str(exc)}) from exc


class ListingRejectSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=3, max_length=2000)
