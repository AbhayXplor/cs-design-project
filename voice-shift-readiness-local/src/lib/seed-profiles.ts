/**
 * Seeded profiles and the mornings behind them.
 *
 * Three profiles ship with the app so every state it can be in is reachable on
 * first run:
 *
 *   1. A. Rahman  — a week of mornings already behind them, so the baseline is
 *                   settled and a real take has something to be compared with.
 *   2. N. Okafor  — brand new, nothing measured, so the app has to say "run a
 *                   few check-ins first" and mean it.
 *   3. Demo driver— the synthetic profile: a baseline generated from synthetic
 *                   speech, labelled as synthetic wherever it appears.
 *
 * Everything here is seeded from the shipped synthetic sessions with a small,
 * deterministic perturbation, so the reference values look like a person's week
 * (a few percent of natural drift) rather than seven identical copies. Seeded
 * rows are flagged `seed`, which keeps them out of history, trends and every
 * result surface: a score that shipped with the app is not a measurement of
 * anybody.
 */

import type { StoredSession } from "../types";
import { DEMO_SESSIONS } from "./demo-sessions";

const DAY = 86_400_000;

/** Fixed epoch so the seeded week is identical on every install. */
const WEEK_START = Date.UTC(2026, 10, 18, 6, 5);

/** Deterministic noise in [-1, 1] — no Math.random, so seeds never wobble. */
function jitter(seed: number): number {
  const x = Math.sin(seed * 12.9898) * 43758.5453;
  return (x - Math.floor(x)) * 2 - 1;
}

/**
 * One seeded morning derived from a shipped synthetic session.
 *
 * Levels in dB drift by about a percent; everything else by up to ~4.5%. That is
 * the range a healthy voice actually moves between mornings, so the minimum
 * detectable change the baseline ends up with is realistic rather than either
 * impossibly tight (every take looks alarming) or uselessly wide.
 */
function derive(
  base: StoredSession,
  driverId: string,
  index: number,
  at: number,
  tag: string,
): StoredSession {
  const features: Record<string, number> = {};
  Object.entries(base.features ?? {}).forEach(([key, value], k) => {
    if (typeof value !== "number" || !Number.isFinite(value)) return;
    const swing = /db$/i.test(key) ? 0.012 : 0.045;
    features[key] = Number((value * (1 + jitter(index * 31 + k) * swing)).toFixed(4));
  });

  const quality = Number.isFinite(base.quality) ? Number(base.quality) : 0.9;

  return {
    ...base,
    id: `seed-${tag}-${String(index + 1).padStart(2, "0")}`,
    driverId,
    at,
    features,
    quality: Number(Math.min(0.99, Math.max(0.86, quality + jitter(index * 7 + 3) * 0.04)).toFixed(3)),
    excluded: false,
    seed: true,
  };
}

/** Seven consecutive mornings, the oldest first: a settled week-long baseline. */
export const BASELINE_DAYS = 7;

export const RAHMAN_BASELINE: StoredSession[] = DEMO_SESSIONS.slice(0, BASELINE_DAYS).map((s, i) =>
  derive(s, "drv-rahman", i, WEEK_START + i * DAY, "rahman"),
);

/** The synthetic profile's own reference rows. */
export const DEMO_BASELINE: StoredSession[] = DEMO_SESSIONS.map((s, i) =>
  derive(s, "drv-demo", i, WEEK_START + (i - 4) * DAY, "demo"),
);
