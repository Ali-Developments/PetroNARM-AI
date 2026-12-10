# Changelog

## [1.0.0] — 2026-12-10
### Added
- Official standalone **PetroNARM AI** repository migrated from `PW-ADAPT` production implementation.
- Bilingual (`EN` LTR / `AR` RTL) industrial dashboard with `PetroNARM Agent` branding, `IBM Plex Sans Arabic` typography, `<bdi dir="ltr">` unit isolation, and XSS-safe Markdown/table/equation rendering.
- **PetroNARM 6B Pilot** (QLoRA fine-tune of Karnak 6B v1.0, `GGUF Q4_K_M`) and **Karnak 6B Base** deployed on zero-credit-card Modal Serverless CPU (`llama-server`, private Modal Volume `petronarm-models`).
- Public zero-token dashboard access with optional session-only **BYOK** (Groq & OpenRouter), per-IP/session rate limiting, daily IP & global quotas, concurrency caps, emergency shutdown, and admin-only route protection.
- GitHub Actions CI workflow (backend pytest, ruff syntax checks, frontend/config verification, and automated secret/binary scanning) plus manual-only deployment workflow.

