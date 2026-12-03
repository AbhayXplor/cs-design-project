/**
 * Real-Time Vocal Prosody & Acoustic Biomarkers DSP Engine
 * Implements physical acoustic feature extraction inspired by openSMILE & eGeMAPS:
 * - Fundamental Frequency (F0 / Pitch) via Normalized Autocorrelation & Parabolic Interpolation
 * - Pitch Instability / Micro-Jitter (vocal tremor indication of stress/anxiety)
 * - RMS Energy (dB) & Amplitude Shimmer (vocal intensity and dynamic variability)
 * - Spectral Centroid (Vocal Brightness & Timbre tension)
 * - Physical Vocal Arousal Index [-1, 1] for Russell's Circumplex Model
 */

export interface LiveAcousticSample {
  f0Hz: number; // Fundamental pitch in Hz (0 if unvoiced/silent)
  pitchStability: number; // 0.0 (erratic/tremor) to 1.0 (rock steady)
  jitter: number; // cycle-to-cycle frequency variation (0.0 to 1.0)
  rmsDb: number; // Decibel level (-60dB to 0dB)
  energyNormalized: number; // 0.0 to 1.0
  shimmer: number; // amplitude fluctuation (0.0 to 1.0)
  spectralCentroidHz: number; // Center frequency of spectral energy
  spectralBrightness: "dark/somber" | "warm/balanced" | "bright/tense" | "sharp/strained";
  physicalArousal: number; // -1.0 (subdued/lethargic) to +1.0 (hyper-activated/intense)
  isVoiced: boolean;
  // DAIC-WOZ (COVAREP/openSMILE) Empirical Biomarkers
  pitchSemitoneRange: number; // Dynamic pitch range in semitones (flat affect < 2.5 st, normal 4.0-8.0 st)
  pitchVariabilityHz: number; // Standard deviation of fundamental pitch F0
  pauseRatio: number; // Fraction of turn in silence/pause (0.0 to 1.0; fatigue > 0.45)
}

export class AcousticProsodyAnalyzer {
  private analyser: AnalyserNode;
  private timeData: Float32Array;
  private freqData: Uint8Array;
  private sampleRate: number;
  private f0History: number[] = [];
  private ampHistory: number[] = [];
  private voiceActivityHistory: boolean[] = [];
  private maxHistory = 24;
  private maxVoiceHistory = 36;

  constructor(analyserNode: AnalyserNode) {
    this.analyser = analyserNode;
    this.sampleRate = analyserNode.context.sampleRate;
    this.timeData = new Float32Array(analyserNode.fftSize);
    this.freqData = new Uint8Array(analyserNode.frequencyBinCount);
  }

  /**
   * Samples current audio frame and computes acoustic biomarkers
   */
  public analyzeFrame(): LiveAcousticSample {
    this.analyser.getFloatTimeDomainData(this.timeData);
    this.analyser.getByteFrequencyData(this.freqData);

    // 1. RMS Energy Calculation
    let sumSquares = 0;
    for (let i = 0; i < this.timeData.length; i++) {
      const val = this.timeData[i];
      sumSquares += val * val;
    }
    const rms = Math.sqrt(sumSquares / this.timeData.length);
    const rmsDb = Math.max(-60, 20 * Math.log10(rms + 1e-6));
    const energyNormalized = Math.min(1, Math.max(0, (rmsDb + 60) / 55));

    const isVoiced = rms > 0.012;

    // 2. Fundamental Frequency (F0) using Autocorrelation with Parabolic Interpolation
    let f0 = 0;
    if (isVoiced) {
      f0 = this.detectF0Autocorrelation(this.timeData, this.sampleRate);
    }

    if (f0 > 0) {
      this.f0History.push(f0);
      if (this.f0History.length > this.maxHistory) this.f0History.shift();
    }
    this.ampHistory.push(rms);
    if (this.ampHistory.length > this.maxHistory) this.ampHistory.shift();

    // 3. Jitter & Pitch Stability
    let jitter = 0;
    let pitchStability = 1.0;
    if (this.f0History.length >= 4) {
      let diffSum = 0;
      let meanF0 = 0;
      for (let i = 0; i < this.f0History.length; i++) {
        meanF0 += this.f0History[i];
        if (i > 0) {
          diffSum += Math.abs(this.f0History[i] - this.f0History[i - 1]);
        }
      }
      meanF0 /= this.f0History.length;
      if (meanF0 > 0) {
        jitter = Math.min(1, (diffSum / (this.f0History.length - 1)) / (meanF0 * 0.15));
        pitchStability = Math.max(0, 1 - jitter);
      }
    }

    // 4. Amplitude Shimmer
    let shimmer = 0;
    if (this.ampHistory.length >= 4) {
      let ampDiff = 0;
      let meanAmp = 0;
      for (let i = 0; i < this.ampHistory.length; i++) {
        meanAmp += this.ampHistory[i];
        if (i > 0) {
          ampDiff += Math.abs(this.ampHistory[i] - this.ampHistory[i - 1]);
        }
      }
      meanAmp /= this.ampHistory.length;
      if (meanAmp > 0) {
        shimmer = Math.min(1, (ampDiff / (this.ampHistory.length - 1)) / (meanAmp * 0.3));
      }
    }

    // 5. Spectral Centroid Calculation (Vocal Brightness / Timbre)
    let numSum = 0;
    let denSum = 0;
    const binWidth = (this.sampleRate / 2) / this.freqData.length;

    for (let k = 0; k < this.freqData.length; k++) {
      const amp = this.freqData[k];
      const freq = k * binWidth;
      numSum += freq * amp;
      denSum += amp;
    }
    const spectralCentroid = denSum > 0 ? numSum / denSum : 800;

    let spectralBrightness: LiveAcousticSample["spectralBrightness"] = "warm/balanced";
    if (spectralCentroid < 950) {
      spectralBrightness = "dark/somber";
    } else if (spectralCentroid < 1650) {
      spectralBrightness = "warm/balanced";
    } else if (spectralCentroid < 2400) {
      spectralBrightness = "bright/tense";
    } else {
      spectralBrightness = "sharp/strained";
    }

    // 6. Physical Vocal Arousal Index (-1.0 to +1.0)
    // Low: quiet volume, lower pitch, subdued brightness
    // High: loud intensity, elevated pitch, high spectral brightness
    let normalizedF0 = 0.5;
    if (f0 > 0) {
      normalizedF0 = Math.min(1, Math.max(0, (f0 - 80) / 280)); // 80Hz - 360Hz typical vocal range
    }
    const normalizedCentroid = Math.min(1, Math.max(0, (spectralCentroid - 600) / 2200));

    // Arousal index is a weighted acoustic combination mapped to [-1, 1]
    const rawArousal = 0.45 * energyNormalized + 0.35 * normalizedF0 + 0.20 * normalizedCentroid;
    const physicalArousal = Math.max(-1, Math.min(1, (rawArousal - 0.4) * 2.5));

    this.voiceActivityHistory.push(isVoiced);
    if (this.voiceActivityHistory.length > this.maxVoiceHistory) this.voiceActivityHistory.shift();

    // 7. DAIC-WOZ Empirical Biomarkers Calculation
    // A. Pause-to-speech ratio (fraction of frames unvoiced/silent)
    const silentFrames = this.voiceActivityHistory.filter((v) => !v).length;
    const pauseRatio = this.voiceActivityHistory.length > 0 
      ? parseFloat((silentFrames / this.voiceActivityHistory.length).toFixed(2)) 
      : 0.2;

    // B. Pitch Semitone Dynamic Range & F0 Standard Deviation
    let pitchSemitoneRange = 4.5;
    let pitchVariabilityHz = 22;
    if (this.f0History.length >= 4) {
      let minF0 = Infinity;
      let maxF0 = -Infinity;
      let sumF0 = 0;
      for (const val of this.f0History) {
        if (val < minF0) minF0 = val;
        if (val > maxF0) maxF0 = val;
        sumF0 += val;
      }
      const meanF0 = sumF0 / this.f0History.length;
      let varSum = 0;
      for (const val of this.f0History) {
        varSum += (val - meanF0) * (val - meanF0);
      }
      pitchVariabilityHz = Math.round(Math.sqrt(varSum / this.f0History.length));
      if (minF0 > 50 && maxF0 >= minF0) {
        // 12 * log2(f_max / f_min) = semitone span
        pitchSemitoneRange = parseFloat((12 * (Math.log(maxF0 / minF0) / Math.LN2)).toFixed(1));
      }
    }

    return {
      f0Hz: Math.round(f0),
      pitchStability: parseFloat(pitchStability.toFixed(2)),
      jitter: parseFloat(jitter.toFixed(2)),
      rmsDb: Math.round(rmsDb),
      energyNormalized: parseFloat(energyNormalized.toFixed(2)),
      shimmer: parseFloat(shimmer.toFixed(2)),
      spectralCentroidHz: Math.round(spectralCentroid),
      spectralBrightness,
      physicalArousal: parseFloat(physicalArousal.toFixed(2)),
      isVoiced,
      pitchSemitoneRange,
      pitchVariabilityHz,
      pauseRatio,
    };
  }

  /**
   * Fast normalized autocorrelation with parabolic interpolation for accurate F0
   */
  private detectF0Autocorrelation(buffer: Float32Array, sampleRate: number): number {
    const minFreq = 75; // Lowest human vocal fundamental pitch
    const maxFreq = 480; // Highest human speaking pitch

    const maxLag = Math.floor(sampleRate / minFreq);
    const minLag = Math.floor(sampleRate / maxFreq);

    if (maxLag >= buffer.length) return 0;

    let bestLag = -1;
    let maxCorr = -1;

    for (let lag = minLag; lag <= maxLag; lag++) {
      let corr = 0;
      let energy1 = 0;
      let energy2 = 0;

      const len = buffer.length - lag;
      for (let i = 0; i < len; i += 2) { // Subsampled for CPU efficiency
        const val1 = buffer[i];
        const val2 = buffer[i + lag];
        corr += val1 * val2;
        energy1 += val1 * val1;
        energy2 += val2 * val2;
      }

      const denom = Math.sqrt(energy1 * energy2);
      const normalizedCorr = denom > 0 ? corr / denom : 0;

      if (normalizedCorr > maxCorr) {
        maxCorr = normalizedCorr;
        bestLag = lag;
      }
    }

    // Require strong periodicity threshold
    if (maxCorr < 0.38 || bestLag <= 0) {
      return 0;
    }

    // Parabolic interpolation for sub-bin pitch resolution
    let fractionalLag = bestLag;
    if (bestLag > minLag && bestLag < maxLag) {
      const alpha = this.getLagCorrelation(buffer, bestLag - 1);
      const beta = maxCorr;
      const gamma = this.getLagCorrelation(buffer, bestLag + 1);
      const delta = (alpha - gamma) / (2 * (alpha - 2 * beta + gamma) + 1e-6);
      if (Math.abs(delta) < 1) {
        fractionalLag = bestLag + delta;
      }
    }

    const freq = sampleRate / fractionalLag;
    return freq >= minFreq && freq <= maxFreq ? freq : 0;
  }

  private getLagCorrelation(buffer: Float32Array, lag: number): number {
    let corr = 0;
    let e1 = 0;
    let e2 = 0;
    const len = buffer.length - lag;
    for (let i = 0; i < len; i += 2) {
      const v1 = buffer[i];
      const v2 = buffer[i + lag];
      corr += v1 * v2;
      e1 += v1 * v1;
      e2 += v2 * v2;
    }
    const denom = Math.sqrt(e1 * e2);
    return denom > 0 ? corr / denom : 0;
  }
}
