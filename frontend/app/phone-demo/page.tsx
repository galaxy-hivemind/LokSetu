import type { Metadata } from "next";
import { PhoneSim } from "@/components/home/PhoneSim";

export const metadata: Metadata = { title: "Try the phone line · LokSetu" };

export default function PhoneDemoPage() {
  return <PhoneSim />;
}
