from rest_framework import serializers

from apps.accounts.models import Role, User
from apps.scouts.models import ScoutBrief, ScoutStage, ScoutStageLog
from apps.scouts.services import create_brief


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
            "service_fee_quoted_ksh",
            "service_fee_paid",
            "lease_confirmed",
            "commission_amount_ksh",
            "commission_paid",
            "payment_allowed",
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
            "stage_logs",
            "created_at",
            "updated_at",
        )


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
            raise serializers.ValidationError(
                {"must_haves": "Must be a JSON object."}
            )
        return attrs

    def create(self, validated_data):
        client = self.context["request"].user
        return create_brief(client=client, validated_data=validated_data)


class ScoutStageUpdateSerializer(serializers.Serializer):
    stage = serializers.ChoiceField(choices=ScoutStage.choices)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    service_fee_paid = serializers.BooleanField(required=False, allow_null=True)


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
