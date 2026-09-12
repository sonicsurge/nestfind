import { BrowseSearch } from "../../_components/BrowseSearch";
import type { BrowseFilters } from "@/lib/browse";

type Props = {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

function first(
  value: string | string[] | undefined,
): string | undefined {
  if (Array.isArray(value)) return value[0];
  return value;
}

export default async function StudentBrowsePage({ searchParams }: Props) {
  const params = await searchParams;
  const utilitiesRaw = params.utilities;
  const utilities = Array.isArray(utilitiesRaw)
    ? utilitiesRaw
    : utilitiesRaw
      ? [utilitiesRaw]
      : [];

  const initial: BrowseFilters = {
    mode: "student",
    university_id: first(params.university_id),
    budget_min: first(params.budget_min),
    budget_max: first(params.budget_max),
    property_type: first(params.property_type),
    bedrooms: first(params.bedrooms),
    furnished: first(params.furnished),
    utilities,
    verification_badge: first(params.verification_badge),
    max_distance_km: first(params.max_distance_km),
  };

  return <BrowseSearch mode="student" initial={initial} />;
}
