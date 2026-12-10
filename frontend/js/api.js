/**
 * PETRONARM AI — Backend REST API Service Layer
 * Handles timeouts, read-only retries, strict error propagation, and zero silent fallbacks.
 */
window.PETRONARM_API = (() => {
    const DEFAULT_TIMEOUT_MS = 30000;
    const AGENT_TIMEOUT_MS = 150000;

    async function request(path, options = {}, { timeoutMs = DEFAULT_TIMEOUT_MS, retries = 0 } = {}) {
        const baseUrl = window.PETRONARM_CONFIG.getApiBaseUrl();
        const url = `${baseUrl}${path.startsWith("/") ? path : `/${path}`}`;
        const sessionId = window.PETRONARM_CONFIG.getSessionId ? window.PETRONARM_CONFIG.getSessionId() : "";
        const headers = {
            "Accept": "application/json",
            ...(sessionId ? { "X-Session-ID": sessionId } : {}),
            ...(options.body ? { "Content-Type": "application/json" } : {}),
            ...(options.headers || {})
        };

        let lastError = null;
        for (let attempt = 0; attempt <= retries; attempt++) {
            const controller = new AbortController();
            const timer = setTimeout(() => controller.abort(), timeoutMs);
            try {
                const res = await fetch(url, {
                    ...options,
                    headers,
                    signal: controller.signal
                });
                clearTimeout(timer);

                const contentType = res.headers.get("content-type") || "";
                const isJson = contentType.includes("application/json");
                const payload = isJson ? await res.json() : await res.text();

                if (!res.ok) {
                    const detail = (payload && typeof payload === "object" && payload.detail)
                        ? payload.detail
                        : (typeof payload === "string" && payload ? payload : `HTTP ${res.status}`);
                    const err = new Error(detail);
                    err.status = res.status;
                    err.payload = payload;
                    throw err;
                }
                return payload;
            } catch (err) {
                clearTimeout(timer);
                if (err.name === "AbortError") {
                    lastError = new Error(`Request timed out after ${Math.round(timeoutMs / 1000)}s (${path})`);
                    lastError.status = 408;
                } else {
                    lastError = err;
                }
                // Only retry if explicitly configured (read-only GETs) and not a 4xx client error
                const isClientError = lastError.status && lastError.status >= 400 && lastError.status < 500;
                if (attempt < retries && !isClientError) {
                    await new Promise(r => setTimeout(r, 400 * (attempt + 1)));
                    continue;
                }
                throw lastError;
            }
        }
        throw lastError;
    }

    return {
        // Health & Registry
        getHealth() {
            return request("/health", { method: "GET" }, { timeoutMs: 5000, retries: 1 });
        },
        getRegistryStatus() {
            return request("/agent/registry/status", { method: "GET" }, { timeoutMs: 5000, retries: 1 });
        },
        setRegistryMode(mode) {
            return request(`/agent/registry/mode?mode=${encodeURIComponent(mode)}`, { method: "POST" });
        },

        // Samples & Validation
        listSamples(limit = 50) {
            return request(`/samples?limit=${limit}`, { method: "GET" }, { retries: 1 });
        },
        getSample(sampleId) {
            return request(`/samples/${encodeURIComponent(sampleId)}`, { method: "GET" }, { retries: 1 });
        },
        ingestSample(samplePayload) {
            return request("/samples", {
                method: "POST",
                body: JSON.stringify(samplePayload)
            });
        },

        // Risk & Explainability (SHAP)
        predictRisk(payload) {
            return request("/risk/predict", {
                method: "POST",
                body: JSON.stringify(payload)
            });
        },
        explainRisk(payload) {
            return request("/explain/risk", {
                method: "POST",
                body: JSON.stringify(payload)
            });
        },

        // Treatment Modules, Routes & Cost
        evaluateModule(payload) {
            return request("/modules/evaluate", {
                method: "POST",
                body: JSON.stringify(payload)
            });
        },
        evaluateRoutes(payload) {
            // Note: target_end_use is intentionally omitted from UI per project rule
            return request("/routes/evaluate", {
                method: "POST",
                body: JSON.stringify(payload)
            });
        },
        estimateCost(payload) {
            return request("/cost/estimate", {
                method: "POST",
                body: JSON.stringify(payload)
            });
        },

        // PetroNARM Agent, BYOK Connection Test & Reports
        chatWithAgent(payload) {
            const extraHeaders = {};
            const prov = String(payload?.provider || "").toLowerCase();
            if (prov === "groq" || prov === "openrouter") {
                const mode = window.PETRONARM_CONFIG.getProviderKeyMode ? window.PETRONARM_CONFIG.getProviderKeyMode(prov) : "default";
                extraHeaders["X-Key-Mode"] = mode;
                if (mode === "byok") {
                    const userKey = window.PETRONARM_CONFIG.getProviderApiKey ? window.PETRONARM_CONFIG.getProviderApiKey(prov) : "";
                    if (userKey) extraHeaders["X-Provider-API-Key"] = userKey;
                }
            }
            return request("/agent/chat", {
                method: "POST",
                headers: extraHeaders,
                body: JSON.stringify(payload)
            }, { timeoutMs: AGENT_TIMEOUT_MS, retries: 0 });
        },
        testProviderConnection(provider, keyMode = "default", apiKey = "") {
            const extraHeaders = {};
            if (keyMode === "byok" && apiKey) {
                extraHeaders["X-Provider-API-Key"] = apiKey;
            }
            return request("/agent/providers/test", {
                method: "POST",
                headers: extraHeaders,
                body: JSON.stringify({ provider, key_mode: keyMode })
            }, { timeoutMs: 15000, retries: 0 });
        },
        listConversations(userId = "engineer_operator", limit = 20) {
            return request(`/agent/conversations?limit=${limit}`, {
                method: "GET",
                headers: { "X-User-ID": userId }
            }, { retries: 1 });
        },
        getConversation(conversationId, userId = "engineer_operator") {
            return request(`/agent/conversations/${encodeURIComponent(conversationId)}`, {
                method: "GET",
                headers: { "X-User-ID": userId }
            }, { retries: 1 });
        },
        deleteConversation(conversationId, userId = "engineer_operator") {
            return request(`/agent/conversations/${encodeURIComponent(conversationId)}`, {
                method: "DELETE",
                headers: { "X-User-ID": userId }
            });
        },
        listReports(userId = "engineer_operator", limit = 50) {
            return request(`/agent/reports?limit=${limit}`, {
                method: "GET",
                headers: { "X-User-ID": userId }
            }, { retries: 1 });
        },
        getReportDownloadUrl(reportId) {
            const baseUrl = window.PETRONARM_CONFIG.getApiBaseUrl();
            return `${baseUrl}/agent/reports/${encodeURIComponent(reportId)}/download`;
        },

        // Human Approvals & Hardware Telemetry (ADR-003)
        submitApproval(payload) {
            // Never auto-retry approval actions
            return request("/approvals", {
                method: "POST",
                body: JSON.stringify(payload)
            }, { retries: 0 });
        },
        getHardwareTelemetry() {
            return request("/hardware/telemetry", { method: "GET" }, { timeoutMs: 5000, retries: 0 });
        }
    };
})();

