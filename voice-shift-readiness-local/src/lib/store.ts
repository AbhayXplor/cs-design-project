/**
 * Local persistence. Drivers and assessment records live in this browser only
 * (localStorage); no session audio is ever written to disk.
 */

import { useSyncExternalStore } from "react";
import type { Driver, StoredSession } from "../types";
import { DEMO_SESSIONS } from "./demo-sessions";
import { DEMO_BASELINE, RAHMAN_BASELINE } from "./seed-profiles";

const KEY = "shiftnote.v1";

interface State {
  drivers: Driver[];
  sessions: StoredSession[];
  activeDriverId: string;
}

const DEMO_DRIVER: Driver = {
  id: "drv-demo",
  name: "Demo driver",
  role: "Synthetic baseline — not a person",
  initials: "DD",
  createdAt: 0,
  demo: true,
};

/**
 * The profiles that ship with the app.
 *
 * Three states, so nothing has to be imagined:
 *   · Rahman  — a settled week on file, so a real take has a reference to meet.
 *   · Okafor  — nothing measured yet; the app must ask for the baseline first.
 *   · Demo    — the synthetic profile, labelled as synthetic wherever it shows.
 * Anything else is a profile the user adds themselves.
 */
const SEED_DRIVERS: Driver[] = [
  {
    id: "drv-rahman",
    name: "A. Rahman",
    role: "Airport transfer captain · 7 mornings on file",
    initials: "AR",
    createdAt: 0,
  },
  {
    id: "drv-okafor",
    name: "N. Okafor",
    role: "Metro feeder pilot · new, no baseline",
    initials: "NO",
    createdAt: 0,
  },
  DEMO_DRIVER,
];

/**
 * Shipped reference mornings: seven for Rahman, nine synthetic ones for the demo
 * profile.
 *
 * They exist so the baseline pages have something real to hold — a reference to
 * compare a new take against — and for nothing else. They are flagged `seed`,
 * which keeps them out of history, the trend and every result surface: a score
 * that shipped with the app is not a measurement of anybody.
 */
const SEED_SESSIONS: StoredSession[] = [...RAHMAN_BASELINE, ...DEMO_BASELINE];

function initial(): State {
  return {
    drivers: SEED_DRIVERS,
    sessions: SEED_SESSIONS.map((s) => ({ ...s })),
    activeDriverId: SEED_DRIVERS[0].id,
  };
}

/**
 * Keep the built-in profiles and their reference mornings present, without
 * touching anything a person recorded.
 *
 * Each seeded row is matched by id, so a profile keeps its week even if the app
 * is updated and every state gains sessions it did not have before.
 */
function withSeeds(drivers: Driver[], sessions: StoredSession[], active: string | undefined): State {
  // Shipped profiles first, in the order they are meant to be read (settled
  // week, brand new, synthetic), then whatever the user added themselves.
  const seedIds = new Set(SEED_DRIVERS.map((d) => d.id));
  const nextDrivers = [
    ...SEED_DRIVERS.map((seed) => ({ ...seed })),
    ...drivers.filter((d) => !seedIds.has(d.id)),
  ];
  const nextSessions = [...sessions];
  for (const seed of SEED_SESSIONS) {
    if (!nextSessions.some((s) => s.id === seed.id)) nextSessions.push({ ...seed });
  }
  // Open on the profile a person actually is, not on the synthetic one.
  const fallback = nextDrivers.find((d) => !d.demo)?.id ?? DEMO_DRIVER.id;
  return {
    drivers: nextDrivers,
    sessions: nextSessions,
    activeDriverId: active ?? fallback,
  };
}

const SEED_IDS = new Set([...DEMO_SESSIONS.map((s) => s.id), ...SEED_SESSIONS.map((s) => s.id)]);

/** A row this app shipped rather than one somebody measured. */
const separatelyShipped = (s: StoredSession) =>
  SEED_IDS.has(s.id) || s.id.startsWith("seed-");

/**
 * Migrate stored demo sessions that predate the `seed` flag.
 *
 * They were written to localStorage before results were separated from baseline
 * evidence, so without this an existing profile keeps showing the shipped scores
 * as if they had been measured. Only the demo driver's shipped ids are touched:
 * anything a person actually recorded keeps its result.
 */
function migrateSeeds(sessions: StoredSession[]): StoredSession[] {
  return sessions.map((s) =>
    !s.seed && (separatelyShipped(s)) ? { ...s, seed: true } : s,
  );
}

function load(): State {
  if (typeof window === "undefined") return initial();
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return initial();
    const parsed = JSON.parse(raw) as Partial<State>;
    if (!parsed.drivers?.length) return initial();
    return withSeeds(parsed.drivers, migrateSeeds(parsed.sessions ?? []), parsed.activeDriverId);
  } catch {
    return initial();
  }
}

let state: State = load();
const listeners = new Set<() => void>();

function commit(next: State) {
  state = next;
  try {
    window.localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    /* storage full or blocked — the session continues in memory */
  }
  listeners.forEach((l) => l());
}

function subscribe(l: () => void) {
  listeners.add(l);
  return () => listeners.delete(l);
}

export function useAppState(): State {
  return useSyncExternalStore(subscribe, () => state, () => state);
}

export function getState(): State {
  return state;
}

export function sessionsFor(driverId: string): StoredSession[] {
  // Seeded demo sessions are baseline evidence, never results.
  return state.sessions
    .filter((s) => s.driverId === driverId && !s.seed)
    .sort((a, b) => a.at - b.at);
}

/** Every session that may inform the baseline, seeded ones included. */
export function baselineSessionsFor(driverId: string): StoredSession[] {
  return state.sessions.filter((s) => s.driverId === driverId).sort((a, b) => a.at - b.at);
}

export function baselinePayload(driverId: string) {
  // Quality travels with the features so the engine can keep a noisy morning
  // out of the reference statistics.
  return baselineSessionsFor(driverId).map((s) => ({
    excluded: s.excluded,
    features: s.features,
    quality: typeof s.quality === "number" ? s.quality : 1,
    // Within-session repeat error travels with the session so the engine can
    // replace the literature prior with a measured SEM once three sessions
    // carry one.
    replicateSem: s.replicateSem ?? undefined,
  }));
}

export const actions = {
  selectDriver(id: string) {
    commit({ ...state, activeDriverId: id });
  },

  addDriver(input: { name: string; role: string }) {
    const name = input.name.trim();
    if (!name) return null;
    const initials = name
      .split(/\s+/)
      .map((p) => p[0])
      .join("")
      .slice(0, 2)
      .toUpperCase();
    const driver: Driver = {
      id: `drv-${Date.now().toString(36)}`,
      name,
      role: input.role.trim() || "Fleet driver",
      initials,
      createdAt: Date.now(),
    };
    commit({ ...state, drivers: [...state.drivers, driver], activeDriverId: driver.id });
    return driver;
  },

  updateDriver(id: string, patch: Partial<Pick<Driver, "name" | "role">>) {
    commit({
      ...state,
      drivers: state.drivers.map((d) => (d.id === id ? { ...d, ...patch } : d)),
    });
  },

  removeDriver(id: string) {
    const drivers = state.drivers.filter((d) => d.id !== id);
    if (!drivers.length) return;
    commit({
      drivers,
      sessions: state.sessions.filter((s) => s.driverId !== id),
      activeDriverId: state.activeDriverId === id ? drivers[0].id : state.activeDriverId,
    });
  },

  addSession(session: StoredSession) {
    commit({ ...state, sessions: [...state.sessions, session] });
  },

  toggleExcluded(sessionId: string) {
    commit({
      ...state,
      sessions: state.sessions.map((s) => (s.id === sessionId ? { ...s, excluded: !s.excluded } : s)),
    });
  },

  removeSession(sessionId: string) {
    commit({ ...state, sessions: state.sessions.filter((s) => s.id !== sessionId) });
  },

  clearDriverHistory(driverId: string) {
    commit({ ...state, sessions: state.sessions.filter((s) => s.driverId !== driverId) });
  },

  /** Restore the demo profile to its shipped state (any real takes are dropped). */
  resetDemo() {
    commit({
      ...state,
      drivers: state.drivers.some((d) => d.id === DEMO_DRIVER.id)
        ? state.drivers
        : [DEMO_DRIVER, ...state.drivers],
      sessions: [
        ...state.sessions.filter((s) => s.driverId !== DEMO_DRIVER.id),
        ...DEMO_BASELINE.map((s) => ({ ...s })),
      ],
      activeDriverId: DEMO_DRIVER.id,
    });
  },

  resetAll() {
    commit(initial());
  },
};

export function activeDriver(s: State): Driver {
  return s.drivers.find((d) => d.id === s.activeDriverId) ?? s.drivers[0];
}
