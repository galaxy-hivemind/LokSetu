import { Suspense } from "react";
import { RequireRole } from "@/components/Guard";
import { OfficerConsole } from "@/components/officer/Console";

export default function SupervisorCasesPage() {
  return (
    <Suspense fallback={null}>
      <RequireRole roles={["supervisor", "admin"]}>
        <OfficerConsole />
      </RequireRole>
    </Suspense>
  );
}
