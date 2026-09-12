from django.urls import path

from apps.verification.views import VerificationApplyView, VerificationStatusView

urlpatterns = [
    path("apply/", VerificationApplyView.as_view(), name="verification-apply"),
    path("status/", VerificationStatusView.as_view(), name="verification-status"),
]
