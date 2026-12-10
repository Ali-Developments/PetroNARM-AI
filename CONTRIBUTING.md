# Contributing to PetroNARM AI

## Branch Strategy
- `main`: Stable production code (protected; merge only after CI passes).
- `develop`: Integration branch for ongoing features and fixes.
- `feature/<name>`: New features branched from `develop`.
- `fix/<name>`: Bug fixes branched from `develop`.
- `release/<version>`: Release preparation branches.

## Development Rules
1. Never commit `.env` files, API keys, access tokens, private datasets, or `.gguf` / `.safetensors` weights.
2. Run the full regression suite before opening a PR:
   ```bash
   cd backend
   pytest tests -q
   ```
3. Preserve ADR-003 safety gates (advisory-only agent, isolated human approvals) and strict `DEMO` vs. `REAL` mode separation.
4. Keep bilingual localization (`frontend/js/i18n.js`) at 100% English/Arabic key parity.

