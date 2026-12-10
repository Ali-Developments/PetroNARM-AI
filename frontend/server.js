/**
 * PetroNARM AI — Ultra-Lightweight Zero-Dependency Static Server for Railway
 *
 * - Binds to 0.0.0.0 on dynamic process.env.PORT (Railway requirement).
 * - Dynamically serves /js/env.js from BACKEND_API_URL / PETRONARM_API_URL
 *   so the frontend connects to the deployed Railway backend via env vars.
 * - Exposes /health for Railway healthchecks.
 * - Uses ~15-25 MB RAM (well within Railway Free Plan's 512 MB limit).
 */
const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");

const PORT = Number(process.env.PORT || 3000);
const HOST = "0.0.0.0";
const ROOT_DIR = __dirname;

const MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
};

const SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
};

function resolveBackendApiUrl() {
    const raw = (process.env.BACKEND_API_URL || process.env.PETRONARM_API_URL || "").trim();
    if (!raw) return "";
    const clean = raw.replace(/\/+$/, "");
    return clean.endsWith("/api/v1") ? clean : `${clean}/api/v1`;
}

const server = http.createServer((req, res) => {
    const reqUrl = new URL(req.url || "/", `http://${req.headers.host || "localhost"}`);
    const pathname = decodeURIComponent(reqUrl.pathname);

    if (pathname === "/health") {
        res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", ...SECURITY_HEADERS });
        res.end(JSON.stringify({ status: "ok", service: "PetroNARM AI Frontend", port: PORT }));
        return;
    }

    // Dynamic runtime config injected from Railway environment variables (never exposes secrets)
    if (pathname === "/js/env.js") {
        const apiUrl = resolveBackendApiUrl();
        const body = `window.PETRONARM_API_URL = ${JSON.stringify(apiUrl)};\n`;
        res.writeHead(200, {
            "Content-Type": "application/javascript; charset=utf-8",
            "Cache-Control": "no-store, max-age=0",
            ...SECURITY_HEADERS,
        });
        res.end(body);
        return;
    }

    // Serve static files safely (prevent path traversal)
    let relPath = pathname === "/" ? "index.html" : pathname.replace(/^\/+/, "");
    const absPath = path.resolve(ROOT_DIR, relPath);
    if (!absPath.startsWith(ROOT_DIR)) {
        res.writeHead(403, { "Content-Type": "text/plain; charset=utf-8", ...SECURITY_HEADERS });
        res.end("Forbidden");
        return;
    }

    // Never serve server.js, package.json, railway.json, or Dockerfile
    const baseName = path.basename(absPath).toLowerCase();
    if (["server.js", "package.json", "railway.json", "dockerfile"].includes(baseName)) {
        res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8", ...SECURITY_HEADERS });
        res.end("Not Found");
        return;
    }

    fs.stat(absPath, (err, stat) => {
        if (err || !stat.isFile()) {
            res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8", ...SECURITY_HEADERS });
            res.end("Not Found");
            return;
        }
        const ext = path.extname(absPath).toLowerCase();
        const contentType = MIME_TYPES[ext] || "application/octet-stream";
        res.writeHead(200, { "Content-Type": contentType, ...SECURITY_HEADERS });
        fs.createReadStream(absPath).pipe(res);
    });
});

server.listen(PORT, HOST, () => {
    console.log(`[PetroNARM Frontend] Listening on http://${HOST}:${PORT} (BACKEND_API_URL=${resolveBackendApiUrl() || "local-default"})`);
});

