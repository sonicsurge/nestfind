# Data model

The app has 32 tables of its own, in PostgreSQL. The diagrams show the ones that
matter most and leave out small details. Almost all primary keys are random UUIDs, so
an address never reveals how many records exist.

## People and trust

```mermaid
erDiagram
    UNIVERSITY |o--o{ USER : "studies at"
    USER ||--o{ VERIFICATION_APPLICATION : submits
    VERIFICATION_APPLICATION ||--o{ DECISION_EVENT : "decided in"
    VERIFICATION_APPLICATION ||--o{ VAULT_ACCESS_EVENT : "opened in"

    USER {
        uuid id PK
        string email UK
        string role "seeker, student, poster, scout, admin"
        bool is_verified_poster
        bool is_student_verified
        int auth_version "raise it to end all sessions"
    }
    VERIFICATION_APPLICATION {
        uuid id PK
        string status "pending, approved, rejected, revoked"
        file id_front "private"
        file id_back "private"
        file selfie "private"
        file approval_letter "private, optional"
    }
```

- Only one application per person can be pending. The database enforces it.
- Decisions and document views are added as new rows and never edited.

## Homes

```mermaid
erDiagram
    USER ||--o{ LISTING : posts
    PROPERTY_TYPE ||--o{ LISTING : describes
    UNIVERSITY |o--o{ LISTING : near
    LISTING ||--o{ LISTING_PHOTO : has
    LISTING ||--o{ MODERATION_EVENT : "reviewed in"
    LISTING ||--o{ REPORT : "reported in"
    REPORT ||--o{ ENFORCEMENT_EVENT : "answered by"
    LISTING ||--o{ DISCLOSURE_GRANT : "contact shared by"
    USER ||--o{ DISCLOSURE_GRANT : holds

    LISTING {
        uuid id PK
        string status "draft, pending_review, published, rejected, archived"
        string visibility "general, student, both"
        int rent_ksh
        decimal lat "exact, hidden from the public"
        decimal lng "exact, hidden from the public"
        datetime moderation_hold_at "set by staff take-down"
    }
    LISTING_PHOTO {
        file quarantine_image "private, cleaned original"
        file normalized_image "private preview"
        file published_image "exists only while public"
    }
    DISCLOSURE_GRANT {
        string party "seeker or scout"
        uuid pair_id "links the two grants"
        datetime expires_at "7 days"
        datetime revoked_at
    }
```

## Scouted searches

```mermaid
erDiagram
    USER ||--o{ SCOUT_BRIEF : "asks for help in"
    USER |o--o{ SCOUT_BRIEF : "is scout for"
    SCOUT_BRIEF ||--o{ STAGE_LOG : "progress in"
    SCOUT_BRIEF ||--o{ VIEWING : includes
    LISTING |o--o{ VIEWING : "is visited in"
    SCOUT_BRIEF ||--o{ AUDIT_EVENT : "money and staff steps in"
    SCOUT_BRIEF ||--o| CHAT_THREAD : has
    CHAT_THREAD ||--o{ CHAT_MESSAGE : contains

    SCOUT_BRIEF {
        uuid id PK
        string current_stage "brief to completed"
        int service_fee_quoted_ksh
        bool service_fee_paid
        bool lease_confirmed
        int commission_amount_ksh
        bool commission_paid
        string share_token_hash "guardian link, digest only"
    }
    VIEWING {
        string status "scheduled, attended, completed, cancelled"
        text evidence_note "from the scout"
        datetime client_confirmed_at
        text staff_override_reason
    }
```

## Rules the database enforces

Code can have bugs, so PostgreSQL refuses these states itself:

| Rule | Constraint |
|---|---|
| An administrator is always staff, and the other way round | `accounts_user_admin_iff_staff` |
| One pending verification per person | `one_pending_verification_per_user` |
| Property type names are unique, ignoring capitals and spaces | `uniq_property_type_normalized_name` |
| An attended viewing has a note | `viewing_attended_requires_evidence` |
| A completed viewing has a client confirmation or a staff reason | `viewing_completed_requires_confirm_or_override` |
| No commission without a confirmed lease | `scout_brief_commission_requires_lease` |
| No paid commission without an amount | `scout_brief_commission_paid_requires_amount` |

## What happens on deletion

Evidence outlives accounts. Reports, decisions, viewings and audit records protect
the rows they point to, so they cannot disappear by accident. When a person deletes
their account, the app removes personal data first and then replaces the person with
an anonymous reference ([ADR-017](adr/017-erasure-and-evidence.md)). Records that
are only personal, such as chat messages, are deleted.

| Data | Kept for |
|---|---|
| Identity documents | 90 days after the decision |
| Files of removed photos and messages | Deleted right away, and tried again if that fails |
| Reports, decisions, viewings, audit records of deleted accounts | 2 years |
| Backups | 30 days |

**Next:** [architecture](architecture.md) · [data flows](security/data-flow-inventory.md)
