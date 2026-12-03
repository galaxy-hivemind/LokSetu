import { Suspense } from "react";
import { RequireRole } from "@/components/Guard";
import { OfficerConsole } from "@/components/officer/Console";

export default function OfficerPage() {
  // useSearchParams (inside the console) needs a Suspense boundary so the page can be prerendered.
  return (
    <Suspense fallback={null}>
      <RequireRole roles={["officer"]}>
        <OfficerConsole />
      </RequireRole>
    </Suspense>
  );
}
