from rest_framework import status
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.universities.models import University
from apps.universities.serializers import (
    UniversitySerializer,
    UniversityWriteSerializer,
)


class UniversityListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        qs = University.objects.filter(is_active=True)
        return Response(UniversitySerializer(qs, many=True).data)


class AdminUniversityListCreateView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = University.objects.all()
        return Response(UniversitySerializer(qs, many=True).data)

    def post(self, request):
        serializer = UniversityWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        university = serializer.save()
        return Response(
            UniversitySerializer(university).data,
            status=status.HTTP_201_CREATED,
        )


class AdminUniversityDetailView(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request, university_id):
        try:
            university = University.objects.get(pk=university_id)
        except University.DoesNotExist:
            return Response(
                {"detail": "University not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = UniversityWriteSerializer(
            university, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        university = serializer.save()
        return Response(UniversitySerializer(university).data)
