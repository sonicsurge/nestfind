import { BriefTrackerPage } from "../../../_components/BriefTrackerPage";

export default async function StudentBriefTrackerPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <BriefTrackerPage role="student" briefId={id} />;
}
