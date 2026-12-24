/** A calendar date such as 2027-01-14, shown as "14 January 2027". */
export function formatDay(day: string): string {
  const [year, month, date] = day.split("-").map(Number);
  return new Date(year, month - 1, date).toLocaleDateString(undefined, {
    dateStyle: "long",
  });
}

/** A moment in time, shown as "22 Dec 2026, 10:00" in the reader's time zone. */
export function formatMoment(moment: string): string {
  return new Date(moment).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}
