from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections

from apps.accounts.models import Role, User
from apps.verification.models import (
    VerificationApplication,
    VerificationDecisionEvent,
    VerificationStatus,
)
from apps.verification.services import approve_application, reject_application

ATTESTATION = {
    "id_front_reviewed": True,
    "id_back_reviewed": True,
    "submitted_photo_compared": True,
    "identity_consistent": True,
}


def _file(name: str) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, b"synthetic-test-file", content_type="image/png")


@pytest.mark.django_db(transaction=True)
def test_concurrent_terminal_verification_decisions_create_one_event():
    poster = User.objects.create_user(
        email="concurrent-poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
    )
    reviewer_one = User.objects.create_superuser(
        email="concurrent-one@example.com", password="StrongPass123!"
    )
    reviewer_two = User.objects.create_superuser(
        email="concurrent-two@example.com", password="StrongPass123!"
    )
    application = VerificationApplication.objects.create(
        user=poster,
        id_front=_file("front.png"),
        id_back=_file("back.png"),
        selfie=_file("selfie.png"),
    )
    barrier = Barrier(2)

    def decide(kind: str, reviewer):
        close_old_connections()
        try:
            local = VerificationApplication.objects.get(pk=application.pk)
            barrier.wait(timeout=10)
            if kind == "approve":
                approve_application(local, reviewer=reviewer, attestation=ATTESTATION)
            else:
                reject_application(local, reviewer=reviewer, notes="Synthetic rejection")
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(
            pool.map(
                lambda args: decide(*args),
                (("approve", reviewer_one), ("reject", reviewer_two)),
            )
        )

    application.refresh_from_db()
    assert application.status in (
        VerificationStatus.APPROVED,
        VerificationStatus.REJECTED,
    )
    assert VerificationDecisionEvent.objects.filter(application=application).count() == 1
