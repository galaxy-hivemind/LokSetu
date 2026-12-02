import { Suspense } from "react";
import { CitizenPortal } from "@/components/citizen/Portal";

export default function TrackPage() {
  return (
    <Suspense fallback={null}>
      <CitizenPortal initialTab="track" />
    </Suspense>
  );
}
