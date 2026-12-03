import type { Tier } from "../types";

export function tierTone(tier: Tier): "green" | "amber" | "red" | "neutral" {
  if (tier === "green" || tier === "amber" || tier === "red") return tier;
  return "neutral";
}

export function pct(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}

export function num(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toFixed(digits);
}

export function signed(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${v > 0 ? "+" : ""}${v.toFixed(digits)}`;
}

export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export function when(ts: number): string {
  const d = new Date(ts);
  const now = Date.now();
  const diff = now - ts;
  if (diff < 60_000) return "just now";
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} min ago`;
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} h ago`;
  if (diff < 172_800_000) return "yesterday";
  return d.toLocaleDateString(undefined, { day: "2-digit", month: "short" });
}

export function stamp(ts: number): string {
  return new Date(ts).toLocaleString(undefined, {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function dayKey(ts: number): string {
  const d = new Date(ts);
  return `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`;
}

export function isToday(ts: number): boolean {
  return dayKey(ts) === dayKey(Date.now());
}

export const FLAG_TEXT: Record<string, string> = {
  low_snr: "High background noise",
  clipping: "Input clipping",
  low_speech_coverage: "Little continuous speech",
  affect_model_unavailable: "Affect model offline",
  no_transcript: "No transcript",
  masking_suspected: "Possible masking",
  cognitive_delay: "Slowed responses",
  normal_venting: "Ordinary venting",
  perturbation_withheld: "Perturbation withheld",
  partial_noise: "Partly noisy takes",
  lombard_corrected: "Noise-corrected",
  repeat_inconsistent: "Repeat mismatch",
  joint_pattern: "Joint pattern outside normal",
  measurement_conflict: "Measurements disagree",
  no_speech_detected: "No speech detected",
  empty: "No audio",
  capacity_partial: "Capacity partly measured",
  channel_unstable: "Input chain changed",
  timing_model_rejected: "Timing model rejected",
};

export const MEASUREMENT_UNITS: Record<string, string> = {
  "": "",
  "%": "%",
  dB: " dB",
  dBFS: " dBFS",
  ms: " ms",
  st: " st",
  "syl/s": " syl/s",
};
