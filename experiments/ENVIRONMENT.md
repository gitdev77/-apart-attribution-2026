# ENVIRONMENT.md — measurement and integration environments

## Measurement device (all research records; single-device policy C7)

| Item | Value |
|---|---|
| Device | Apple M3, 8 GB RAM (`device_id = mac-m3-01`) |
| OS | macOS 26.5.1 (build 25F80) |
| Python | 3.13.1 (system framework build), standard library + numpy 2.4.3 (`experiments/requirements.txt`) |
| Model server | Ollama 0.40.21, local only (`http://localhost:11434`) |
| Model | `qwen2.5:1.5b`, ID 65ec06548149, Q4_K_M, 1.5B parameters; Ollama's default system prompt |
| Sampling | temperature 0.7, num_predict 96, JSON format, per-step seed = pair_seed × 1000 + action index |

Each `sessions.jsonl` header repeats the Python, numpy, platform and Ollama values as recorded at generation time.

## Analysis integration (not used for measurement)

`.venv/` (git-ignored) is pinned to Medha's ASUS analysis environment so `analysis/stats.py` gives the same results on both machines: numpy 2.4.5, pandas 3.0.3, scipy 1.17.1, matplotlib 3.10.9 (`experiments/requirements-analysis.txt`). The generator never runs in this venv.

## Reproducibility notes

- **Determinism:** fixed seeds make reruns on the same device, model build and Ollama version reproducible (verified 11 Dec: a regenerated pilot_r2 pair was event-for-event identical to the committed log; see PROGRESS.md). Results across hardware or Ollama versions may differ, because GPU kernels and quantized arithmetic are not guaranteed to be bit-identical.
- **Timing:** event timing is virtual, so wall-clock speed never changes the records. Only the text the model returns can differ.
- **Main split:** frozen. Verify with `shasum -a 256 -c data/CHECKSUMS.sha256`. Do not regenerate it unless DECISIONS.md records a gate decision to discard it.
