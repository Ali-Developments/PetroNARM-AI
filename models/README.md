# PetroNARM AI — Model Artifacts & Storage Policy

Multi-gigabyte model weights (`.gguf`, `.safetensors`, `.bin`, checkpoints) are **excluded from GitHub** and stored in the private Modal Volume **`petronarm-models`**.

## Registered Self-Hosted Models

| Model | Stage | Format | Size | SHA-256 | Storage |
|---|---|---|---|---|---|
| **PetroNARM 6B Pilot** (`petronarm:pilot`) | Pilot QLoRA Fine-Tune | GGUF `Q4_K_M` | `3,664,677,952` bytes | `1f7801246ee3a4d27ad01d0cbf7cea537cb2336e8a57697355b9dec31f84a9b2` | Private Modal Volume `/models/PetroNarm-6B-Pilot-Q4_K_M.gguf` |
| **Karnak 6B Base** (`karnak-6b`) | Original Pretrained Base (`Applied-Innovation-Center/Karnak-6B-v1.0`, Apache 2.0) | GGUF `Q4_K_M` | ~3.7 GB | Verified on HF Hub | Private Modal Volume `/models/Karnak-6B-v1.0.Q4_K_M.gguf` |

> **Pilot vs. Final Model:** `PetroNARM 6B Pilot` is the current QLoRA pilot fine-tune evaluated head-to-head against `Karnak 6B Base`. A future full-scale domain fine-tune can be swapped into `/models/` via configuration without modifying the LangGraph agent architecture.

## Local Ollama Development
To run `PetroNARM 6B Pilot` locally with Ollama (preserving exact ChatML special tokens and stop tokens):
```bash
ollama create petronarm:pilot -f models/Modelfile.petronarm-pilot
```

