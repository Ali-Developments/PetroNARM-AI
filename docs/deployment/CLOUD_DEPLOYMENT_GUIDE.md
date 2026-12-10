# PetroNARM AI — Production Cloud Architecture (Zero Credit Card)

## 1. Live Deployed Architecture (CPU Serverless + Static CDN)

| Component | Platform & Tier | Resource Allocation | Public HTTPS Endpoint |
|---|---|---|---|
| **Frontend** (`PETRONARM-AI`) | **Cloudflare Pages (Free)** | Global static CDN, unlimited bandwidth | `https://petronarm-ai.pages.dev` |
| **Backend** (`FastAPI + LangGraph`) | **Modal Starter (Free \$30/mo credit)** | `0.5 vCPU`, `512 MB RAM`, scale-to-zero (300s), persistent `/data` volume | `https://ali-developments--petronarm-backend-fastapi-app.us-east.modal.run` |
| **Karnak 6B Base** (`karnak-6b`) | **Modal Starter CPU (`llama-server`)** | `4 vCPU`, `6144 MB RAM`, scale-to-zero (120s), `max_containers=1`, private `/models` volume | Authenticated internal Modal endpoint (`MODAL_AUTH_TOKEN`) |
| **PetroNARM 6B Pilot** (`petronarm:pilot`) | **Modal Starter CPU (`llama-server`)** | `4 vCPU`, `6144 MB RAM`, scale-to-zero (120s), `max_containers=1`, private `/models` volume | Authenticated internal Modal endpoint (`MODAL_AUTH_TOKEN`) |
| **External Cloud LLMs** | **Groq Cloud / OpenRouter** | Server-side API keys in Modal Secret `petronarm-backend-secrets` | Proxied exclusively through FastAPI backend |

> **Why CPU instead of GPU on Modal?** Modal Starter provides **\$30/month free compute credits without a credit card** for CPU containers, whereas T4 GPU functions require adding a payment method on file. Setting `MODAL_USE_GPU=1` in `Coding/deploy/modal/modal_llm_service.py` switches both workers to CUDA T4 GPUs immediately if a payment method with a spending cap is added later.

---

## 2. Security & Secret Management
- **Team Access Token (`PETRONARM_ACCESS_TOKEN`):** Stored exclusively in Modal Secret `petronarm-backend-secrets`; never embedded in frontend JS, Git history, or logs. Enforced on all `/api/v1/*` routes except `/api/v1/health` and `/api/v1/ready`.
- **Modal Worker Authentication (`MODAL_AUTH_TOKEN`):** Shared between `petronarm-backend-secrets` and `petronarm-modal-auth`; unauthenticated calls to model workers return `401 Unauthorized`.
- **Rate Limiting & Payload Guard:** `60` RPM general, `20` RPM on `/api/v1/agent/chat`, `1 MB` max payload (`413`).
- **CORS:** Restricted to `https://petronarm-ai.pages.dev` and `^https://.*\.pages\.dev$`.

---

## 3. Authorized Cloud-to-Cloud Model Transfer (Private Google Drive -> Modal Volume)
To transfer the private `PetroNarm-6B-Pilot-Q4_K_M.gguf` (`3,664,677,952` bytes, SHA-256 `1f7801246ee3a4d27ad01d0cbf7cea537cb2336e8a57697355b9dec31f84a9b2`) **without making it public**:

```powershell
cd "D:\NINU\Graduation Project\PW-ADAPT\PW-ADAPT\Coding"
modal run deploy/modal/modal_llm_service.py::download_petronarm_from_gdrive --file-id 1iQEyhW680IHr0xEGUpUYOddKyNJzWkMa --gdrive-access-token "<YOUR_OAUTH_ACCESS_TOKEN>"
```

Or from an authenticated **Google Colab** cell (already authorized to your private Google Drive, zero public sharing):
```python
from google.colab import drive
drive.mount('/content/drive')
!pip install -q modal
# Run `modal token set --token-id ... --token-secret ...` then:
!modal volume put petronarm-models "/content/drive/MyDrive/<path>/PetroNarm-6B-Pilot-Q4_K_M.gguf" /PetroNarm-6B-Pilot-Q4_K_M.gguf --force
```

---

## 4. Modal CPU Monthly Cost Estimate (Verified Official Rates)
Modal CPU rates: `\$0.0000131 / vCPU / sec` + `\$0.00000222 / GiB / sec`.
- **Model worker (`4 vCPU`, `6 GiB RAM`):** `4 * 0.0000131 + 6 * 0.00000222 = \$0.0000657 / sec` (~\$0.24/hr active, **\$0 while asleep**).
- **Backend (`0.5 vCPU`, `0.5 GiB RAM`):** `\$0.0000077 / sec` (~\$0.028/hr active).
- **Modal Volume storage (~7.4 GiB for both GGUFs):** `7.4 * \$0.09 = \$0.67 / month`.

| Monthly Model Requests | Est. Active Worker Secs (~35s/req incl. idle amort.) | Modal CPU + Storage | Covered by \$30/mo Starter Credit? | **Est. Net Monthly Bill** |
|---:|---:|---:|---|---:|
| **100** | ~3,500 s | ~\$0.92 | Yes (\$0) | **\$0.00 / mo** |
| **1,000** | ~35,000 s | ~\$3.02 | Yes (\$0) | **\$0.00 / mo** |
| **5,000** | ~175,000 s | ~\$12.30 | Yes (\$0) | **\$0.00 / mo** |
