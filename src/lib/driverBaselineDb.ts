import { DriverBaseline, DailyCheckInRecord, ShiftWarningTier, EmotionType, CongruenceStatus } from "../types";

const STORAGE_KEY = "rta_driver_baselines_v3";

export const INITIAL_DRIVERS: Record<string, DriverBaseline> = {
  "driver-1": {
    driverId: "driver-1",
    driverName: "Captain Ahmed",
    driverRole: "Senior Airport Fleet Captain",
    avatarInitials: "CA",
    calibrationDays: 7,
    isCalibrated: true,
    avgPitchHz: 125,
    pitchStdDev: 8,
    avgVolumeDb: -30,
    avgLatencyMs: 900,
    historyScores: [92, 88, 90, 85, 94, 91, 89],
    vocalArchetype: "balanced",
    archetypeDescription: "Well-modulated vocal dynamics with clear pitch variance and steady response timing.",
    recentSessions: [
      {
        sessionId: "sess-ahmed-1",
        dayNumber: 1,
        date: "6 days ago",
        readinessScore: 92,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 126,
        volumeDb: -30,
        latencyMs: 880,
        durationSeconds: 142,
        notes: "Shift start nominal.",
      },
      {
        sessionId: "sess-ahmed-2",
        dayNumber: 2,
        date: "5 days ago",
        readinessScore: 88,
        warningTier: "green",
        primaryEmotion: "confident",
        congruence: "congruent",
        pitchHz: 124,
        volumeDb: -31,
        latencyMs: 910,
        durationSeconds: 110,
      },
      {
        sessionId: "sess-ahmed-3",
        dayNumber: 3,
        date: "4 days ago",
        readinessScore: 90,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 125,
        volumeDb: -29,
        latencyMs: 890,
        durationSeconds: 165,
      },
      {
        sessionId: "sess-ahmed-4",
        dayNumber: 4,
        date: "3 days ago",
        readinessScore: 85,
        warningTier: "green",
        primaryEmotion: "neutral",
        congruence: "congruent",
        pitchHz: 122,
        volumeDb: -32,
        latencyMs: 940,
        durationSeconds: 130,
      },
      {
        sessionId: "sess-ahmed-5",
        dayNumber: 5,
        date: "2 days ago",
        readinessScore: 94,
        warningTier: "green",
        primaryEmotion: "happy",
        congruence: "congruent",
        pitchHz: 128,
        volumeDb: -29,
        latencyMs: 860,
        durationSeconds: 95,
      },
      {
        sessionId: "sess-ahmed-6",
        dayNumber: 6,
        date: "Yesterday",
        readinessScore: 91,
        warningTier: "green",
        primaryEmotion: "confident",
        congruence: "congruent",
        pitchHz: 126,
        volumeDb: -30,
        latencyMs: 890,
        durationSeconds: 120,
      },
      {
        sessionId: "sess-ahmed-7",
        dayNumber: 7,
        date: "Baseline Day",
        readinessScore: 89,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 125,
        volumeDb: -30,
        latencyMs: 900,
        durationSeconds: 140,
      },
    ],
  },

  "driver-2": {
    driverId: "driver-2",
    driverName: "Captain Vikram",
    driverRole: "Metro Transit & City Feeder Pilot",
    avatarInitials: "CV",
    calibrationDays: 7,
    isCalibrated: true,
    avgPitchHz: 105,
    pitchStdDev: 6,
    avgVolumeDb: -32,
    avgLatencyMs: 850,
    historyScores: [85, 87, 84, 88, 86, 85, 87],
    vocalArchetype: "monotone_low",
    archetypeDescription: "Naturally deep and flat pitch modulation (105 Hz). Personal baseline prevents false fatigue alerts.",
    recentSessions: [
      {
        sessionId: "sess-vikram-1",
        dayNumber: 1,
        date: "6 days ago",
        readinessScore: 85,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 104,
        volumeDb: -32,
        latencyMs: 840,
        durationSeconds: 135,
      },
      {
        sessionId: "sess-vikram-2",
        dayNumber: 2,
        date: "5 days ago",
        readinessScore: 87,
        warningTier: "green",
        primaryEmotion: "neutral",
        congruence: "congruent",
        pitchHz: 106,
        volumeDb: -31,
        latencyMs: 850,
        durationSeconds: 120,
      },
      {
        sessionId: "sess-vikram-3",
        dayNumber: 3,
        date: "4 days ago",
        readinessScore: 84,
        warningTier: "green",
        primaryEmotion: "neutral",
        congruence: "congruent",
        pitchHz: 105,
        volumeDb: -33,
        latencyMs: 860,
        durationSeconds: 150,
      },
      {
        sessionId: "sess-vikram-4",
        dayNumber: 4,
        date: "3 days ago",
        readinessScore: 88,
        warningTier: "green",
        primaryEmotion: "confident",
        congruence: "congruent",
        pitchHz: 107,
        volumeDb: -31,
        latencyMs: 830,
        durationSeconds: 110,
      },
      {
        sessionId: "sess-vikram-5",
        dayNumber: 5,
        date: "2 days ago",
        readinessScore: 86,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 105,
        volumeDb: -32,
        latencyMs: 850,
        durationSeconds: 140,
      },
      {
        sessionId: "sess-vikram-6",
        dayNumber: 6,
        date: "Yesterday",
        readinessScore: 85,
        warningTier: "green",
        primaryEmotion: "neutral",
        congruence: "congruent",
        pitchHz: 104,
        volumeDb: -32,
        latencyMs: 860,
        durationSeconds: 125,
      },
      {
        sessionId: "sess-vikram-7",
        dayNumber: 7,
        date: "Baseline Day",
        readinessScore: 87,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 105,
        volumeDb: -32,
        latencyMs: 850,
        durationSeconds: 130,
      },
    ],
  },

  "driver-3": {
    driverId: "driver-3",
    driverName: "Captain Priya",
    driverRole: "Express Highway Shuttle Captain",
    avatarInitials: "CP",
    calibrationDays: 7,
    isCalibrated: true,
    avgPitchHz: 175,
    pitchStdDev: 9,
    avgVolumeDb: -42,
    avgLatencyMs: 1000,
    historyScores: [90, 89, 93, 88, 91, 90, 92],
    vocalArchetype: "soft_spoken",
    archetypeDescription: "Naturally quiet voice (-42 dB). Studio pre-amp gain & calibrated baseline prevent false lethargy flags.",
    recentSessions: [
      {
        sessionId: "sess-priya-1",
        dayNumber: 1,
        date: "6 days ago",
        readinessScore: 90,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 174,
        volumeDb: -42,
        latencyMs: 980,
        durationSeconds: 160,
      },
      {
        sessionId: "sess-priya-2",
        dayNumber: 2,
        date: "5 days ago",
        readinessScore: 89,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 173,
        volumeDb: -43,
        latencyMs: 1010,
        durationSeconds: 145,
      },
      {
        sessionId: "sess-priya-3",
        dayNumber: 3,
        date: "4 days ago",
        readinessScore: 93,
        warningTier: "green",
        primaryEmotion: "happy",
        congruence: "congruent",
        pitchHz: 178,
        volumeDb: -41,
        latencyMs: 970,
        durationSeconds: 110,
      },
      {
        sessionId: "sess-priya-4",
        dayNumber: 4,
        date: "3 days ago",
        readinessScore: 88,
        warningTier: "green",
        primaryEmotion: "neutral",
        congruence: "congruent",
        pitchHz: 172,
        volumeDb: -43,
        latencyMs: 1030,
        durationSeconds: 155,
      },
      {
        sessionId: "sess-priya-5",
        dayNumber: 5,
        date: "2 days ago",
        readinessScore: 91,
        warningTier: "green",
        primaryEmotion: "confident",
        congruence: "congruent",
        pitchHz: 176,
        volumeDb: -41,
        latencyMs: 990,
        durationSeconds: 120,
      },
      {
        sessionId: "sess-priya-6",
        dayNumber: 6,
        date: "Yesterday",
        readinessScore: 90,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 175,
        volumeDb: -42,
        latencyMs: 1000,
        durationSeconds: 130,
      },
      {
        sessionId: "sess-priya-7",
        dayNumber: 7,
        date: "Baseline Day",
        readinessScore: 92,
        warningTier: "green",
        primaryEmotion: "calm",
        congruence: "congruent",
        pitchHz: 175,
        volumeDb: -42,
        latencyMs: 1000,
        durationSeconds: 140,
      },
    ],
  },

  "driver-4": {
    driverId: "driver-4",
    driverName: "Captain Salem",
    driverRole: "Inter-City Luxury Fleet Specialist",
    avatarInitials: "CS",
    calibrationDays: 7,
    isCalibrated: true,
    avgPitchHz: 160,
    pitchStdDev: 11,
    avgVolumeDb: -24,
    avgLatencyMs: 720,
    historyScores: [94, 91, 95, 93, 90, 96, 92],
    vocalArchetype: "energetic_high",
    archetypeDescription: "Naturally loud and rapid speaking cadence. Baseline normalizes for assertive vocal projections.",
    recentSessions: [
      {
        sessionId: "sess-salem-1",
        dayNumber: 1,
        date: "6 days ago",
        readinessScore: 94,
        warningTier: "green",
        primaryEmotion: "excited",
        congruence: "congruent",
        pitchHz: 162,
        volumeDb: -24,
        latencyMs: 710,
        durationSeconds: 85,
      },
      {
        sessionId: "sess-salem-2",
        dayNumber: 2,
        date: "5 days ago",
        readinessScore: 91,
        warningTier: "green",
        primaryEmotion: "confident",
        congruence: "congruent",
        pitchHz: 158,
        volumeDb: -25,
        latencyMs: 740,
        durationSeconds: 90,
      },
      {
        sessionId: "sess-salem-3",
        dayNumber: 3,
        date: "4 days ago",
        readinessScore: 95,
        warningTier: "green",
        primaryEmotion: "happy",
        congruence: "congruent",
        pitchHz: 164,
        volumeDb: -23,
        latencyMs: 700,
        durationSeconds: 80,
      },
      {
        sessionId: "sess-salem-4",
        dayNumber: 4,
        date: "3 days ago",
        readinessScore: 93,
        warningTier: "green",
        primaryEmotion: "confident",
        congruence: "congruent",
        pitchHz: 160,
        volumeDb: -24,
        latencyMs: 730,
        durationSeconds: 95,
      },
      {
        sessionId: "sess-salem-5",
        dayNumber: 5,
        date: "2 days ago",
        readinessScore: 90,
        warningTier: "green",
        primaryEmotion: "neutral",
        congruence: "congruent",
        pitchHz: 156,
        volumeDb: -25,
        latencyMs: 750,
        durationSeconds: 100,
      },
      {
        sessionId: "sess-salem-6",
        dayNumber: 6,
        date: "Yesterday",
        readinessScore: 96,
        warningTier: "green",
        primaryEmotion: "excited",
        congruence: "congruent",
        pitchHz: 165,
        volumeDb: -23,
        latencyMs: 690,
        durationSeconds: 85,
      },
      {
        sessionId: "sess-salem-7",
        dayNumber: 7,
        date: "Baseline Day",
        readinessScore: 92,
        warningTier: "green",
        primaryEmotion: "confident",
        congruence: "congruent",
        pitchHz: 160,
        volumeDb: -24,
        latencyMs: 720,
        durationSeconds: 90,
      },
    ],
  },

  "driver-new": {
    driverId: "driver-new",
    driverName: "Captain Zayd",
    driverRole: "Probationary Fleet Driver (Week 1 Onboarding)",
    avatarInitials: "CZ",
    calibrationDays: 1,
    isCalibrated: false,
    avgPitchHz: 130,
    pitchStdDev: 14,
    avgVolumeDb: -33,
    avgLatencyMs: 1100,
    historyScores: [82],
    vocalArchetype: "calibrating",
    archetypeDescription: "Onboarding Week: System collecting 7 consecutive daily check-ins before setting permanent baseline.",
    recentSessions: [
      {
        sessionId: "sess-zayd-1",
        dayNumber: 1,
        date: "Day 1 (Today)",
        readinessScore: 82,
        warningTier: "green",
        primaryEmotion: "neutral",
        congruence: "congruent",
        pitchHz: 130,
        volumeDb: -33,
        latencyMs: 1100,
        durationSeconds: 160,
        notes: "Initial baseline sample logged.",
      },
    ],
  },
};

/**
 * Loads all driver baselines from localStorage, merging with defaults if missing
 */
export function loadAllDriverBaselines(): Record<string, DriverBaseline> {
  if (typeof window === "undefined") {
    return INITIAL_DRIVERS;
  }
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      // Ensure any new drivers in INITIAL_DRIVERS are preserved
      return { ...INITIAL_DRIVERS, ...parsed };
    }
  } catch (err) {
    console.warn("Failed to load driver baselines from localStorage:", err);
  }
  return INITIAL_DRIVERS;
}

/**
 * Saves all driver baselines to localStorage
 */
export function saveDriverBaselines(data: Record<string, DriverBaseline>): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  } catch (err) {
    console.error("Failed to persist driver baselines to localStorage:", err);
  }
}

/**
 * Recalculates 7-Day Rolling Averages with outlier rejection
 * (Prevents one bad sleep night or migraine day from ruining future baselines)
 */
export function recalculateRollingBaseline(sessions: DailyCheckInRecord[]): {
  avgPitch: number;
  avgVolume: number;
  avgLatency: number;
  avgScore: number;
} {
  if (sessions.length === 0) {
    return { avgPitch: 130, avgVolume: -32, avgLatency: 950, avgScore: 85 };
  }

  // Filter out any explicitly marked outlier sessions
  const validSessions = sessions.filter((s) => !s.isOutlier);
  const pool = validSessions.length > 0 ? validSessions : sessions;

  // Take the most recent 7 sessions for rolling window
  const window7 = pool.slice(-7);

  const avgPitch = Math.round(window7.reduce((acc, s) => acc + s.pitchHz, 0) / window7.length);
  const avgVolume = Math.round((window7.reduce((acc, s) => acc + s.volumeDb, 0) / window7.length) * 10) / 10;
  const avgLatency = Math.round(window7.reduce((acc, s) => acc + s.latencyMs, 0) / window7.length);
  const avgScore = Math.round(window7.reduce((acc, s) => acc + s.readinessScore, 0) / window7.length);

  return { avgPitch, avgVolume, avgLatency, avgScore };
}

/**
 * Records a new check-in session for a driver and updates their 7-day rolling baseline
 */
export function logDailySession(
  driverId: string,
  session: Omit<DailyCheckInRecord, "sessionId" | "dayNumber" | "date">
): DriverBaseline {
  const all = loadAllDriverBaselines();
  const current = all[driverId] || INITIAL_DRIVERS[driverId] || INITIAL_DRIVERS["driver-1"];

  const nextDayNumber = current.recentSessions.length + 1;
  const newRecord: DailyCheckInRecord = {
    ...session,
    sessionId: `sess-${driverId}-${Date.now()}`,
    dayNumber: nextDayNumber,
    date: "Today (Just now)",
  };

  const updatedSessions = [...current.recentSessions, newRecord];
  const newCalibrationDays = Math.min(7, current.calibrationDays + 1);
  const isNowCalibrated = newCalibrationDays >= 7 || current.isCalibrated;

  const rolling = recalculateRollingBaseline(updatedSessions);

  const updatedDriver: DriverBaseline = {
    ...current,
    calibrationDays: newCalibrationDays,
    isCalibrated: isNowCalibrated,
    avgPitchHz: rolling.avgPitch,
    avgVolumeDb: rolling.avgVolume,
    avgLatencyMs: rolling.avgLatency,
    historyScores: [...current.historyScores, session.readinessScore].slice(-14),
    recentSessions: updatedSessions,
  };

  all[driverId] = updatedDriver;
  saveDriverBaselines(all);
  return updatedDriver;
}

/**
 * Resets a driver to Day 1 calibration onboarding
 */
export function resetDriverToDay1(driverId: string): DriverBaseline {
  const all = loadAllDriverBaselines();
  const current = all[driverId] || INITIAL_DRIVERS[driverId] || INITIAL_DRIVERS["driver-1"];

  const day1Record: DailyCheckInRecord = {
    sessionId: `sess-${driverId}-day1-${Date.now()}`,
    dayNumber: 1,
    date: "Day 1 (Baseline Inception)",
    readinessScore: 82,
    warningTier: "green",
    primaryEmotion: "neutral",
    congruence: "congruent",
    pitchHz: current.avgPitchHz || 130,
    volumeDb: current.avgVolumeDb || -32,
    latencyMs: current.avgLatencyMs || 1050,
    durationSeconds: 150,
    notes: "Day 1 calibration session logged.",
  };

  const resetDriver: DriverBaseline = {
    ...current,
    calibrationDays: 1,
    isCalibrated: false,
    historyScores: [82],
    recentSessions: [day1Record],
  };

  all[driverId] = resetDriver;
  saveDriverBaselines(all);
  return resetDriver;
}
