# Cloudflare Pages Deployment (`frontend/`)

- **Live Production URL:** https://petronarm-ai.pages.dev/
- **Dashboard:** https://petronarm-ai.pages.dev/dashboard.html
- **PetroNARM Agent:** https://petronarm-ai.pages.dev/dashboard.html#copilot

## Manual Redeploy
```bash
npx wrangler pages deploy frontend --project-name=petronarm-ai
```

> Note: `frontend/js/env.js` points to the production Modal FastAPI URL (`https://ali-developments--petronarm-backend-fastapi-app.us-east.modal.run/api/v1`) when deployed on Cloudflare Pages, while remaining empty locally so development defaults to `http://127.0.0.1:8000/api/v1`.

