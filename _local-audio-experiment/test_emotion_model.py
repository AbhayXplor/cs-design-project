"""
Standalone benchmark for a local open-source dimensional emotion model.

NOT part of the voice-shift-readiness app. Nothing here is imported by the app.

Model: audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim
  - 165M params, wav2vec2-large pruned 24 -> 12 transformer layers,
    fine-tuned on MSP-Podcast for arousal / dominance / valence regression.
  - Outputs 3 continuous values in ~[0,1] -> maps directly onto the app's
    Russell VAD coordinates.

Usage:  .venv/Scripts/python test_emotion_model.py [audio.wav]
"""

import json
import os
import sys
import time

import numpy as np
import soundfile as sf

MODEL_ID = "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim"
TARGET_SR = 16000


def load_audio_16k(path):
    audio, sr = sf.read(path, dtype="float32", always_2d=False)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != TARGET_SR:
        # simple linear resample is fine for a benchmark
        n_out = int(round(len(audio) * TARGET_SR / sr))
        x_old = np.linspace(0.0, 1.0, len(audio), endpoint=False)
        x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
        audio = np.interp(x_new, x_old, audio).astype(np.float32)
    return audio, sr


def _emotion_model_class():
    """Wav2Vec2ForSpeechClassification was removed from recent transformers,
    so recreate the exact head this checkpoint was trained with
    (classifier.dense 1024->1024 + tanh, classifier.out_proj 1024->3 + sigmoid)."""
    import torch.nn as nn
    from transformers import Wav2Vec2Model, Wav2Vec2PreTrainedModel

    class RegressionHead(nn.Module):
        def __init__(self, config):
            super().__init__()
            self.dense = nn.Linear(config.hidden_size, config.hidden_size)
            self.dropout = nn.Dropout(config.final_dropout)
            self.out_proj = nn.Linear(config.hidden_size, config.num_labels)

        def forward(self, x):
            import torch as _t

            x = self.dropout(x)
            x = _t.tanh(self.dense(x))
            return self.out_proj(x)

    class EmotionModel(Wav2Vec2PreTrainedModel):
        def __init__(self, config):
            super().__init__(config)
            self.wav2vec2 = Wav2Vec2Model(config)
            self.classifier = RegressionHead(config)
            self.num_labels = getattr(config, "num_labels", 3)

        def forward(self, input_values):
            hidden = self.wav2vec2(input_values)[0]
            pooled = hidden.mean(dim=1)
            logits = self.classifier(pooled)
            return pooled, logits

    return EmotionModel


def build_model(device):
    import torch
    from transformers import AutoProcessor

    processor = AutoProcessor.from_pretrained(MODEL_ID)
    EmotionModel = _emotion_model_class()
    model = EmotionModel.from_pretrained(MODEL_ID)
    model.eval()
    if device == "cuda":
        model = model.half()
    model = model.to(device)
    return processor, model, torch


def infer(processor, model, torch, audio, device, dtype):
    inputs = processor(audio, sampling_rate=TARGET_SR, return_tensors="pt")
    x = inputs["input_values"].to(device=device, dtype=dtype)
    with torch.no_grad():
        out = model(x)
    # this checkpoint returns (pooled_hidden_states, logits)
    logits = out[1] if isinstance(out, tuple) else out.logits
    return logits


def run(device, audio, windows, torch):
    processor, model, torch = build_model(device)
    dtype = torch.float16 if device == "cuda" else torch.float32

    # warmup on each window size
    for secs in sorted(set(windows)):
        infer(processor, model, torch, audio[: TARGET_SR * secs], device, dtype)
    if device == "cuda":
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()

    results = []
    for secs in windows:
        clip = audio[: TARGET_SR * secs]
        times = []
        for _ in range(5):
            if device == "cuda":
                torch.cuda.synchronize()
            t0 = time.perf_counter()
            out = infer(processor, model, torch, clip, device, dtype)
            if device == "cuda":
                torch.cuda.synchronize()
            times.append((time.perf_counter() - t0) * 1000.0)
        vals = out.detach().float().cpu().numpy().reshape(-1).tolist()
        results.append(
            {
                "audio_seconds": secs,
                "latency_ms_median": round(sorted(times)[len(times) // 2], 1),
                "latency_ms_min": round(min(times), 1),
                "rtf": round((sorted(times)[len(times) // 2] / 1000.0) / secs, 3),
                "arousal": round(vals[0], 3),
                "dominance": round(vals[1], 3),
                "valence": round(vals[2], 3),
            }
        )

    peak = None
    if device == "cuda":
        peak = {
            "peak_vram_allocated_mb": round(torch.cuda.max_memory_allocated() / 1e6, 1),
            "peak_vram_reserved_mb": round(torch.cuda.max_memory_reserved() / 1e6, 1),
        }
    del model
    if device == "cuda":
        torch.cuda.empty_cache()
    return {"device": device, "dtype": str(dtype), "results": results, "memory": peak}


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "speech.wav"
    audio, orig_sr = load_audio_16k(path)
    duration = len(audio) / TARGET_SR
    print(f"loaded {path}: {duration:.2f}s @ {orig_sr}Hz -> 16kHz mono", flush=True)

    windows = [2, 4, 8]
    report = {"audio": {"path": path, "seconds": round(duration, 2), "orig_sr": orig_sr}, "runs": []}

    import torch

    report["env"] = {
        "torch": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "cpu_threads": torch.get_num_threads(),
    }

    report["runs"].append(run("cpu", audio, windows, torch))
    if torch.cuda.is_available():
        report["runs"].append(run("cuda", audio, windows, torch))

    print("RESULT_JSON " + json.dumps(report), flush=True)
    with open("benchmark_result.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
