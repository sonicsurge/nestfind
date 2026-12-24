"use client";

import { useCallback, useEffect, useState } from "react";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { AdminNav } from "@/app/dashboard/admin/_components/AdminNav";
import {
  issueDisclosureGrant,
  listDisclosureCandidates,
  listDisclosureGrants,
  revokeDisclosureGrant,
  searchDisclosureSubjects,
  type DisclosureGrant,
  type DisclosureSubject,
  type Listing,
} from "@/lib/listings";
import { RequireAuth } from "@/lib/require-auth";
import { formatMoment } from "@/lib/dates";

function DisclosureAccessBody() {
  const [listingQuery, setListingQuery] = useState("");
  const [candidates, setCandidates] = useState<Listing[]>([]);
  const [listing, setListing] = useState<Listing | null>(null);
  const [seekerQuery, setSeekerQuery] = useState("");
  const [scoutQuery, setScoutQuery] = useState("");
  const [seekers, setSeekers] = useState<DisclosureSubject[]>([]);
  const [scouts, setScouts] = useState<DisclosureSubject[]>([]);
  const [seeker, setSeeker] = useState<DisclosureSubject | null>(null);
  const [scout, setScout] = useState<DisclosureSubject | null>(null);
  const [scheduledFor, setScheduledFor] = useState("");
  const [grants, setGrants] = useState<DisclosureGrant[]>([]);
  const [revokeReason, setRevokeReason] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refreshGrants = useCallback(async (listingId: string) => {
    setGrants(await listDisclosureGrants(listingId));
  }, []);

  useEffect(() => {
    if (listingQuery.trim().length < 2) {
      setCandidates([]);
      return;
    }
    void listDisclosureCandidates(listingQuery.trim())
      .then(setCandidates)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not search listings."));
  }, [listingQuery]);

  useEffect(() => {
    if (seekerQuery.trim().length < 3) return setSeekers([]);
    void searchDisclosureSubjects(seekerQuery.trim(), "recipient")
      .then((rows) => setSeekers(rows.filter((row) => row.role === "seeker" || row.role === "student")))
      .catch((err) => setError(err instanceof Error ? err.message : "Could not search seekers."));
  }, [seekerQuery]);

  useEffect(() => {
    if (scoutQuery.trim().length < 3) return setScouts([]);
    void searchDisclosureSubjects(scoutQuery.trim(), "scout")
      .then(setScouts)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not search scouts."));
  }, [scoutQuery]);

  async function selectListing(candidate: Listing) {
    setListing(candidate);
    setError(null);
    setMessage(null);
    try {
      await refreshGrants(candidate.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load disclosure grants.");
    }
  }

  // ADR-004: rows issued together share a pair_id; show them side by side, seeker first.
  const grantPairs = (() => {
    const groups = new Map<string, DisclosureGrant[]>();
    for (const grant of grants) {
      groups.set(grant.pair_id, [...(groups.get(grant.pair_id) ?? []), grant]);
    }
    return Array.from(groups.entries()).map(([pairId, rows]) => ({
      pairId,
      rows: [...rows].sort((a, b) => (a.party === b.party ? 0 : a.party === "seeker" ? -1 : 1)),
    }));
  })();

  async function issue() {
    if (!listing || !seeker || !scout || !scheduledFor) {
      setError("Choose a listing, seeker, assigned scout, and viewing time.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await issueDisclosureGrant(listing.id, {
        seeker_id: seeker.id,
        assigned_scout_id: scout.id,
        scheduled_for: new Date(scheduledFor).toISOString(),
      });
      setMessage("Seeker access and scout access issued for seven days.");
      await refreshGrants(listing.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not issue disclosure grant.");
    } finally {
      setBusy(false);
    }
  }

  async function revoke(grant: DisclosureGrant) {
    if (!listing) return;
    const reason = (revokeReason[grant.id] || "").trim();
    if (reason.length < 3) {
      setError("A revocation reason must be at least 3 characters.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await revokeDisclosureGrant(listing.id, grant.id, reason);
      setMessage("Disclosure access revoked for that row.");
      await refreshGrants(listing.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not revoke disclosure grant.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 pb-12 pt-8 sm:px-6">
        <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)]">Disclosure access</h1>
        <AdminNav />
        <p className="mt-3 max-w-2xl font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          Issue contact access only after confirming an accompanied viewing. Grants expire seven days after issue and can be revoked immediately.
        </p>
        {error ? <p className="mt-4 text-sm text-red-700" role="alert">{error}</p> : null}
        {message ? <p className="mt-4 text-sm text-[var(--accent)]">{message}</p> : null}

        <section className="mt-8 rounded-xl border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] p-5">
          <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
            <span className="text-[var(--muted)]">Find published listing</span>
            <input className="rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2" value={listingQuery} onChange={(event) => setListingQuery(event.target.value)} placeholder="Search by listing title" />
          </label>
          <div className="mt-3 space-y-2">
            {candidates.map((candidate) => (
              <button key={candidate.id} type="button" onClick={() => void selectListing(candidate)} className="block w-full rounded border border-[var(--muted)]/20 px-3 py-2 text-left font-[family-name:var(--font-sans)] text-sm hover:border-[var(--accent)]">
                <strong>{candidate.title}</strong> <span className="text-[var(--muted)]">· {candidate.location_text}</span>
              </button>
            ))}
          </div>
        </section>

        {listing ? (
          <section className="mt-6 rounded-xl border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] p-5">
            <h2 className="font-[family-name:var(--font-display)] text-xl">{listing.title}</h2>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <SubjectPicker label="Seeker or student" query={seekerQuery} setQuery={setSeekerQuery} rows={seekers} selected={seeker} onSelect={setSeeker} />
              <SubjectPicker label="Assigned scout" query={scoutQuery} setQuery={setScoutQuery} rows={scouts} selected={scout} onSelect={setScout} />
            </div>
            <label className="mt-4 flex max-w-sm flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
              <span className="text-[var(--muted)]">Confirmed viewing time</span>
              <input type="datetime-local" className="rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2" value={scheduledFor} onChange={(event) => setScheduledFor(event.target.value)} />
            </label>
            <button type="button" disabled={busy} onClick={() => void issue()} className="mt-5 rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-white disabled:opacity-60">Issue seven-day grant</button>

            <h3 className="mt-10 font-[family-name:var(--font-display)] text-lg">Grant history</h3>
            <div className="mt-3 space-y-3">
              {grants.length === 0 ? <p className="text-sm text-[var(--muted)]">No disclosure grants for this listing.</p> : grantPairs.map((pair) => (
                <div key={pair.pairId} className="space-y-2 rounded border border-[var(--muted)]/30 p-2" data-testid="grant-pair">
                  {pair.rows.map((grant) => (
                    <div key={grant.id} className="rounded border border-[var(--muted)]/20 p-3 font-[family-name:var(--font-sans)] text-sm">
                      <p>
                        <strong>{grant.party === "scout" ? "Scout access" : "Seeker access"}</strong>
                        {" "}
                        {grant.party === "scout" ? grant.assigned_scout_email : grant.seeker_email}
                      </p>
                      <p className="mt-1 text-[var(--muted)]">Viewing: {formatMoment(grant.scheduled_for)} · Expires: {formatMoment(grant.expires_at)}</p>
                      {grant.active ? (
                        <div className="mt-3 flex flex-wrap gap-2">
                          <input className="min-w-[15rem] rounded border border-[var(--muted)]/30 bg-transparent px-3 py-1.5" value={revokeReason[grant.id] || ""} onChange={(event) => setRevokeReason((current) => ({ ...current, [grant.id]: event.target.value }))} placeholder="Reason to revoke" />
                          <button type="button" disabled={busy} onClick={() => void revoke(grant)} className="rounded border border-red-700 px-3 py-1.5 text-red-700 disabled:opacity-60">Revoke</button>
                        </div>
                      ) : <p className="mt-2 text-[var(--muted)]">{grant.revoked_at ? `Revoked: ${grant.revocation_reason}` : "Expired"}</p>}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </section>
        ) : null}
      </main>
    </div>
  );
}

function SubjectPicker({ label, query, setQuery, rows, selected, onSelect }: {
  label: string; query: string; setQuery: (value: string) => void; rows: DisclosureSubject[]; selected: DisclosureSubject | null; onSelect: (subject: DisclosureSubject) => void;
}) {
  return <div className="font-[family-name:var(--font-sans)] text-sm">
    <label className="flex flex-col gap-1"><span className="text-[var(--muted)]">{label}</span><input className="rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search email (3+ characters)" /></label>
    {selected ? <p className="mt-2 text-[var(--accent)]">Selected: {selected.email}</p> : null}
    {rows.length ? <div className="mt-2 space-y-1">{rows.map((row) => <button key={row.id} type="button" onClick={() => onSelect(row)} className="block w-full rounded border border-[var(--muted)]/20 px-2 py-1 text-left">{row.email} · {row.role}</button>)}</div> : null}
  </div>;
}

export default function DisclosureAccessPage() {
  return <RequireAuth allowedRoles={["admin"]}><DisclosureAccessBody /></RequireAuth>;
}
