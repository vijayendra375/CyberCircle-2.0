"use client";

import { ComingSoon, ModerationDenied } from "@/components/layout/ComingSoon";
import { useAuth } from "@/components/providers/AuthProvider";

export default function ModerationPage() {
  const { user } = useAuth();
  if (!user || user.role !== "moderator") {
    return <ModerationDenied />;
  }
  return <ComingSoon titleKey="nav.moderation" phase={5} />;
}
