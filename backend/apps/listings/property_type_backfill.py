"""Backfill plan for moderated property types (PR-9.41).

Pure planning over the legacy columns only (id, name, is_system, created_at,
listing.property_type_id, listing.status), so it can run as a dry run before
the schema migration and is reused by the data migration itself.
"""

from collections import defaultdict
from dataclasses import dataclass, field


def normalize(name: str) -> str:
    return " ".join((name or "").split()).casefold()


@dataclass
class BackfillPlan:
    status_by_id: dict = field(default_factory=dict)
    merge_into: dict = field(default_factory=dict)  # duplicate id -> keeper id

    def summary(self) -> dict:
        counts = defaultdict(int)
        for status in self.status_by_id.values():
            counts[status] += 1
        counts["merged_duplicates"] = len(self.merge_into)
        return dict(counts)


def build_plan(type_rows, published_type_ids) -> BackfillPlan:
    """type_rows: iterable of (id, name, is_system, created_at)."""
    plan = BackfillPlan()
    groups = defaultdict(list)
    for row in type_rows:
        groups[normalize(row[1])].append(row)
    published = set(published_type_ids)
    for rows in groups.values():
        # System rows win, then approved-in-use rows, then the oldest.
        rows.sort(key=lambda r: (not r[2], r[0] not in published, r[3]))
        keeper = rows[0]
        in_use = any(r[0] in published for r in rows)
        if keeper[2]:
            status = "system"
        elif in_use:
            status = "approved"
        else:
            status = "pending"
        plan.status_by_id[keeper[0]] = status
        for dup in rows[1:]:
            plan.merge_into[dup[0]] = keeper[0]
    return plan
