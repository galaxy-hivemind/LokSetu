import { Suspense } from "react";
import { CitizenPortal } from "@/components/citizen/Portal";

export default function CitizenPage() {
  // useSearchParams (inside the portal) needs a Suspense boundary so the page can be prerendered.
  return (
    <Suspense fallback={null}>
      <CitizenPortal />
    </Suspense>
  );
}
