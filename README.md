<div align="center">
  <img src="frontend/assets/petronarm-logo.jpg" alt="PetroNARM AI Logo" width="140" />
  <h1>PetroNARM AI</h1>
  <p><strong>Produced Water Adaptation &amp; Treatment Decision Support System</strong></p>
  <p>
    <a href="https://petronarm-ai.pages.dev/">Live Website</a> ·
    <a href="https://petronarm-ai.pages.dev/dashboard.html">Engineering Dashboard</a> ·
    <a href="https://petronarm-ai.pages.dev/dashboard.html#copilot">PetroNARM Agent</a>
  </p>
</div>

---

## Overview

**PetroNARM AI** is an intelligent engineering decision-support platform for oilfield produced-water characterization, scaling risk screening, treatment-route evaluation, explainable machine learning (SHAP), techno-economic analysis, and bilingual (Arabic/English) AI-assisted engineering decisions.

Produced water is the largest volume byproduct of oil and gas extraction. Its chemistry (high TDS, emulsified oil, suspended solids, and scale-forming ions) varies significantly across wells and over time, making static treatment designs expensive and prone to fouling or compliance violations. PetroNARM AI pairs deterministic engineering validation and modular ML/SHAP adapters with **PetroNARM Agent** — a LangGraph-orchestrated engineering assistant powered by a QLoRA fine-tuned Arabic/English 6B LLM (**PetroNARM 6B Pilot**) alongside **Karnak 6B Base**, **Groq**, and **OpenRouter**.

---

## Live Production Application

- **Landing Page:** https://petronarm-ai.pages.dev/
- **Engineering Dashboard:** https://petronarm-ai.pages.dev/dashboard.html
- **PetroNARM Agent:** https://petronarm-ai.pages.dev/dashboard.html#copilot
- **Backend Health Check:** https://ali-developments--petronarm-backend-fastapi-app.us-east.modal.run/api/v1/health

---

## Visual Overview

| English Dashboard (`LTR`) | Arabic Dashboard (`RTL`) |
|---|---|
| ![English Dashboard](docs/assets/cloud_live_en.png) | ![Arabic Dashboard](docs/assets/cloud_live_ar.png) |

| Side-by-Side Model Comparison (`Karnak 6B` vs `PetroNARM 6B`) | AI Provider Settings (Optional BYOK) |
|---|---|
| ![Compare Models Arabic](docs/assets/cloud_compare_ar.png) | ![AI Provider Settings BYOK](docs/assets/cloud_settings_byok.png) |

---

## Key Capabilities

- **Bilingual Industrial Dashboard (Arabic RTL & English LTR):** Dark/light themes, `IBM Plex Sans Arabic` + `IBM Plex Sans` typography, bidirectional `<bdi dir="ltr">` isolation for engineering units (`TDS = 60,000 mg/L`, `SHAP = +0.28`, `PW-001`), and XSS-safe Markdown/table/equation rendering.
- **PetroNARM Agent (LangGraph):**
  - Gated intent classification and selective tool planning (casual queries and general domain-knowledge questions never trigger unnecessary engineering tools or active sample injection).
  - **Agent Mode** (grounded LangGraph tool orchestration) and **Direct LLM Mode** (raw unverified model evaluation for fair research benchmarking).
  - **Single Model** and **Compare Models** (side-by-side evaluation with independent conversation histories and measured latency/token telemetry).
- **Modular Team Integration Layer (Ports & Adapters):** Stable interfaces with explicit provenance labels (`DEMO_SYNTHETIC`, `MOCK_ADAPTER`, `REAL_MODEL_OUTPUT`, `HUMAN_APPROVED`) and strict `DEMO` vs. `REAL` mode isolation (zero silent fallback).
- **Human-in-the-Loop Safety (ADR-003):** PetroNARM Agent is strictly advisory; hardware actuation and decision confirmations are isolated behind backend safety interlocks and administrator authentication.
- **Public Access with Optional BYOK & Abuse Protection:** Self-hosted models (`PetroNARM 6B Pilot`, `Karnak 6B Base`) and default Groq/OpenRouter credentials work immediately without manual login tokens, protected by per-IP/per-session rate limits, daily IP/global quotas, concurrency caps, and emergency inference shutdown. Users can optionally supply session-only personal Groq/OpenRouter keys (BYOK) with zero silent key fallback.

---

## Production Cloud Architecture (Zero Credit Card)

```mermaid
flowchart LR
    User["Engineer / Browser<br/>(Arabic RTL / English LTR)"] -->|HTTPS| CF["Cloudflare Pages (Free)<br/>petronarm-ai.pages.dev<br/>Static HTML/CSS/JS + BYOK UI"]
    CF -->|HTTPS + CORS + X-Session-ID| Backend["Modal Serverless CPU<br/>FastAPI + LangGraph<br/>0.5 vCPU / 512 MB RAM"]
    Backend -->|Bearer MODAL_AUTH_TOKEN| Karnak["Modal CPU Worker<br/>Karnak 6B Base Q4_K_M<br/>4 vCPU / 6 GB RAM"]
    Backend -->|Bearer MODAL_AUTH_TOKEN| Petro["Modal CPU Worker<br/>PetroNARM 6B Pilot Q4_K_M<br/>4 vCPU / 6 GB RAM"]
    Karnak & Petro --> Vol[("Private Modal Volume<br/>petronarm-models")]
    Backend -->|Default Key or Session BYOK| Groq["Groq Cloud API<br/>(gpt-oss-120b / 20b)"]
    Backend -->|Default Key or Session BYOK| OR["OpenRouter API<br/>(Qwen3.5 / Llama 3.3)"]
    Backend --> Data[("Modal Volume /data<br/>Reports & Daily Quotas")]
```

---

## AI Models & Measured Production Benchmarks

| Model | Role / Stage | Hosting & Runtime | Quantization | Verified Live Production Metrics (Modal CPU `4 vCPU / 6 GB`) |
|---|---|---|---|---|
| **PetroNARM 6B Pilot** (`petronarm:pilot`) | QLoRA Pilot Fine-Tune of Karnak 6B | Private Modal Volume + `llama.cpp` | `GGUF Q4_K_M` (`3.41 GiB`) | Cold start: `22.4 s` · Warm short AR: **`2.86–3.85 s`** (`11.71 tok/s`) · Long AR: **`14.3 s`** · Agent Mode (`PW-001`): `15.8 s` |
| **Karnak 6B Base** (`karnak-6b`) | Base Model (`Applied-Innovation-Center/Karnak-6B-v1.0`, Apache 2.0) | Private Modal Volume + `llama.cpp` | `GGUF Q4_K_M` (`~3.7 GB`) | Cold start: `40.9 s` · Warm short AR: **`4.27–5.98 s`** (`7.95 tok/s`) · Long AR: `66.8 s` |
| **Groq Cloud** | External Cloud LLM (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `llama-3.3-70b-versatile`) | Groq API (Default Secret or Session BYOK) | Cloud | Sub-second to ~3s |
| **OpenRouter** | External Cloud LLM (`qwen/qwen3.5-9b`, `meta-llama/llama-3.3-70b-instruct`) | OpenRouter API (Default Secret or Session BYOK) | Cloud | Verified `200 OK` |

> **Honest Scope & Current Limitations:**
> - All 6 engineering service adapters (`risk`, `module`, `recommendation`, `cost`, `explainability`, `hardware`) currently run deterministic **`DEMO` / `Mock*`** simulation implementations ready to swap for real ML team adapters via `ServiceRegistry`.
> - Self-hosted 6B inference currently runs on **Modal Starter CPU** (zero credit card, covered by \$30/mo free credits). Switching to CUDA T4 GPUs requires only setting `MODAL_USE_GPU=1` after adding a payment method on Modal.
> - `PetroNARM 6B Pilot` is a pilot fine-tune; a larger domain fine-tune is planned as a drop-in GGUF replacement.

---

## Repository Structure

```text
PetroNARM-AI/
├── frontend/                   # Production PetroNARM AI dashboard (Cloudflare Pages)
│   ├── index.html              # Landing page
│   ├── dashboard.html          # Main engineering dashboard & PetroNARM Agent
│   ├── agent-playground.js     # Agent & Compare Models controller
│   ├── script.js               # Navigation, charts, settings, BYOK UI
│   ├── style.css               # Light/dark theme, RTL/LTR logical CSS
│   ├── js/                     # config.js, api.js, i18n.js, markdown.js, charts.js, state.js, env.js
│   └── assets/                 # Official PetroNARM AI logo
├── backend/                    # Production FastAPI + LangGraph backend
│   ├── app/                    # API routes, LangGraph agent, planner, tools, security, adapters
│   ├── tests/                  # Full regression, routing, i18n/bidi, and cloud security suite
│   ├── requirements.txt        # CPU-only production Python dependencies
│   └── Dockerfile              # Production container image
├── deploy/
│   ├── modal/                  # modal_backend_app.py & modal_llm_service.py
│   └── cloudflare/             # _headers & Cloudflare Pages guide
├── models/                     # model_manifest.json, Modelfile, storage policy (no .gguf weights)
├── fine-tuning/notebooks/      # Sanitized QLoRA fine-tuning notebook (PetroNARM_AI.ipynb)
├── docs/                       # Deployment guide & verified production screenshots
├── .github/workflows/          # CI regression/security checks & manual-only deploy workflow
├── .env.example                # Safe environment variable template (no secrets)
├── CONTRIBUTING.md
├── SECURITY.md
└── CHANGELOG.md
```

---

## Local Development Setup

### 1. Backend (FastAPI + LangGraph)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env   # Fill in GROQ_API_KEY / OPENROUTER_API_KEY if desired
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend
```bash
cd frontend
python -m http.server 3000
# Open http://127.0.0.1:3000/dashboard.html
```

### 3. Local Ollama Models (Optional)
```bash
ollama create petronarm:pilot -f models/Modelfile.petronarm-pilot
ollama run petronarm:pilot
```

### 4. Run Tests
```bash
cd backend
pytest tests -q
```

---

## Cloud Deployment

Full deployment, secret rotation, and rollback instructions are documented in [docs/deployment/CLOUD_DEPLOYMENT_GUIDE.md](docs/deployment/CLOUD_DEPLOYMENT_GUIDE.md).

- **Modal Backend:** `modal deploy deploy/modal/modal_backend_app.py`
- **Modal LLM Workers:** `modal deploy deploy/modal/modal_llm_service.py`
- **Cloudflare Pages Frontend:** `npx wrangler pages deploy frontend --project-name=petronarm-ai`

---

## Contributors

- **Ali Mostafa (`@Ali-Developments`)** — System Architecture, LangGraph Agent, QLoRA Fine-Tuning, Frontend & Cloud Deployment.
- **Graduation Project Engineering Team Slots:** Risk Prediction (Rana & Hesham), Treatment Modules (Ahmed & Aya), Route Optimization (Nada & Rana), SHAP & Economics (Ali & Roya).

