# QEMU + protected Quick Tunnel rehearsal matrix

Use fresh named synthetic fixtures only. Never copy a real identity document,
use a real location/chat/payment credential, or save raw browser traces. Store
reviewed artifacts in a mode-0700 directory outside the repository (the
capture helper defaults to `~/nestfind-pr10-evidence`). `seed_demo` is allowed
only in QEMU staging through the explicit `NESTFIND_QEMU_DEMO_SEED=1` setup
flag documented in the QEMU README; it remains prohibited on a direct VPS.

| Control | Required rehearsal evidence | Pass condition |
| --- | --- | --- |
| Edge and headers | Reviewed header capture from the protected URL, or an approved unprotected synthetic staging URL | HTTPS, HSTS, CSP, no-referrer, frame denial, secure cookies, canonical URL, and no redirect loop; unprotected access is recorded as a gap |
| Service boundary | `verify-local-boundary.sh`, `ss` capture, Nginx config test | Only `127.0.0.1:8080` is tunnel-facing; Next, Gunicorn, Redis, PostgreSQL, Mailpit, and private media are not network-public |
| Auth and reset | Synthetic register/login/logout, rejected CSRF POST, Mailpit-only reset inspection | No reset token in history/referrer/Nginx/Django evidence; reset and guardian pages are no-store/no-referrer |
| Disclosure/location | Two synthetic roles/listings and an expired/revoked exact PIN | Contact/exact grant is issued only to the authorized viewer and expires/revokes; public map stays coarsened |
| Restricted operations | Synthetic staff, poster, scout, and seeker fixtures | Vault/media deny unauthorized users; reports, financial/viewing rules work; direct Django Admin mutation is denied unless staff |
| Proxy and limits | Two-worker throttle replay, spoofed browser forwarding headers, over-limit body | Redis behavior is shared across workers; adapter-derived CF address wins; limits reject; static/public media route and private media is 404 |
| Scheduled jobs (PR-9.43 / FE-07) | `systemctl list-timers 'nestfind-*'`; a synthetic application backdated 91 days; an expired synthetic reservation | Both timers active and run at least once with exit 0; the 91-day application's ID blobs are deleted with a lifecycle event; the expired reservation is released; excerpts redacted, kept outside the repo |
| Operations | Redacted Nginx/Django/cloudflared excerpts; synthetic backup; isolated staged restore | No URL token, cookie, identity/media/chat/exact location data; encryption/checksum and restore gate recorded |

The Cloudflare URL, email addresses, temporary hostnames, passwords, reset
links, raw log lines, and precise synthetic coordinates are restricted working
data, not PR evidence. Replace them with `[REDACTED]` before a review package.

## Explicitly not proven here

This QEMU staging run does not certify a VPS public-IP firewall/port scan, direct
Nginx 80/443 redirects and origin certificates, off-host backup custody and
lifecycle, production monitoring, or real SMTP delivery. Keep each as an open
PR-10 re-audit evidence gap even when the local rehearsal passes.
