"""The public demo must look real, stay honest, and never repeat a photo."""

import hashlib
import re

import pytest
from django.core import mail
from django.core.management import call_command

from apps.accounts.models import User
from apps.listings.demo import listings as demo
from apps.listings.management.commands.seed_demo import PHOTO_DIR
from apps.listings.models import Listing, ListingStatus
from apps.listings.services import text_disclosure_findings
from apps.scouts.models import ScoutBrief, ScoutStage

HOMES = [*demo.PUBLISHED, *demo.PENDING, demo.REJECTED, demo.DRAFT]


def test_every_photo_belongs_to_exactly_one_home():
    used = [photo for home in HOMES for photo in home["photos"]]
    files = {path.stem: path for path in PHOTO_DIR.glob("*.jpg")}

    assert all(home["photos"] for home in HOMES)
    assert len(used) == len(set(used)), "a photo is used twice"
    assert set(used) == set(files), "a photo is missing or unused"
    contents = {hashlib.sha256(path.read_bytes()).digest() for path in files.values()}
    assert len(contents) == len(files), "two files hold the same photo"


def test_every_photo_is_credited_and_has_no_metadata():
    credits = (PHOTO_DIR / "CREDITS.md").read_text()
    credited = set(re.findall(r"^\| `(\w+)\.jpg` \| [^|]+ \| \[StockSnap\]", credits, re.M))
    assert credited == {path.stem for path in PHOTO_DIR.glob("*.jpg")}
    for path in PHOTO_DIR.glob("*.jpg"):
        data = path.read_bytes()
        assert b"Exif\x00\x00" not in data and b"http://ns.adobe.com/xap" not in data


def test_titles_are_unique_and_only_the_planned_home_breaks_the_text_rules():
    assert len({home["title"] for home in HOMES}) == len(HOMES)
    flagged = [
        home["title"]
        for home in HOMES
        if text_disclosure_findings({"title": home["title"], "description": home["text"]})
    ]
    assert flagged == ["Top-floor one-bedroom with a view"]


@pytest.mark.django_db(transaction=True)
def test_demo_has_something_on_every_screen(client, tmp_path):
    logins = tmp_path / "logins"
    call_command("seed_demo", credentials_out=str(logins))

    for status in ("published", "pending_review", "rejected", "draft"):
        assert Listing.objects.filter(status=status).exists(), status
    public = Listing.objects.filter(status=ListingStatus.PUBLISHED)
    assert public.count() == len(demo.PUBLISHED)
    stored = [
        hashlib.sha256(photo.published_image.read()).digest()
        for home in public
        for photo in home.photos.all()
    ]
    assert len(stored) == len(set(stored)), "two public homes show the same photo"

    assert set(ScoutBrief.objects.values_list("current_stage", flat=True)) == set(ScoutStage.values)
    brief = ScoutBrief.objects.get(client__email="demo.seeker@nestfind.local")
    assert set(brief.viewings.values_list("status", flat=True)) == {"completed", "scheduled"}
    assert brief.chat_thread.messages.count() == 6

    link = re.search(r"GUARDIAN_LINK=\S+/brief-share/(\S+)", logins.read_text())[1]
    assert client.get(f"/api/v1/public/brief-share/{link}/").status_code == 200

    assert mail.outbox == []
    assert not any(
        user.has_usable_password()
        for user in User.objects.exclude(email__startswith="demo.")
    )
