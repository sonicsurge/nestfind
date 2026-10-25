"use client";

import { ClientScoutDashboard } from "@/app/dashboard/_components/ClientScoutDashboard";

export default function InterceptedSeekerDashboardPage() {
  return (
    <ClientScoutDashboard
      title="Seeker dashboard"
      role="seeker"
      mode="overlay"
    />
  );
}
