import Link from "next/link";
import { Lockup } from "@/components/Brand";

/** Old sign-in link: pick the portal. */
export default function LoginChooser() {
  return (
    <div className="mx-auto max-w-md px-6 pb-8 pt-16 sm:px-10">
      <div className="card rise p-8 sm:p-10">
        <Lockup size={52} tagline="Nanded district grievance desk" />
        <h1 className="display mt-6 text-[clamp(2rem,6vw,2.6rem)]">Choose your portal.</h1>
        <ul className="mt-6 space-y-3 text-[15px] font-semibold">
          <li><Link className="block rounded-xl bg-brand-50 px-4 py-3 text-brand-700" href="/citizen">Citizen: sign in with Google</Link></li>
          <li><Link className="block rounded-xl bg-brand-50 px-4 py-3 text-brand-700" href="/officer/login">Officer</Link></li>
          <li><Link className="block rounded-xl bg-brand-50 px-4 py-3 text-brand-700" href="/supervisor/login">Supervisor or administrator</Link></li>
        </ul>
      </div>
    </div>
  );
}
