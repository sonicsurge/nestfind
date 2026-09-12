from rest_framework import serializers

from apps.universities.models import University


class UniversitySerializer(serializers.ModelSerializer):
    class Meta:
        model = University
        fields = (
            "id",
            "name",
            "slug",
            "campus_lat",
            "campus_lng",
            "logo_url",
            "is_active",
            "created_at",
        )
        read_only_fields = fields


class UniversityWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = University
        fields = (
            "name",
            "slug",
            "campus_lat",
            "campus_lng",
            "logo_url",
            "is_active",
        )
        extra_kwargs = {
            "slug": {"required": False, "allow_blank": True},
            "logo_url": {"required": False, "allow_blank": True},
        }
