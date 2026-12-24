import json

from rest_framework import serializers

from apps.accounts.models import Role, User
from apps.core.fields import CheckedJSONField
from apps.listings.services import text_disclosure_findings
from apps.scouts.models import (
    GuardianUpdateCode,
    ScoutBrief,
    ScoutStage,
    ScoutStageLog,
    ViewingRecord,
)
from apps.scouts.services import (
    create_brief,
    linked_listing_payload,
    render_guardian_update,
    sanitize_public_must_haves,
)

# Categories from text_disclosure_findings that must not appear in notes.
_NOTE_BLOCKED_CATEGORIES = {"payment_instruction"}


def _bounded_must_haves(value: dict) -> dict:
    if len(value) > 20:
        raise serializers.ValidationError({"must_haves": "Too many keys."})
    cleaned = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key or len(key) > 40:
            raise serializers.ValidationError({"must_haves": "Invalid key."})
        if isinstance(item, bool) or (isinstance(item, str) and len(item) <= 80):
            cleaned[key] = item
        else:
            raise serializers.ValidationError({"must_haves": "Invalid value."})
    if len(json.dumps(cleaned)) > 2000:
        raise serializers.ValidationError({"must_haves": "Payload is too large."})
    return cleaned


class ScoutStageLogSerializer(serializers.ModelSerializer):
    updated_by_email = serializers.EmailField(
        source="updated_by.email", read_only=True, allow_null=True
    )

    class Meta:
        model = ScoutStageLog
        fields = (
            "id",
            "stage",
            "notes",
            "updated_by",
            "updated_by_email",
            "created_at",
        )
        read_only_fields = fields


class ViewingRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = ViewingRecord
        fields = (
            "id",
            "listing_id",
            "status",
            "scheduled_for",
            "attended_at",
            "completed_at",
            "client_confirmed_at",
            "staff_override_at",
            "evidence_note",
            "created_at",
        )
        read_only_fields = fields


class ScoutBriefSerializer(serializers.ModelSerializer):
    client_email = serializers.EmailField(source="client.email", read_only=True)
    assigned_scout_email = serializers.EmailField(
        source="assigned_scout.email", read_only=True, allow_null=True
    )
    stage_logs = ScoutStageLogSerializer(many=True, read_only=True)
    viewings = ViewingRecordSerializer(many=True, read_only=True)
    payment_allowed = serializers.BooleanField(read_only=True)
    linked_listing = serializers.SerializerMethodField()

    class Meta:
        model = ScoutBrief
        fields = (
            "id",
            "client",
            "client_email",
            "assigned_scout",
            "assigned_scout_email",
            "budget_min_ksh",
            "budget_max_ksh",
            "preferred_areas",
            "must_haves",
            "move_in_date",
            "current_stage",
            "payment_allowed",
            "linked_listing",
            "stage_logs",
            "viewings",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "client",
            "client_email",
            "assigned_scout",
            "assigned_scout_email",
            "current_stage",
            "service_fee_quoted_ksh",
            "service_fee_paid",
            "lease_confirmed",
            "commission_amount_ksh",
            "commission_paid",
            "payment_allowed",
            "linked_listing",
            "stage_logs",
            "viewings",
            "created_at",
            "updated_at",
        )

    def get_linked_listing(self, obj: ScoutBrief) -> dict | None:
        return linked_listing_payload(obj.must_haves or {}, self.context.get("request"))


class AdminScoutBriefSerializer(ScoutBriefSerializer):
    """Financial fields are restricted to the administrator projection."""

    class Meta(ScoutBriefSerializer.Meta):
        fields = ScoutBriefSerializer.Meta.fields + (
            "service_fee_quoted_ksh",
            "service_fee_paid",
            "lease_confirmed",
            "commission_amount_ksh",
            "commission_paid",
        )
        read_only_fields = fields


class ScoutBriefCreateSerializer(serializers.Serializer):
    budget_min_ksh = serializers.IntegerField(min_value=0)
    budget_max_ksh = serializers.IntegerField(min_value=0)
    preferred_areas = serializers.CharField(max_length=500)
    must_haves = CheckedJSONField(required=False, default=dict)
    move_in_date = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        if attrs["budget_max_ksh"] < attrs["budget_min_ksh"]:
            raise serializers.ValidationError(
                {"budget_max_ksh": "Must be greater than or equal to budget_min_ksh."}
            )
        must_haves = attrs.get("must_haves")
        if must_haves is None:
            attrs["must_haves"] = {}
        elif not isinstance(must_haves, dict):
            raise serializers.ValidationError({"must_haves": "Must be a JSON object."})
        else:
            attrs["must_haves"] = _bounded_must_haves(must_haves)
        return attrs

    def create(self, validated_data):
        client = self.context["request"].user
        return create_brief(client=client, validated_data=validated_data)


class ScoutStageUpdateSerializer(serializers.Serializer):
    stage = serializers.ChoiceField(choices=ScoutStage.choices)
    # Explicit 2,000-character bound (ADR-010).
    notes = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=2000
    )
    guardian_update = serializers.ChoiceField(
        choices=GuardianUpdateCode.choices, required=False
    )

    def validate_notes(self, value: str) -> str:
        # Reject notes that contain payment instructions.
        if value and value.strip():
            findings = text_disclosure_findings({"notes": value})
            blocked = [
                f["category"]
                for f in findings
                if f["category"] in _NOTE_BLOCKED_CATEGORIES
            ]
            if blocked:
                raise serializers.ValidationError(
                    "Scout notes must not contain payment instructions. "
                    "Direct the client to the Nestfind dashboard instead."
                )
        return value

    def validate(self, attrs):
        unexpected = set(self.initial_data) - {"stage", "notes", "guardian_update"}
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "This field is not allowed for scout stage updates."
                    for field in unexpected
                }
            )
        if "guardian_note" in self.initial_data:
            raise serializers.ValidationError(
                {
                    "guardian_note": (
                        "Free-text guardian notes are retired; use guardian_update codes."
                    )
                }
            )
        return attrs


class AssignScoutSerializer(serializers.Serializer):
    scout_id = serializers.UUIDField()

    def validate_scout_id(self, value):
        try:
            scout = User.objects.get(pk=value)
        except User.DoesNotExist as exc:
            raise serializers.ValidationError("Scout not found.") from exc
        if scout.role != Role.SCOUT:
            raise serializers.ValidationError("User is not a scout.")
        self.context["scout"] = scout
        return value


class AdminFinanceReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=10, max_length=2000)


class ServiceFeeQuoteSerializer(AdminFinanceReasonSerializer):
    amount = serializers.IntegerField(min_value=0)


class CommissionAmountSerializer(AdminFinanceReasonSerializer):
    amount = serializers.IntegerField(min_value=1)


class ViewingScheduleSerializer(serializers.Serializer):
    listing_id = serializers.UUIDField()
    scheduled_for = serializers.DateTimeField()


class ViewingAttendanceSerializer(serializers.Serializer):
    evidence_note = serializers.CharField(min_length=10, max_length=2000)


class ViewingStaffOverrideSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=20, max_length=2000)


class PublicShareStageNoteSerializer(serializers.Serializer):
    stage = serializers.CharField()
    notes = serializers.CharField()
    created_at = serializers.DateTimeField()


class PublicBriefShareSerializer(serializers.Serializer):
    """Read-only parent/guardian payload — no IDs, emails, or payment internals."""

    current_stage = serializers.CharField()
    budget_min_ksh = serializers.IntegerField()
    budget_max_ksh = serializers.IntegerField()
    preferred_areas = serializers.CharField()
    must_haves = serializers.JSONField()
    move_in_date = serializers.DateField(allow_null=True)
    linked_listing = serializers.DictField(allow_null=True)
    scout = serializers.DictField()
    guardian_update = serializers.CharField(allow_blank=True)
    guardian_update_text = serializers.CharField(allow_blank=True)
    expires_at = serializers.DateTimeField(allow_null=True)

    @staticmethod
    def from_brief(brief: ScoutBrief, request=None) -> dict:
        scout_payload = {"display_name": None, "photo_url": None}
        if brief.assigned_scout_id and brief.assigned_scout:
            email = brief.assigned_scout.email or ""
            local = email.split("@", 1)[0].strip() if email else ""
            scout_payload["display_name"] = local or "Assigned scout"

        code = (brief.guardian_update_code or "").strip()
        rendered = ""
        if code:
            try:
                rendered = render_guardian_update(code)
            except ValueError:
                code = ""
                rendered = ""

        raw_must = brief.must_haves or {}
        return {
            "current_stage": brief.current_stage,
            "budget_min_ksh": brief.budget_min_ksh,
            "budget_max_ksh": brief.budget_max_ksh,
            "preferred_areas": (brief.preferred_areas or "")[:500],
            "must_haves": sanitize_public_must_haves(raw_must),
            "move_in_date": brief.move_in_date,
            "linked_listing": linked_listing_payload(raw_must, request),
            "scout": scout_payload,
            "guardian_update": code,
            "guardian_update_text": rendered,
            "expires_at": brief.share_expires_at,
        }


class BriefShareLinkSerializer(serializers.Serializer):
    token = serializers.CharField()
    url = serializers.URLField()
    expires_at = serializers.DateTimeField()
