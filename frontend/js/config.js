/**
 * PETRONARM AI — Central Configuration & Engineering Metadata
 * Zero secrets or private API keys are stored in frontend code.
 */
window.PETRONARM_CONFIG = {
    APP_NAME: "PETRONARM AI",
    APP_SUBTITLE: "Produced Water Adaptation & Treatment Decision Support System",
    APP_VERSION: "1.0.0",
    DEFAULT_API_BASE_URL: "http://127.0.0.1:8000/api/v1",

    getApiBaseUrl() {
        const stored = localStorage.getItem("petronarm_api_base_url");
        if (stored && stored.trim()) {
            return stored.trim().replace(/\/+$/, "");
        }
        if (window.PETRONARM_API_URL && String(window.PETRONARM_API_URL).trim()) {
            return String(window.PETRONARM_API_URL).trim().replace(/\/+$/, "");
        }
        return this.DEFAULT_API_BASE_URL;
    },

    getSessionId() {
        let sid = sessionStorage.getItem("petronarm_session_id");
        if (!sid) {
            sid = "sess-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
            sessionStorage.setItem("petronarm_session_id", sid);
        }
        return sid;
    },

    // Session-only BYOK credential management (never persisted to localStorage or exposed to other providers)
    getProviderKeyMode(provider) {
        const p = String(provider || "").toLowerCase();
        if (p !== "groq" && p !== "openrouter") return "default";
        return sessionStorage.getItem(`petronarm_keymode_${p}`) === "byok" ? "byok" : "default";
    },

    setProviderKeyMode(provider, mode) {
        const p = String(provider || "").toLowerCase();
        if (p !== "groq" && p !== "openrouter") return;
        sessionStorage.setItem(`petronarm_keymode_${p}`, mode === "byok" ? "byok" : "default");
    },

    getProviderApiKey(provider) {
        const p = String(provider || "").toLowerCase();
        if (p !== "groq" && p !== "openrouter") return "";
        return (sessionStorage.getItem(`petronarm_byok_${p}`) || "").trim();
    },

    setProviderApiKey(provider, key) {
        const p = String(provider || "").toLowerCase();
        if (p !== "groq" && p !== "openrouter") return;
        const clean = String(key || "").trim();
        if (clean) {
            sessionStorage.setItem(`petronarm_byok_${p}`, clean);
        } else {
            sessionStorage.removeItem(`petronarm_byok_${p}`);
        }
    },

    removeProviderApiKey(provider) {
        const p = String(provider || "").toLowerCase();
        if (p !== "groq" && p !== "openrouter") return;
        sessionStorage.removeItem(`petronarm_byok_${p}`);
        sessionStorage.setItem(`petronarm_keymode_${p}`, "default");
    },

    // EC to TDS conversion defaults (must be flagged as estimated unless lab-validated)
    EC_TDS_DEFAULT_FACTOR: 0.70,

    // Supported AI Copilot Providers (credentials managed securely on backend)
    PROVIDERS: {
        groq: {
            id: "groq",
            label: "Groq Cloud",
            defaultModel: "openai/gpt-oss-120b",
            models: ["openai/gpt-oss-120b", "llama-3.3-70b-versatile"]
        },
        openrouter: {
            id: "openrouter",
            label: "OpenRouter",
            defaultModel: "meta-llama/llama-3.3-70b-instruct",
            models: ["meta-llama/llama-3.3-70b-instruct", "anthropic/claude-3.5-sonnet"]
        },
        karnak: {
            id: "karnak",
            label: "Karnak 6B v1.0 (Base · Local)",
            role: "base",
            defaultModel: "karnak-6b",
            models: ["karnak-6b", "hf.co/mradermacher/Karnak-6B-v1.0-GGUF:Q4_K_M"]
        },
        petronarm: {
            id: "petronarm",
            label: "PetroNarm 6B Pilot (Fine-Tuned QLoRA · Local)",
            role: "fine-tuned",
            defaultModel: "petronarm:pilot",
            models: ["petronarm:pilot"]
        },
        default: {
            id: "default",
            label: "Deterministic Synthesis Engine",
            defaultModel: "deterministic-rules",
            models: ["deterministic-rules"]
        }
    },

    // Treatment Technology Catalog mapped to actual backend support
    TREATMENT_UNITS: [
        {
            id: "hydrocyclone",
            backendKey: "hydrocyclone",
            nameKey: "unit_hydrocyclone",
            stage: "Primary De-Oiling",
            availability: "simulation", // simulation | physical | unsupported
            bypassEligible: true,
            defaultEnabled: true,
            constraints: "Inlet flow 1.0–50.0 L/min; pressure drop 1.5–4.0 bar",
            operatingParams: { pressure_bar: 2.5, flow_rate_l_min: 1.8 }
        },
        {
            id: "daf",
            backendKey: "flotation",
            nameKey: "unit_daf",
            stage: "Secondary De-Oiling / Solids",
            availability: "simulation",
            bypassEligible: true,
            defaultEnabled: true,
            constraints: "Inlet oil <= 500 mg/L; air-to-solids ratio controlled",
            operatingParams: { pressure_bar: 4.5, chemical_dosing_rate_mg_l: 15.0 }
        },
        {
            id: "media_filtration",
            backendKey: "media_filtration",
            nameKey: "unit_media_filtration",
            stage: "Polishing Filtration",
            availability: "simulation",
            bypassEligible: true,
            defaultEnabled: true,
            constraints: "Inlet oil <= 50 mg/L recommended to prevent media blinding",
            operatingParams: { pressure_bar: 2.0, chemical_dosing_rate_mg_l: 5.0 }
        },
        {
            id: "ro",
            backendKey: "ro",
            nameKey: "unit_ro",
            stage: "Desalination",
            availability: "simulation",
            bypassEligible: true,
            defaultEnabled: true,
            constraints: "Requires turbidity < 1 NTU, oil < 1 mg/L, scaling control",
            operatingParams: { pressure_bar: 45.0, chemical_dosing_rate_mg_l: 25.0 }
        },
        {
            id: "coalescer",
            backendKey: "coalescer",
            nameKey: "unit_coalescer",
            stage: "Oil-Water Separation",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        },
        {
            id: "uf",
            backendKey: "uf",
            nameKey: "unit_uf",
            stage: "Membrane Pretreatment",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        },
        {
            id: "mf",
            backendKey: "mf",
            nameKey: "unit_mf",
            stage: "Microfiltration",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        },
        {
            id: "nf",
            backendKey: "nf",
            nameKey: "unit_nf",
            stage: "Nanofiltration / Softening",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        },
        {
            id: "chemical_precipitation",
            backendKey: "chemical_precipitation",
            nameKey: "unit_chem_precip",
            stage: "Hardness & Metals Removal",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        },
        {
            id: "adsorption",
            backendKey: "adsorption",
            nameKey: "unit_adsorption",
            stage: "Organics Polishing",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        },
        {
            id: "ion_exchange",
            backendKey: "ion_exchange",
            nameKey: "unit_ion_exchange",
            stage: "Selective Ion Removal",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        },
        {
            id: "aop",
            backendKey: "aop",
            nameKey: "unit_aop",
            stage: "Advanced Oxidation",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        },
        {
            id: "thermal_evaporation",
            backendKey: "thermal_evaporation",
            nameKey: "unit_thermal_evap",
            stage: "Zero Liquid Discharge",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        },
        {
            id: "mvr",
            backendKey: "mvr",
            nameKey: "unit_mvr",
            stage: "Mechanical Vapor Recompression",
            availability: "unsupported",
            bypassEligible: false,
            defaultEnabled: false,
            constraints: "Backend simulation adapter not yet implemented",
            operatingParams: {}
        }
    ]
};

