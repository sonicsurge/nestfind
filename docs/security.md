# Security

Nestfind handles national ID photos, home addresses and the trust of people who look
for a home. This page explains what is protected, how, and what is still open.

> **Status:** rehearsed in a virtual machine, not deployed. It is **not ready for real
> people's data** until the [open checks](#still-open) are done on a real server. The
> security reviews were done by AI tools and are not an independent penetration test.

## What could go wrong

| Threat | Main protection | Proof |
|---|---|---|
| Someone collects landlords' phone numbers | Contact needs a personal grant; attempts are limited and recorded | [`test_public_browse.py`](../backend/apps/listings/tests/test_public_browse.py) |
| Someone finds a home's exact address | Positions are moved to a grid; the distance filter uses the same grid | [`test_public_browse.py`](../backend/apps/listings/tests/test_public_browse.py) |
| An injected script steals a session | Tokens stay on the server side; scripts need a fresh code on every page | [`csp-hydration.test.mjs`](../frontend/tests/csp-hydration.test.mjs) |
| Someone guesses passwords from many addresses | Attempts are counted per account, before the password is checked | [`test_login_guess_budget.py`](../backend/apps/accounts/tests/test_login_guess_budget.py) |
| Someone locks an owner out on purpose | A password reset clears the limits and gives one free sign-in | [`test_login_lockout_resilience.py`](../backend/apps/accounts/tests/test_login_lockout_resilience.py) |
| A dishonest landlord republishes a removed home | Only staff can clear a take-down | [`test_moderation_hold.py`](../backend/apps/listings/tests/test_moderation_hold.py) |
| Someone asks for money before a viewing | A fee needs a viewing that both sides confirmed | [`test_viewing_finance.py`](../backend/apps/scouts/tests/test_viewing_finance.py) |
| Harmful or huge uploads | Content is checked, images are rebuilt, storage is reserved under a lock | [`test_quota_concurrency.py`](../backend/apps/core/tests/test_quota_concurrency.py) |
| A photo reveals where it was taken | GPS and camera data are removed before saving | [`test_media_exif_strip.py`](../backend/apps/core/tests/test_media_exif_strip.py) |
| Someone deletes an account to hide evidence | Reports stay, with the person made anonymous | [`test_erasure_evidence.py`](../backend/apps/lifecycle/tests/test_erasure_evidence.py) |
| A stolen backup | Encrypted while it is created; the key is stored elsewhere | [`test-backup-script.sh`](../deploy/qemu/tests/test-backup-script.sh) |

## Principles

- **Refuse when unsure.** If the shared cache is down, sign-in is refused. If a
  production setting is missing or weak, the app does not start.
- **Same answer for everyone.** Registration, reset and guardian links do not reveal
  whether an account or link exists.
- **Check at the last moment.** Permission is checked again under a lock, right before
  something becomes public or money is recorded.
- **Write it down.** Opening an ID document, reading contact details, moderation and
  money steps each leave a record.

## What the reviews found

[79 findings](security/findings.md): 78 closed, one open. They include real mistakes,
also in earlier fixes. For example, the first script protection left pages blank
(NF-SEC-058), and the first lockout fix allowed more password guesses than before
(NF-SEC-072). Both now have a test that keeps them fixed.

## Still open

These can only be proven on a real, public server:

1. HTTPS, redirects and security headers through the real Nginx.
2. A port scan from outside: only web and restricted SSH may answer (NF-SEC-017).
3. Redis with a password, and rate limits shared by all server processes.
4. An encrypted backup stored off the server, and a complete restore from it.
5. The scheduled clean-up jobs running.
6. Production settings, and alerts for accounts under attack.
7. A session that lasts longer than 15 minutes through the real proxy.
8. Real email delivery, and a privacy mailbox that someone reads.

Security releases of Django are read by a person before each update
([latest review](security/dependency-review/django-5.2.20.md)).

**Known gaps by choice:** no two-factor sign-in yet, new accounts do not confirm their
email address, and styles (not scripts) may still be inline.

**Report a problem:** [SECURITY.md](../SECURITY.md) · **More:**
[data flows](security/data-flow-inventory.md) · [decisions](adr/README.md)
