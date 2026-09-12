import { BriefTrackerPage } from "../../../_components/BriefTrackerPage";

export default async function SeekerBriefTrackerPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <BriefTrackerPage role="seeker" briefId={id} />;
}
