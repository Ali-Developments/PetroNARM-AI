/**
 * PETRONARM AI — Centralized Application State Management
 */
window.PETRONARM_STATE = (() => {
    const STORAGE_KEYS = {
        theme: "petronarm_theme",
        lang: "petronarm_lang",
        labRecords: "petronarm_lab_records",
        ecFactors: "petronarm_ec_factors",
        confirmations: "petronarm_confirmations",
        unitConfigs: "petronarm_unit_configs"
    };

    function loadJson(key, fallback) {
        try {
            const raw = localStorage.getItem(key);
            return raw ? JSON.parse(raw) : fallback;
        } catch {
            return fallback;
        }
    }

    function saveJson(key, value) {
        try {
            localStorage.setItem(key, JSON.stringify(value));
        } catch {
            // ignore storage quota errors
        }
    }

    const state = {
        theme: localStorage.getItem(STORAGE_KEYS.theme) || "light",
        lang: localStorage.getItem(STORAGE_KEYS.lang) || "en",
        sidebarCollapsed: false,
        currentPage: "overview",

        // Backend connectivity & registry
        backendOnline: null,
        backendError: null,
        healthData: null,
        registryStatus: null,
        executionMode: "DEMO",

        // Samples & Engineering Data
        samples: [],
        activeSampleId: "PW-001",
        activeSample: null,
        validationResult: null,
        riskPrediction: null,
        shapExplanation: null,
        routeEvaluation: null,
        costByRoute: {},
        reports: [],
        conversations: [],
        latestDecisionRecordId: null,
        hardwareTelemetry: null,

        // User-entered & persisted engineering records
        labRecordsBySample: loadJson(STORAGE_KEYS.labRecords, {}),
        ecFactorsBySample: loadJson(STORAGE_KEYS.ecFactors, {}),
        confirmations: loadJson(STORAGE_KEYS.confirmations, []),
        unitConfigs: loadJson(STORAGE_KEYS.unitConfigs, {}),
        moduleTestResults: {},

        // Real session activity log
        activityLog: []
    };

    // Initialize default unit configs if empty
    if (!Object.keys(state.unitConfigs).length && window.PETRONARM_CONFIG) {
        window.PETRONARM_CONFIG.TREATMENT_UNITS.forEach(u => {
            state.unitConfigs[u.id] = {
                enabled: u.defaultEnabled,
                bypassCandidate: u.bypassEligible,
                operatingParams: { ...u.operatingParams }
            };
        });
    }

    return {
        get: () => state,
        setTheme(theme) {
            state.theme = theme === "dark" ? "dark" : "light";
            localStorage.setItem(STORAGE_KEYS.theme, state.theme);
        },
        setLang(lang) {
            state.lang = lang === "ar" ? "ar" : "en";
            localStorage.setItem(STORAGE_KEYS.lang, state.lang);
        },
        saveLabRecord(sampleId, record) {
            if (!state.labRecordsBySample[sampleId]) {
                state.labRecordsBySample[sampleId] = [];
            }
            state.labRecordsBySample[sampleId].unshift(record);
            saveJson(STORAGE_KEYS.labRecords, state.labRecordsBySample);
        },
        updateLabRecord(sampleId, index, record) {
            if (state.labRecordsBySample[sampleId] && state.labRecordsBySample[sampleId][index]) {
                state.labRecordsBySample[sampleId][index] = record;
                saveJson(STORAGE_KEYS.labRecords, state.labRecordsBySample);
            }
        },
        saveEcFactor(sampleId, factorObj) {
            state.ecFactorsBySample[sampleId] = factorObj;
            saveJson(STORAGE_KEYS.ecFactors, state.ecFactorsBySample);
        },
        saveConfirmation(confirmation) {
            state.confirmations.unshift(confirmation);
            saveJson(STORAGE_KEYS.confirmations, state.confirmations);
        },
        saveUnitConfigs(configs) {
            state.unitConfigs = configs;
            saveJson(STORAGE_KEYS.unitConfigs, state.unitConfigs);
        },
        logActivity(action, detail, type = "info") {
            state.activityLog.unshift({
                timestamp: new Date().toISOString(),
                action,
                detail,
                type
            });
            if (state.activityLog.length > 30) {
                state.activityLog.pop();
            }
        }
    };
})();

