# Security Policy

## Reporting a Vulnerability
If you discover a security issue in PetroNARM AI, please contact the repository owner (`@Ali-Developments`) privately rather than opening a public issue.

## Security Architecture
- **No Secrets in Frontend or Git:** All server-side provider keys (`GROQ_API_KEY`, `OPENROUTER_API_KEY`, `MODAL_AUTH_TOKEN`, `PETRONARM_ADMIN_TOKEN`, `LANGSMITH_API_KEY`) are stored exclusively in Modal Secrets.
- **Session-Only BYOK:** Optional user-provided Groq/OpenRouter keys are stored only in browser `sessionStorage`, transmitted over HTTPS via `X-Provider-API-Key`, scoped to a single backend request via `contextvars.ContextVar`, and never logged or persisted.
- **Abuse & Quota Protection:** Public inference endpoints enforce per-IP/per-session rate limits, daily IP and global quotas, concurrency caps, payload/message size limits, and an emergency `INFERENCE_SHUTDOWN` kill switch.
- **Administrative & Hardware Safety (ADR-003):** Administrative endpoints (`/api/v1/agent/registry/mode`, `/api/v1/hardware/*`, `/api/v1/admin/*`) require `PETRONARM_ADMIN_TOKEN`. PetroNARM Agent is strictly advisory and cannot actuate physical hardware.

