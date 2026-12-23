import type { Metadata } from "next";
import { PrivateArea } from "@/components/app/private-area";
import { OnboardingView } from "@/features/onboarding/onboarding-view";

export const instant = false;
export const metadata: Metadata = { title: "Configuration initiale" };

export default function OnboardingPage() {
  return (
    <PrivateArea bare>
      <OnboardingView />
    </PrivateArea>
  );
}
