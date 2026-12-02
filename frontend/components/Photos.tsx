"use client";

import { useEffect, useRef, useState } from "react";
import { api, apiBlob } from "@/lib/api";
import { T } from "@/lib/i18n";
import type { Lang, Photo, PhotoAssessment } from "@/lib/types";
import { AiLabel, Button, ErrorNote } from "@/components/ui";

const MAX_PER_KIND = 4;
const MAX_SIDE = 1600;

/**
 * Shrinks a photo in the browser before it is sent: faster on a village connection, and drawing it
 * onto a canvas drops location and camera data. The server re-encodes it again regardless.
 * If the browser cannot read the format, the original goes through and the server decides.
 */
export async function shrinkImage(file: File): Promise<Blob> {
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    canvas.getContext("2d")?.drawImage(bmp, 0, 0, canvas.width, canvas.height);
    bmp.close();
    const blob = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, "image/jpeg", 0.85));
    return blob ?? file;
  } catch {
    return file;
  }
}

/** Photos are private, so an <img src> cannot fetch them; load the bytes with the right credentials. */
function Thumb({ photo, code, label }: { photo: Photo; code?: string; label: string }) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let url: string | null = null;
    let live = true;
    const path = code ? `/photos/${photo.id}?code=${encodeURIComponent(code)}` : `/photos/${photo.id}`;
    apiBlob(path, { auth: !code })
      .then((b) => {
        if (!live) return;
        url = URL.createObjectURL(b);
        setSrc(url);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [photo.id, code]);

  return (
    <>
      <button
        type="button"
        onClick={() => src && setOpen(true)}
        aria-label={label}
        className="slow relative block h-24 w-32 overflow-hidden rounded-xl border border-line-strong bg-canvas hover:border-brand-500"
      >
        {src ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={src} alt={label} className="fade h-full w-full object-cover" />
        ) : (
          <span className="absolute inset-0 grid place-items-center text-[11px] text-muted">{failed ? "—" : "…"}</span>
        )}
      </button>
      {open && src && (
        <div
          role="dialog"
          aria-label={label}
          onClick={() => setOpen(false)}
          className="fade fixed inset-0 z-50 grid cursor-zoom-out place-items-center bg-ink/80 p-6"
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={src} alt={label} className="max-h-full max-w-full" />
        </div>
      )}
    </>
  );
}

function Picker({
  label,
  busyLabel,
  busy,
  disabled,
  onFile,
}: {
  label: string;
  busyLabel: string;
  busy: boolean;
  disabled?: boolean;
  onFile: (f: File) => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={ref}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) onFile(f);
        }}
      />
      <Button type="button" variant="secondary" disabled={busy || disabled} onClick={() => ref.current?.click()}>
        {busy ? busyLabel : label}
      </Button>
    </>
  );
}

/** The citizen's own photos of the problem, on the confirmation card and on the tracking page. */
export function CitizenPhotos({ lang, refNo, code }: { lang: Lang; refNo: string; code: string }) {
  const t = T[lang];
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const base = `/grievances/${encodeURIComponent(refNo)}/photos/citizen`;

  useEffect(() => {
    api<Photo[]>(`${base}?code=${encodeURIComponent(code)}`)
      .then(setPhotos)
      .catch(() => setPhotos([]));
  }, [base, code]);

  async function add(file: File) {
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", await shrinkImage(file), "photo.jpg");
      form.append("code", code);
      const p = await api<Photo>(base, { method: "POST", form });
      setPhotos((cur) => [...cur, p]);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const full = photos.length >= MAX_PER_KIND;
  return (
    <div className="mt-8 border-t border-line pt-6">
      <p className="label">{t.photosTitle}</p>
      <p className="mt-1 max-w-[60ch] text-[13px] text-muted">{t.photosHint}</p>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        {photos.map((p) => (
          <Thumb key={p.id} photo={p} code={code} label={`${t.photosTitle} ${p.id}`} />
        ))}
        {photos.length === 0 && <span className="text-[13px] text-muted">{t.photosNone}</span>}
      </div>
      <div className="mt-4 flex items-center gap-4">
        <Picker label={t.photosAdd} busyLabel={t.photosAdding} busy={busy} disabled={full} onFile={(f) => void add(f)} />
        {full && <span className="text-[12px] text-muted">{t.photosFull}</span>}
      </div>
      <div className="mt-3">
        <ErrorNote message={error} />
      </div>
    </div>
  );
}

const AFTER_WORDS: Record<string, string> = {
  resolved: "Looks resolved",
  partially_resolved: "Looks partly resolved",
  not_resolved: "Does not look resolved",
  cannot_tell: "Cannot tell",
};
const PLACE_WORDS: Record<string, string> = {
  yes: "Probably the same place",
  no: "Probably a different place",
  cannot_tell: "Cannot tell if it is the same place",
};

/** Officer view: before photos, after photos, and the AI's before/after opinion (advice only). */
export function OfficerPhotos({
  refNo,
  photos,
  assessments,
  aiOff,
  canAct,
  onChanged,
}: {
  refNo: string;
  photos: Photo[];
  assessments: PhotoAssessment[];
  aiOff: boolean;
  canAct: boolean;
  onChanged: () => void;
}) {
  const [busy, setBusy] = useState<"upload" | "assess" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const before = photos.filter((p) => p.kind === "BEFORE");
  const after = photos.filter((p) => p.kind === "AFTER");
  const latest = assessments.length ? assessments[assessments.length - 1] : null;

  async function add(file: File) {
    setBusy("upload");
    setError(null);
    try {
      const form = new FormData();
      form.append("file", await shrinkImage(file), "photo.jpg");
      form.append("kind", "AFTER");
      await api(`/grievances/${refNo}/photos`, { method: "POST", form });
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  async function assess() {
    setBusy("assess");
    setError(null);
    try {
      await api(`/grievances/${refNo}/photos/assess`, { method: "POST" });
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const row = (items: Photo[], empty: string) => (
    <div className="mt-2 flex flex-wrap gap-3">
      {items.map((p) => (
        <Thumb key={p.id} photo={p} label={`${p.kind.toLowerCase()} photo ${p.id}`} />
      ))}
      {items.length === 0 && <span className="text-[13px] text-muted">{empty}</span>}
    </div>
  );

  return (
    <div className="space-y-5">
      <div>
        <p className="label">Before (from the citizen)</p>
        {row(before, "The citizen has not added a photo.")}
      </div>
      <div>
        <p className="label">After (from the department)</p>
        {row(after, "No photo of the finished work yet.")}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {canAct && (
          <Picker
            label="Add a photo of the finished work"
            busyLabel="Adding…"
            busy={busy === "upload"}
            disabled={after.length >= MAX_PER_KIND}
            onFile={(f) => void add(f)}
          />
        )}
        {canAct && !aiOff && (
          <Button
            type="button"
            variant="secondary"
            disabled={busy !== null || before.length === 0 || after.length === 0}
            onClick={() => void assess()}
          >
            {busy === "assess" ? "Comparing…" : "Compare with AI"}
          </Button>
        )}
      </div>
      {aiOff && (
        <p className="max-w-[60ch] rounded-xl bg-ochre-bg px-4 py-3 text-[13px] text-ochre">
          AI photo comparison is off for sensitive and identity-protected cases, because photos can show people. Compare them yourself.
        </p>
      )}
      <ErrorNote message={error} />
      {latest && (
        <div className="rise rounded-2xl bg-brand-50 px-5 py-4">
          <div className="flex items-baseline justify-between gap-4">
            <p className="text-[18px] font-bold">{AFTER_WORDS[latest.result.after_status] ?? latest.result.after_status}</p>
            <AiLabel />
          </div>
          <p className="mt-1 text-[12px] text-muted">
            {PLACE_WORDS[latest.result.same_place_likely]} · confidence {Math.round(latest.result.confidence * 100)}% · {latest.model}
          </p>
          <p className="mt-3 max-w-[62ch] text-[14px]">{latest.result.observations}</p>
          {latest.result.limits.length > 0 && (
            <ul className="mt-3 list-disc pl-5 text-[12px] text-muted">
              {latest.result.limits.map((l, i) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-[12px] italic text-steel">{latest.note} It never changes the case status.</p>
        </div>
      )}
    </div>
  );
}
