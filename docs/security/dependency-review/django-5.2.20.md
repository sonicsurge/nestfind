# Django 5.2.20 review

**Reviewed:** 2026-12-22  
**Sources:** [Django security releases, 2 December 2026](https://www.djangoproject.com/weblog/2026/dec/02/security-releases/) (6.1.4, 6.0.11 and 5.2.20) and the [Django download page](https://www.djangoproject.com/download/), checked on the review date. The ticket is [PR-9.65](../../sdlc/tickets/PR-9.65-django-5.2.20.md) (NF-SEC-068).  
**Lock:** `backend/requirements.lock` must equal `backend/REVIEWED_DJANGO_RELEASE`. `pip-audit` is recorded separately and is not evidence that the lock is current. A newer advisory published after the review date is a new finding.

## Advisories in 5.2.20

| Advisory | Upstream severity | Nestfind reachability |
| --- | --- | --- |
| CVE-2026-124827 `RasterField` assignment can write a server-side file | High | GeoDjango and PostGIS are not installed or used. |
| CVE-2026-115868 `truncatechars_html` / `Truncator.chars(html=True)` XSS | Moderate | No template or code uses `truncatechars_html` or `Truncator`. |
| CVE-2026-125673 cache poisoning via dot segments in `build_absolute_uri()` | Low | `UpdateCacheMiddleware` and `cache_page()` are not used. Sensitive responses are `private, no-store`. |
| CVE-2026-119642 admin changelist enumeration via `pk` alias on a `OneToOneField` primary key | Low | Needs a staff session with view permission. Every Nestfind staff account has role=admin. |
| CVE-2026-127929 admin changelist enumeration via reverse relations | Low | Same precondition: an admin-role staff session. |
| CVE-2026-132809 heap overflow in `OGRGeometry.wkb` | Low | GeoDjango is not installed or used. |
| CVE-2026-132092 SQL injection in `range` and `in` lookups with `%` in aliases or key transforms | High | The only request-chosen key transform is `utilities__<key>`, and the regex `[a-z_]{1,40}` keeps `%` out. No `__range` call takes a caller-supplied list. PR-9.66 narrows the key transform further. |

No application API change was required for this patch.
