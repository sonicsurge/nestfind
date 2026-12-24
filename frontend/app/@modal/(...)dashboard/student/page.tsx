"use client";

import { ClientScoutDashboard } from "@/app/dashboard/_components/ClientScoutDashboard";

export default function InterceptedStudentDashboardPage() {
  return (
    <ClientScoutDashboard
      title="Student dashboard"
      role="student"
      mode="overlay"
    />
  );
}
