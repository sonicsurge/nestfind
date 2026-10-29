import re

from rest_framework import serializers

from apps.accounts.models import Role, User
from apps.scouts.models import ScoutBrief, ScoutStage, ScoutStageLog
from apps.scouts.services import (
    create_brief,
    linked_listing_payload,
    sanitize_public_must_haves,
)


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


class ScoutBriefSerializer(serializers.ModelSerializer):
    client_email = serializers.EmailField(source="client.email", read_only=True)
    assigned_scout_email = serializers.EmailField(
        source="assigned_scout.email", read_only=True, allow_null=True
    )
    stage_logs = ScoutStageLogSerializer(many=True, read_only=True)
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
    preferred_areas = serializers.CharField()
    must_haves = serializers.JSONField(required=False, default=dict)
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
        return attrs

    def create(self, validated_data):
        client = self.context["request"].user
        return create_brief(client=client, validated_data=validated_data)


class ScoutStageUpdateSerializer(serializers.Serializer):
    stage = serializers.ChoiceField(choices=ScoutStage.choices)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    guardian_note = serializers.CharField(
        required=False, allow_blank=True, max_length=1000
    )

    def validate(self, attrs):
        unexpected = set(self.initial_data) - {"stage", "notes", "guardian_note"}
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "This field is not allowed for scout stage updates."
                    for field in unexpected
                }
            )
        return attrs

    def validate_guardian_note(self, value: str) -> str:
        note = value.strip()
        if "@" in note or re.search(r"\+?\d[\d\s().-]{6,}\d", note):
            raise serializers.ValidationError(
                "Guardian updates cannot include email addresses or phone numbers."
            )
        return note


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


class AdminBriefPatchSerializer(serializers.Serializer):
    service_fee_quoted_ksh = serializers.IntegerField(
        min_value=0, required=False, allow_null=True
    )
    service_fee_paid = serializers.BooleanField(required=False)
    lease_confirmed = serializers.BooleanField(required=False)
    commission_amount_ksh = serializers.IntegerField(
        min_value=0, required=False, allow_null=True
    )
    commission_paid = serializers.BooleanField(required=False)
    viewing_override = serializers.BooleanField(required=False, default=False)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate(self, attrs):
        financial_fields = {
            "service_fee_quoted_ksh",
            "service_fee_paid",
            "lease_confirmed",
            "commission_amount_ksh",
            "commission_paid",
        }
        if not financial_fields.intersection(attrs):
            raise serializers.ValidationError("Provide a financial field to update.")
        if len((attrs.get("reason") or "").strip()) < 10:
            raise serializers.ValidationError(
                {"reason": "Provide a detailed reason of at least 10 characters."}
            )
        return attrs


class ViewingSerializer(serializers.Serializer):
    completed = serializers.BooleanField(default=True)
    evidence_note = serializers.CharField(
        required=False, allow_blank=True, max_length=2000
    )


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
    guardian_note = serializers.CharField(allow_blank=True)
    expires_at = serializers.DateTimeField(allow_null=True)

    @staticmethod
    def from_brief(brief: ScoutBrief, request=None) -> dict:
        scout_payload = {"display_name": None, "photo_url": None}
        if brief.assigned_scout_id and brief.assigned_scout:
            email = brief.assigned_scout.email or ""
            local = email.split("@", 1)[0].strip() if email else ""
            scout_payload["display_name"] = local or "Assigned scout"

        raw_must = brief.must_haves or {}
        return {
            "current_stage": brief.current_stage,
            "budget_min_ksh": brief.budget_min_ksh,
            "budget_max_ksh": brief.budget_max_ksh,
            "preferred_areas": brief.preferred_areas,
            "must_haves": sanitize_public_must_haves(raw_must),
            "move_in_date": brief.move_in_date,
            "linked_listing": linked_listing_payload(raw_must, request),
            "scout": scout_payload,
            "guardian_note": brief.guardian_safe_note,
            "expires_at": brief.share_expires_at,
        }


class BriefShareLinkSerializer(serializers.Serializer):
    token = serializers.CharField()
    url = serializers.URLField()
    expires_at = serializers.DateTimeField()
