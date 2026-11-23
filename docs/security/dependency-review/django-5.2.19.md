# Django 5.2.19 review

**Reviewed:** 2026-11-23  
**Sources:** [Django security releases, 3 November 2026](https://www.djangoproject.com/weblog/2026/nov/03/security-releases/) and the [Django download page](https://www.djangoproject.com/download/), which listed 5.2.19 as the current 5.2 patch on the review date.  
**Lock:** `backend/requirements.lock` must equal `backend/REVIEWED_DJANGO_RELEASE`. `pip-audit` is recorded separately and is not evidence that the lock is current.

## Advisories in 5.2.19

| Advisory | Upstream severity | Nestfind reachability |
| --- | --- | --- |
| CVE-2026-108147 multipart base64 memory use | Low | Multipart uploads exist. The BFF and Nginx 6 MiB caps reduce the reachable body, and 5.2.19 stops the parser from buffering base64 parts without the memory limit. |
| CVE-2026-111211 GIS geometry log injection | Low | GeoDjango is not installed or used. |
| CVE-2026-111362 GeoJSON CRS request | Moderate | GeoDjango is not installed or used. |
| CVE-2026-113593 empty versus missing `Vary` cache keys | Low | `UpdateCacheMiddleware` and `cache_page()` are not used. Sensitive responses are `private, no-store`. |
| CVE-2026-113733 admin password-hash display | Low | The account model is `AUTH_USER_MODEL` and does not inherit a concrete password field through multi-table inheritance. |
| CVE-2026-114582 spatial reference file or URL access | Low | GeoDjango is not installed or used. |

No application API change was required for this patch. The existing upload bounds stay in place.
