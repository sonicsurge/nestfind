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

export default async function GeneralBrowsePage({ searchParams }: Props) {
  const params = await searchParams;
  const utilitiesRaw = params.utilities;
  const utilities = Array.isArray(utilitiesRaw)
    ? utilitiesRaw
    : utilitiesRaw
      ? [utilitiesRaw]
      : [];

  const initial: BrowseFilters = {
    mode: "general",
    location: first(params.location),
    budget_min: first(params.budget_min),
    budget_max: first(params.budget_max),
    property_type: first(params.property_type),
    bedrooms: first(params.bedrooms),
    furnished: first(params.furnished),
    utilities,
    verification_badge: first(params.verification_badge),
  };

  return <BrowseSearch mode="general" initial={initial} />;
}
