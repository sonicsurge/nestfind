# Security findings

<!-- Generated from finding-map.json by scripts/security/validate-finding-map.mjs --write -->

Between November and December 2026, AI tools reviewed the project's security again and
again, and each problem got a number. Comments and tests in the code use these
numbers. **This was not an independent penetration test.**

**79 findings:** 2 critical, 15 high, 34 medium, 28 low.
**78 are closed**, each with tests that prove the fix. **1 is open:** NF-SEC-017, because only a real server can prove it.

The titles describe the problem as it was *before* the fix. The test files for each
finding are listed in [finding-map.json](finding-map.json).

| Finding | Severity | Problem that was found | Status | Decision |
|---|---|---|---|---|
| NF-SEC-001 | High | Any signed-in user could collect landlords' contact details | Closed | [004](../adr/004-contact-and-location-access.md) |
| NF-SEC-002 | Medium | Exact map pins were unlocked for everyone, not for one person | Closed | [004](../adr/004-contact-and-location-access.md) |
| NF-SEC-003 | Medium | The public distance filter used exact positions | Closed | [004](../adr/004-contact-and-location-access.md) |
| NF-SEC-004 | High | Session tokens were stored where page scripts could read them | Closed | [010](../adr/010-backend-for-frontend.md) |
| NF-SEC-005 | Critical | The app could start in production with unsafe settings | Closed |  |
| NF-SEC-006 | Critical | The demo loader used known passwords and could take over an account | Closed | [015](../adr/015-rehearsal-server.md) |
| NF-SEC-007 | High | Rate limits were counted per process, so more processes meant weaker limits | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-008 | High | Encoded paths could escape the API proxy's allowed area | Closed | [010](../adr/010-backend-for-frontend.md) |
| NF-SEC-009 | High | The API framework had known denial-of-service problems | Closed |  |
| NF-SEC-010 | High | Next.js and its packages had known vulnerabilities | Closed |  |
| NF-SEC-011 | Medium | Identity uploads were trusted by their claimed type | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-012 | Medium | Chat uploads were trusted by their claimed type | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-013 | Medium | Password reset had no rate limit of its own | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-014 | Low | "Staff" and "administrator" could disagree between API and web app | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-015 | Medium | Opening an identity document left no record | Closed | [005](../adr/005-identity-document-vault.md) |
| NF-SEC-016 | Medium | The API proxy passed on cookies and unneeded headers | Closed | [010](../adr/010-backend-for-frontend.md) |
| NF-SEC-017 | Medium | The database must be unreachable from the internet on a real server | **Open** |  |
| NF-SEC-018 | Medium | Listing text could contain phone numbers and addresses | Closed | [004](../adr/004-contact-and-location-access.md) |
| NF-SEC-019 | Medium | Student listings did not check that the landlord was approved for students | Closed | [014](../adr/014-verified-landlords.md) |
| NF-SEC-020 | Medium | Python packages were not pinned | Closed |  |
| NF-SEC-021 | Low | The deployment guide named settings that did not exist | Closed |  |
| NF-SEC-022 | Low | The docs promised map pins that visitors could not see | Closed | [004](../adr/004-contact-and-location-access.md) |
| NF-SEC-023 | Medium | Browsers could keep private responses in their cache | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-024 | Low | Registration revealed which emails had accounts | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-025 | Medium | Security headers and HTTPS were unproven at the edge | Closed | [010](../adr/010-backend-for-frontend.md) |
| NF-SEC-026 | High | Signing out or resetting a password left old sessions working | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-027 | High | A visitor could fake an IP address to avoid rate limits | Closed | [010](../adr/010-backend-for-frontend.md) |
| NF-SEC-028 | High | A malformed token crashed the request | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-029 | High | Two staff decisions at once could leave an account half verified | Closed | [014](../adr/014-verified-landlords.md) |
| NF-SEC-030 | High | A landlord who lost verification could stay online | Closed | [014](../adr/014-verified-landlords.md) |
| NF-SEC-031 | High | A fee could be recorded before a viewing took place | Closed | [016](../adr/016-viewings-and-fees.md) |
| NF-SEC-032 | High | Status changes skipped checks on role and order | Closed | [016](../adr/016-viewings-and-fees.md) |
| NF-SEC-033 | Medium | Reset and guardian links could end up in caches and logs | Closed | [008](../adr/008-guardian-links.md) |
| NF-SEC-034 | Medium | Deleting a record left its files behind | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-035 | High | Public photos kept their GPS position | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-036 | Medium | Uploads and requests had no overall size limits | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-037 | Medium | Clients and scouts could see internal fee details | Closed | [016](../adr/016-viewings-and-fees.md) |
| NF-SEC-038 | Medium | Exact positions were sent to an outside map service | Closed | [004](../adr/004-contact-and-location-access.md) |
| NF-SEC-039 | Medium | Guardian pages could show private free text | Closed | [008](../adr/008-guardian-links.md) |
| NF-SEC-040 | Medium | Tests could run against a real database or mailbox | Closed |  |
| NF-SEC-041 | Medium | A normal photo upload was described as a live selfie | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-042 | Medium | The privacy page left out data flows and how to delete an account | Closed | [017](../adr/017-erasure-and-evidence.md) |
| NF-SEC-043 | Medium | Photos of unpublished listings were public by address | Closed | [012](../adr/012-photo-publication.md) |
| NF-SEC-044 | Medium | Decisions on reports recorded no reason or history | Closed | [014](../adr/014-verified-landlords.md) |
| NF-SEC-045 | Low | A password similar to the user's own email was accepted | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-046 | Medium | A chat user could forge a quote from the other person | Closed | [013](../adr/013-chat-quotes.md) |
| NF-SEC-047 | Low | The full frontend dependency check failed | Closed |  |
| NF-SEC-048 | Medium | Internal records kept file names after the files were deleted | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-049 | Medium | A helper that should hide secrets left some visible | Closed | [015](../adr/015-rehearsal-server.md) |
| NF-SEC-050 | Medium | The release package could include files outside the repository | Closed | [015](../adr/015-rehearsal-server.md) |
| NF-SEC-051 | Medium | A failed release damaged the version that was running | Closed | [015](../adr/015-rehearsal-server.md) |
| NF-SEC-052 | Medium | The operator password file was run as code | Closed | [015](../adr/015-rehearsal-server.md) |
| NF-SEC-053 | Low | Production accepted malformed site addresses | Closed |  |
| NF-SEC-054 | Low | Django was behind its latest security release | Closed |  |
| NF-SEC-055 | Low | Production accepted other spellings of "localhost" | Closed |  |
| NF-SEC-056 | Medium | Checking a guardian link was slow and had no rate limit | Closed | [008](../adr/008-guardian-links.md) |
| NF-SEC-057 | Medium | Changing a password in Django's admin site left old sessions working | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-058 | High | The new script protection blocked the app's own scripts, leaving pages blank | Closed | [010](../adr/010-backend-for-frontend.md) |
| NF-SEC-059 | Low | The low-disk check measured the wrong drive | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-060 | Low | The backup job used folders from the rehearsal machine | Closed | [015](../adr/015-rehearsal-server.md) |
| NF-SEC-061 | Low | Many sign-in attempts at once could pass the limit together | Closed | [006](../adr/006-sessions-and-sign-in.md) |
| NF-SEC-062 | Low | A landlord could avoid a take-down by resubmitting the listing | Closed | [012](../adr/012-photo-publication.md) |
| NF-SEC-063 | Low | A security check in CI was broken and stayed silent | Closed |  |
| NF-SEC-064 | Low | Cleaning a photo could make it larger than the limit | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-065 | Medium | Anyone who knew an email could keep its owner locked out | Closed | [018](../adr/018-account-lockout.md) |
| NF-SEC-066 | Low | The private original of a listing photo kept its GPS position | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-067 | Low | Some phone photos were refused after a cleaning change | Closed | [011](../adr/011-uploaded-files.md) |
| NF-SEC-068 | Low | Django was one security release behind | Closed |  |
| NF-SEC-069 | Low | An unexpected search filter crashed the public search | Closed |  |
| NF-SEC-070 | Low | An attacker could lock the account again right after a reset | Closed | [018](../adr/018-account-lockout.md) |
| NF-SEC-071 | Low | Staff could not see that an account was under attack | Closed | [018](../adr/018-account-lockout.md) |
| NF-SEC-072 | Medium | The lockout fix allowed far more password guesses per day | Closed | [018](../adr/018-account-lockout.md) |
| NF-SEC-073 | Low | A blocked request used up the owner's one-time pass | Closed | [018](../adr/018-account-lockout.md) |
| NF-SEC-074 | Low | The staff page missed accounts that were still locked | Closed | [018](../adr/018-account-lockout.md) |
| NF-SEC-075 | Low | The guess limit started again every day | Closed | [018](../adr/018-account-lockout.md) |
| NF-SEC-076 | Low | A deleted scout's texts and email stayed in other people's searches | Closed | [017](../adr/017-erasure-and-evidence.md) |
| NF-SEC-077 | Low | Account deletion changed texts that belonged to other people | Closed | [017](../adr/017-erasure-and-evidence.md) |
| NF-SEC-078 | Low | Staff could delete the reasons for their own money decisions | Closed | [017](../adr/017-erasure-and-evidence.md) |
| NF-SEC-079 | Low | A replaced scout kept access to contact details | Closed | [004](../adr/004-contact-and-location-access.md) |

## Notes

- **NF-SEC-005:** Checked on the rehearsal machine. The settings of a real server are still to be checked.
- **NF-SEC-007:** Seen working on the rehearsal machine with two server processes and Redis: 33 failed sign-ins were answered, then 7 were refused. A real server is still to be checked.
- **NF-SEC-017:** Both Compose files and the rehearsal machine keep PostgreSQL private. It stays open until a port scan of a real server confirms it.
- **NF-SEC-025:** Headers were captured through the rehearsal tunnel. HTTPS on a real server is still to be checked.
- **NF-SEC-060:** The script is tested. A backup run on a real server is still to be checked.
- **NF-SEC-061:** Tested with many requests at once. The same burst against Redis on a real server is still to be checked.
