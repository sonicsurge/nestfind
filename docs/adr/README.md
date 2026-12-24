# Decision records

Each page explains one important decision: the problem, the choice, what was
rejected, and what it costs. Comments in the code refer to them as `ADR-010`, and so
on.

| # | Decision | Topic |
|---|---|---|
| [001](001-stack.md) | Django REST Framework, Next.js and PostgreSQL | Foundation |
| [002](002-small-reviewed-changes.md) | Small changes, each reviewed and merged by a person | Process |
| [003](003-first-version-scope.md) | What the first version includes | Product |
| [004](004-contact-and-location-access.md) | Contact details and exact locations need a personal grant | Privacy |
| [005](005-identity-document-vault.md) | Identity documents live in a private vault | Privacy |
| [006](006-sessions-and-sign-in.md) | Short sessions that can be ended at once | Sign-in |
| [007](007-property-types.md) | Landlords can suggest property types, and staff approve them | Listings |
| [008](008-guardian-links.md) | Guardian links expire and carry no free text | Privacy |
| [009](009-scout-chat.md) | One chat per housing search | Scouting |
| [010](010-backend-for-frontend.md) | The browser never holds a token | Sign-in |
| [011](011-uploaded-files.md) | Every upload is checked, cleaned and counted | Files |
| [012](012-photo-publication.md) | A photo is public only while its listing is | Listings |
| [013](013-chat-quotes.md) | Quotes in chat come from the server | Scouting |
| [014](014-verified-landlords.md) | A listing stays public only while its landlord is verified | Trust |
| [015](015-rehearsal-server.md) | Rehearse the deployment in a virtual machine | Operations |
| [016](016-viewings-and-fees.md) | No fee before a viewing that both sides confirm | Trust |
| [017](017-erasure-and-evidence.md) | Deleting an account keeps safety evidence | Privacy |
| [018](018-account-lockout.md) | Slow down attackers without locking out the owner | Sign-in |

**New here?** Start with [010](010-backend-for-frontend.md),
[016](016-viewings-and-fees.md) and [018](018-account-lockout.md).
