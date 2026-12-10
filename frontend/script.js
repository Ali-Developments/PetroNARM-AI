/**
 * PETRONARM AI — Main Dashboard Controller
 * Orchestrates navigation, theme/language state, backend API hydration,
 * and all 9 industrial engineering modules.
 */
(() => {
    const CFG = window.PETRONARM_CONFIG;
    const API = window.PETRONARM_API;
    const ST = window.PETRONARM_STATE;
    const CH = window.PETRONARM_CHARTS;

    function t(key) {
        const lang = ST.get().lang;
        return (window.PETRONARM_I18N[lang] && window.PETRONARM_I18N[lang][key]) ||
               (window.PETRONARM_I18N.en && window.PETRONARM_I18N.en[key]) ||
               key;
    }

    function esc(val) {
        return String(val ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function fmtNum(val, decimals = 2) {
        if (val === null || val === undefined || Number.isNaN(Number(val))) {
            return `<span style="color:var(--text-muted);">${esc(t("not_available"))}</span>`;
        }
        return `<span class="ltr-num">${Number(val).toLocaleString("en-US", { maximumFractionDigits: decimals })}</span>`;
    }

    function fmtOptional(val, unit = "") {
        if (val === null || val === undefined) {
            return `<span style="color:var(--text-muted);">${esc(t("not_measured"))}</span>`;
        }
        return `<span class="ltr-num">${Number(val).toLocaleString("en-US", { maximumFractionDigits: 2 })} ${esc(unit)}</span>`;
    }

    function showGlobalError(msg) {
        const banner = document.getElementById("global-error-banner");
        const txt = document.getElementById("global-error-text");
        if (!banner || !txt) return;
        if (!msg) {
            banner.style.display = "none";
            return;
        }
        txt.innerHTML = `<strong>${esc(t("error_backend_unreachable"))} <span class="mono">${esc(CFG.getApiBaseUrl())}</span>.</strong> ${esc(msg)}`;
        banner.style.display = "flex";
    }

    // =========================================================================
    // Theme & Language Application
    // =========================================================================
    function applyThemeAndLang() {
        const s = ST.get();
        document.documentElement.setAttribute("data-theme", s.theme);
        document.documentElement.setAttribute("lang", s.lang);
        document.documentElement.setAttribute("dir", s.lang === "ar" ? "rtl" : "ltr");

        const themeBtn = document.getElementById("theme-toggle-btn");
        if (themeBtn) themeBtn.textContent = s.theme === "dark" ? t("theme_light") : t("theme_dark");

        const langBtn = document.getElementById("lang-toggle-btn");
        if (langBtn) langBtn.textContent = t("lang_switch_label");

        document.querySelectorAll("[data-i18n]").forEach(el => {
            const key = el.getAttribute("data-i18n");
            if (key) el.textContent = t(key);
        });

        const chatInput = document.getElementById("cp-chat-input");
        if (chatInput) chatInput.placeholder = t("cp_placeholder");

        const activeNav = document.querySelector(`.nav-item[data-page="${s.currentPage}"] .nav-label`);
        const pageTitle = document.getElementById("topbar-page-title");
        if (activeNav && pageTitle) pageTitle.textContent = activeNav.textContent;
    }

    // =========================================================================
    // Navigation
    // =========================================================================
    function navigateTo(page) {
        const validPages = [
            "overview", "water-analysis", "treatment-config", "scaling-risk",
            "recommendations", "explainability", "copilot", "reports", "settings"
        ];
        const target = validPages.includes(page) ? page : "overview";
        ST.get().currentPage = target;

        document.querySelectorAll(".nav-item").forEach(btn => {
            btn.classList.toggle("active", btn.getAttribute("data-page") === target);
        });
        document.querySelectorAll(".view-section").forEach(sec => {
            sec.classList.toggle("active", sec.id === `view-${target}`);
        });

        const sidebar = document.getElementById("sidebar");
        if (sidebar) sidebar.classList.remove("mobile-open");

        applyThemeAndLang();
        renderCurrentPage();
    }

    // =========================================================================
    // Backend Data Hydration
    // =========================================================================
    async function checkBackendAndRegistry() {
        const s = ST.get();
        const pill = document.getElementById("backend-status-pill");
        const txt = document.getElementById("backend-status-text");

        try {
            const [health, registry] = await Promise.all([
                API.getHealth(),
                API.getRegistryStatus().catch(() => null)
            ]);
            s.backendOnline = true;
            s.backendError = null;
            s.healthData = health;
            s.registryStatus = registry;
            if (registry && (registry.current_mode || registry.execution_mode)) {
                s.executionMode = registry.current_mode || registry.execution_mode;
            }
            if (pill) pill.className = "status-pill pill-online";
            if (txt) txt.textContent = t("backend_online");
            showGlobalError(null);
        } catch (err) {
            s.backendOnline = false;
            s.backendError = err.message || t("error_check_server");
            if (pill) pill.className = "status-pill pill-offline";
            if (txt) txt.textContent = t("backend_offline");
            showGlobalError(`${err.message}. ${t("error_check_server")}`);
        }

        const envPill = document.getElementById("env-mode-pill");
        const envTxt = document.getElementById("env-mode-text");
        if (envPill && envTxt) {
            const isReal = s.executionMode === "REAL";
            envPill.className = `status-pill ${isReal ? "pill-real" : "pill-demo"}`;
            envTxt.textContent = isReal ? t("env_real") : t("env_demo");
        }
    }

    async function loadSamplesList() {
        const s = ST.get();
        const select = document.getElementById("global-sample-select");
        try {
            const samples = await API.listSamples(50);
            s.samples = Array.isArray(samples) ? samples : [];
            if (select && s.samples.length) {
                const prev = s.activeSampleId;
                select.innerHTML = s.samples.map(sm =>
                    `<option value="${esc(sm.sample_id)}">${esc(sm.sample_id)} — ${esc(sm.scenario_name || sm.source)}</option>`
                ).join("");
                const exists = s.samples.some(sm => sm.sample_id === prev);
                s.activeSampleId = exists ? prev : s.samples[0].sample_id;
                select.value = s.activeSampleId;
            }
        } catch (err) {
            ST.logActivity("Sample List Error", err.message, "error");
        }
    }

    async function hydrateActiveSampleData() {
        const s = ST.get();
        const sampleId = s.activeSampleId;
        if (!sampleId) return;

        try {
            const sample = await API.getSample(sampleId);
            s.activeSample = sample;

            // Parallel fetch for Risk, SHAP, and Routes (respecting backend contracts)
            const [riskRes, shapRes, routesRes] = await Promise.allSettled([
                API.predictRisk({ sample_id: sampleId }),
                API.explainRisk({ sample_id: sampleId }),
                API.evaluateRoutes({ sample_id: sampleId })
            ]);

            s.riskPrediction = riskRes.status === "fulfilled" ? riskRes.value : null;
            s.shapExplanation = shapRes.status === "fulfilled" ? shapRes.value : null;
            s.routeEvaluation = routesRes.status === "fulfilled" ? routesRes.value : null;

            // Fetch cost estimates for feasible routes
            s.costByRoute = {};
            const routes = s.routeEvaluation?.feasible_routes || s.routeEvaluation?.valid_routes || [];
            if (routes.length) {
                const flowM3Day = sample.flow_rate_l_min != null ? +(sample.flow_rate_l_min * 1.44).toFixed(2) : 500.0;
                const costPromises = routes.map(r =>
                    API.estimateCost({
                        route_id: r.route_id,
                        modules: r.modules,
                        inlet_quality: {
                            ph: sample.ph,
                            temperature_c: sample.temperature_c,
                            ec_ms_cm: sample.ec_ms_cm,
                            tds_mg_l: sample.tds_mg_l,
                            turbidity_ntu: sample.turbidity_ntu,
                            oil_mg_l: sample.oil_mg_l,
                            tss_mg_l: sample.optional_measurements?.tss_mg_l ?? null
                        },
                        flow_rate_m3_day: flowM3Day,
                        inlet_tds_mg_l: sample.tds_mg_l
                    }).then(c => ({ id: r.route_id, cost: c }))
                );
                const costResults = await Promise.allSettled(costPromises);
                costResults.forEach(cr => {
                    if (cr.status === "fulfilled") {
                        s.costByRoute[cr.value.id] = cr.value.cost;
                    }
                });
            }

            ST.logActivity("Sample Hydrated", `Loaded ${sampleId} (${sample.provenance})`, "info");
        } catch (err) {
            ST.logActivity("Hydration Error", err.message, "error");
        }

        renderCurrentPage();
        if (typeof window.PETRONARM_COPILOT_SYNC === "function") {
            window.PETRONARM_COPILOT_SYNC();
        }
    }

    async function loadReportsAndConversations() {
        const s = ST.get();
        try {
            const [reps, convs] = await Promise.allSettled([
                API.listReports("engineer_operator", 50),
                API.listConversations("engineer_operator", 20)
            ]);
            s.reports = reps.status === "fulfilled" ? reps.value : [];
            s.conversations = convs.status === "fulfilled" ? convs.value : [];
        } catch {
            // handled gracefully in view
        }
    }

    // =========================================================================
    // Helper: EC -> TDS Conversion Calculation (Display Only, Explicit Flag)
    // =========================================================================
    function getEcTdsInfo(sample) {
        const s = ST.get();
        const cfgFactor = s.ecFactorsBySample[sample?.sample_id] || {
            factor: CFG.EC_TDS_DEFAULT_FACTOR,
            validated: false
        };
        const ec = sample?.ec_ms_cm;
        // EC in mS/cm * 1000 * factor ≈ mg/L (or if backend provides tds_mg_l directly, show both)
        const calculatedTds = ec != null ? +(ec * 1000 * cfgFactor.factor).toFixed(0) : null;
        return {
            ec,
            factor: cfgFactor.factor,
            validated: cfgFactor.validated,
            calculatedTds,
            backendTds: sample?.tds_mg_l ?? null
        };
    }

    function computeDataCompleteness(sample) {
        if (!sample) return null;
        const opt = sample.optional_measurements || {};
        const fields = [
            sample.ph, sample.ec_ms_cm, sample.temperature_c, sample.turbidity_ntu,
            sample.oil_mg_l, sample.flow_rate_l_min,
            opt.ca_mg_l, opt.mg_mg_l, opt.ba_mg_l, opt.sr_mg_l, opt.so4_mg_l, opt.cl_mg_l, opt.tss_mg_l
        ];
        const present = fields.filter(v => v !== null && v !== undefined).length;
        return Math.round((present / fields.length) * 100);
    }

    // =========================================================================
    // View Renderers
    // =========================================================================
    function renderCurrentPage() {
        const page = ST.get().currentPage;
        if (page === "overview") renderOverview();
        else if (page === "water-analysis") renderWaterAnalysis();
        else if (page === "treatment-config") renderTreatmentConfig();
        else if (page === "scaling-risk") renderScalingRisk();
        else if (page === "recommendations") renderRecommendations();
        else if (page === "explainability") renderExplainability();
        else if (page === "reports") renderReports();
        else if (page === "settings") renderSettings();
    }

    // 1. OVERVIEW
    function renderOverview() {
        const s = ST.get();
        const sample = s.activeSample;
        const kpiGrid = document.getElementById("overview-kpi-grid");
        const demoBanner = document.getElementById("overview-demo-banner");
        if (demoBanner) {
            demoBanner.style.display = s.executionMode === "DEMO" ? "flex" : "none";
        }

        if (!sample) {
            kpiGrid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;">${esc(t("loading_data"))}</div>`;
            return;
        }

        const ecTds = getEcTdsInfo(sample);
        const completeness = computeDataCompleteness(sample);
        const risk = s.riskPrediction;
        const routes = s.routeEvaluation?.feasible_routes || [];
        const topRoute = routes[0];
        const isConfirmed = s.confirmations.some(c => c.sample_id === sample.sample_id);

        kpiGrid.innerHTML = `
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_sample_id"))}</div>
                <div class="kpi-value mono">${esc(sample.sample_id)}</div>
                <div class="kpi-meta"><span class="badge badge-simulated">${esc(sample.provenance)}</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_ec"))}</div>
                <div class="kpi-value">${fmtNum(sample.ec_ms_cm, 1)} <small style="font-size:12px;">mS/cm</small></div>
                <div class="kpi-meta"><span class="badge badge-measured">${esc(t("measured_badge"))}</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_tds"))}</div>
                <div class="kpi-value">${fmtNum(ecTds.backendTds ?? ecTds.calculatedTds, 0)} <small style="font-size:12px;">mg/L</small></div>
                <div class="kpi-meta"><span class="badge badge-calculated">${esc(t("calculated_badge"))}</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_ph"))}</div>
                <div class="kpi-value">${fmtNum(sample.ph, 2)}</div>
                <div class="kpi-meta"><span class="badge badge-measured">${esc(sample.source.toUpperCase())}</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_temp"))}</div>
                <div class="kpi-value">${fmtNum(sample.temperature_c, 1)} <small style="font-size:12px;">°C</small></div>
                <div class="kpi-meta"><span>${esc(sample.quality_flag)}</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_flow"))}</div>
                <div class="kpi-value">${fmtNum(sample.flow_rate_l_min, 2)} <small style="font-size:12px;">L/min</small></div>
                <div class="kpi-meta"><span>${sample.flow_rate_l_min != null ? `<span class="ltr-num">${(sample.flow_rate_l_min * 1.44).toFixed(2)} m³/d</span>` : ""}</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_oil"))}</div>
                <div class="kpi-value">${fmtNum(sample.oil_mg_l, 1)} <small style="font-size:12px;">mg/L</small></div>
                <div class="kpi-meta"><span class="badge ${sample.oil_mg_l > 50 ? "badge-danger" : "badge-neutral"}">${sample.oil_mg_l != null ? "Tracked" : t("not_available")}</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_completeness"))}</div>
                <div class="kpi-value"><span class="ltr-num">${completeness}%</span></div>
                <div class="kpi-meta"><span>13 Core &amp; Ion Fields</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_scaling_status"))}</div>
                <div class="kpi-value" style="font-size:16px;">${risk && risk.risk_types?.includes("scaling") ? '<span style="color:var(--warning);">Screening Flagged</span>' : '<span style="color:var(--text-secondary);">SI Pending</span>'}</div>
                <div class="kpi-meta"><span>PHREEQC Not Integrated</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("kpi_rec_status"))}</div>
                <div class="kpi-value" style="font-size:16px;">${topRoute ? `<span class="mono">${esc(topRoute.route_id)}</span>` : esc(t("not_available"))}</div>
                <div class="kpi-meta"><span class="badge ${isConfirmed ? "badge-measured" : "badge-neutral"}">${isConfirmed ? esc(t("tr_confirmed_badge")) : "Pending Review"}</span></div>
            </div>
        `;

        CH.renderWaterProfileChart("overview-profile-chart", sample);

        document.getElementById("overview-water-summary").innerHTML = `
            <div style="display:grid;gap:8px;font-size:13px;">
                <div><strong>Scenario:</strong> ${esc(sample.scenario_name || "N/A")}</div>
                <div><strong>Sensor ID:</strong> <span class="mono">${esc(sample.metadata?.sensor_id || t("not_available"))}</span></div>
                <div><strong>Timestamp:</strong> <span class="mono ltr-num">${esc(sample.timestamp)}</span></div>
                <div><strong>Quality Flag:</strong> <span class="badge ${sample.quality_flag === "valid" ? "badge-measured" : "badge-simulated"}">${esc(sample.quality_flag)}</span></div>
                <div><strong>Operator Notes:</strong> ${esc(sample.metadata?.operator_notes || t("not_available"))}</div>
            </div>
        `;

        document.getElementById("overview-risk-summary").innerHTML = risk ? `
            <div style="display:grid;gap:8px;font-size:13px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span>Risk Level: <strong style="text-transform:uppercase;color:${risk.risk_level === "high" || risk.risk_level === "critical" ? "var(--danger)" : "var(--turquoise)"};">${esc(risk.risk_level)}</strong></span>
                    <span class="badge badge-simulated">${esc(risk.model_version)} (${esc(risk.provenance)})</span>
                </div>
                <div><strong>Score:</strong> <span class="ltr-num">${risk.risk_score}</span> · <strong>Confidence:</strong> <span class="ltr-num">${risk.confidence}</span></div>
                <div><strong>Risk Types:</strong> ${(risk.risk_types || []).map(rt => `<span class="badge badge-danger">${esc(rt)}</span>`).join(" ") || esc(t("not_available"))}</div>
                ${(risk.warnings || []).length ? `<div style="color:var(--warning);font-size:12px;">⚠ ${esc(risk.warnings.join(" | "))}</div>` : ""}
            </div>
        ` : `<div class="empty-state">${esc(t("not_available"))}</div>`;

        document.getElementById("overview-rec-summary").innerHTML = topRoute ? `
            <div style="display:grid;gap:8px;font-size:13px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <strong>Route <span class="mono">${esc(topRoute.route_id)}</span></strong>
                    <span class="badge badge-simulated">${esc(s.routeEvaluation.model_version)}</span>
                </div>
                <div><strong>Sequence:</strong> ${topRoute.modules.map(m => `<span class="tool-chip">${esc(m)}</span>`).join(" → ")}</div>
                <div><strong>Rationale:</strong> ${esc(topRoute.recommendation_rationale || "Evaluated by backend rule engine.")}</div>
            </div>
        ` : `<div class="empty-state">${esc(t("not_available"))}</div>`;

        const adapters = s.healthData?.adapters || {};
        document.getElementById("overview-backend-health").innerHTML = s.backendOnline ? `
            <div style="display:grid;gap:6px;font-size:12.5px;">
                <div><strong>Status:</strong> <span class="badge badge-measured">ONLINE (v${esc(s.healthData?.version || "0.1.0")})</span></div>
                <div><strong>Safety Interlocks (ADR-003):</strong> ${s.healthData?.safety_interlocks_active ? "ACTIVE" : "INACTIVE"}</div>
                <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:4px;">
                    ${Object.entries(adapters).map(([k, v]) => `<span class="badge badge-neutral">${esc(k)}: ${esc(v)}</span>`).join("")}
                </div>
            </div>
        ` : `<div class="empty-state">${esc(t("backend_offline"))}</div>`;

        const actEl = document.getElementById("overview-activity-log");
        actEl.innerHTML = s.activityLog.length ? `
            <ul style="list-style:none;display:grid;gap:6px;font-size:12.5px;">
                ${s.activityLog.slice(0, 6).map(a => `
                    <li style="padding:6px 8px;background:var(--bg-surface-alt);border-radius:5px;border:1px solid var(--border-subtle);">
                        <span class="mono" style="font-size:11px;color:var(--text-muted);">${esc(a.timestamp.slice(11, 19))}</span>
                        <strong>${esc(a.action)}:</strong> ${esc(a.detail)}
                    </li>
                `).join("")}
            </ul>
        ` : `<div class="empty-state">${esc(t("no_activity_yet"))}</div>`;
    }

    // 2. WATER ANALYSIS & VALIDATION
    function renderWaterAnalysis() {
        const s = ST.get();
        const sample = s.activeSample;
        if (!sample) return;

        const ecTds = getEcTdsInfo(sample);
        document.getElementById("ec-tds-factor-input").value = ecTds.factor;
        document.getElementById("ec-tds-validated-select").value = String(ecTds.validated);
        document.getElementById("ec-tds-status-line").innerHTML = ecTds.validated
            ? `<span class="badge badge-measured">${esc(t("wa_conv_status_validated"))}</span> <span class="mono">(Factor = ${ecTds.factor})</span>`
            : `<span class="badge badge-simulated">${esc(t("wa_conv_status_unvalidated"))}</span> <span class="mono">(Factor = ${ecTds.factor})</span>`;

        document.getElementById("sensor-provenance-badge").textContent = `${sample.source.toUpperCase()} · ${sample.provenance}`;

        const sensorRows = [
            {
                param: "Electrical Conductivity (EC)",
                val: fmtNum(sample.ec_ms_cm, 2),
                unit: "mS/cm",
                source: sample.metadata?.sensor_id || "Conductivity Probe",
                ts: sample.timestamp,
                status: `<span class="badge badge-measured">${esc(t("measured_badge"))}</span>`,
                validity: sample.quality_flag
            },
            {
                param: `Total Dissolved Solids (TDS) [EC × ${ecTds.factor}]`,
                val: fmtNum(ecTds.calculatedTds ?? ecTds.backendTds, 0),
                unit: "mg/L",
                source: "Derived from EC Sensor",
                ts: sample.timestamp,
                status: `<span class="badge badge-calculated">${esc(t("calculated_badge"))}</span>`,
                validity: ecTds.validated ? "Matrix-Validated" : "Estimated (Unvalidated Factor)"
            },
            {
                param: "pH",
                val: fmtNum(sample.ph, 2),
                unit: "pH units",
                source: sample.source,
                ts: sample.timestamp,
                status: `<span class="badge badge-measured">${esc(t("measured_badge"))}</span>`,
                validity: sample.quality_flag
            },
            {
                param: "Temperature",
                val: fmtNum(sample.temperature_c, 1),
                unit: "°C",
                source: sample.source,
                ts: sample.timestamp,
                status: `<span class="badge badge-measured">${esc(t("measured_badge"))}</span>`,
                validity: sample.quality_flag
            },
            {
                param: "Turbidity",
                val: fmtNum(sample.turbidity_ntu, 1),
                unit: "NTU",
                source: sample.source,
                ts: sample.timestamp,
                status: `<span class="badge badge-measured">${esc(t("measured_badge"))}</span>`,
                validity: sample.quality_flag
            },
            {
                param: "Flow Rate",
                val: fmtNum(sample.flow_rate_l_min, 2),
                unit: "L/min",
                source: sample.source,
                ts: sample.timestamp,
                status: `<span class="badge badge-measured">${esc(t("measured_badge"))}</span>`,
                validity: sample.quality_flag
            },
            {
                param: "Oil & Grease",
                val: fmtNum(sample.oil_mg_l, 1),
                unit: "mg/L",
                source: sample.source,
                ts: sample.timestamp,
                status: `<span class="badge badge-measured">${esc(sample.provenance)}</span>`,
                validity: sample.quality_flag
            }
        ];

        document.getElementById("sensor-readings-tbody").innerHTML = sensorRows.map(r => `
            <tr>
                <td><strong>${esc(r.param)}</strong></td>
                <td>${r.val}</td>
                <td class="mono">${esc(r.unit)}</td>
                <td>${esc(r.source)}</td>
                <td class="mono ltr-num" style="font-size:11.5px;">${esc(r.ts)}</td>
                <td>${r.status}</td>
                <td><span class="badge badge-neutral">${esc(r.validity)}</span></td>
            </tr>
        `).join("");

        // Merge sample optional_measurements with latest manual lab record if any
        const opt = sample.optional_measurements || {};
        const extra = opt.extra_ions || {};
        const manualHist = s.labRecordsBySample[sample.sample_id] || [];
        const latestLab = manualHist[0] || {};
        const v = (k, fallback) => (latestLab[k] !== undefined && latestLab[k] !== null && latestLab[k] !== "") ? latestLab[k] : fallback;

        const labAnalytes = [
            { name: "Calcium (Ca²⁺)", val: v("ca_mg_l", opt.ca_mg_l), unit: "mg/L" },
            { name: "Magnesium (Mg²⁺)", val: v("mg_mg_l", opt.mg_mg_l), unit: "mg/L" },
            { name: "Sodium (Na⁺)", val: v("na_mg_l", extra.na_mg_l), unit: "mg/L" },
            { name: "Potassium (K⁺)", val: v("k_mg_l", opt.k_mg_l), unit: "mg/L" },
            { name: "Barium (Ba²⁺)", val: v("ba_mg_l", opt.ba_mg_l), unit: "mg/L" },
            { name: "Strontium (Sr²⁺)", val: v("sr_mg_l", opt.sr_mg_l), unit: "mg/L" },
            { name: "Chloride (Cl⁻)", val: v("cl_mg_l", opt.cl_mg_l), unit: "mg/L" },
            { name: "Sulfate (SO₄²⁻)", val: v("so4_mg_l", opt.so4_mg_l), unit: "mg/L" },
            { name: "Bicarbonate (HCO₃⁻)", val: v("hco3_mg_l", opt.hco3_mg_l), unit: "mg/L" },
            { name: "Carbonate (CO₃²⁻)", val: v("co3_mg_l", extra.co3_mg_l), unit: "mg/L" },
            { name: "Total Alkalinity", val: v("alkalinity_mg_l", extra.alkalinity_mg_l), unit: "mg/L CaCO₃" },
            { name: "Total Iron (Fe)", val: v("fe_mg_l", extra.fe_mg_l), unit: "mg/L" },
            { name: "Dissolved Silica (SiO₂)", val: v("sio2_mg_l", extra.sio2_mg_l), unit: "mg/L" },
            { name: "Sulfide / H₂S", val: v("h2s_mg_l", extra.h2s_mg_l), unit: "mg/L" },
            { name: "Boron (B)", val: v("b_mg_l", extra.b_mg_l), unit: "mg/L" },
            { name: "Total Suspended Solids (TSS)", val: v("tss_mg_l", opt.tss_mg_l), unit: "mg/L" },
            { name: "Total Organic Carbon (TOC)", val: v("toc_mg_l", extra.toc_mg_l), unit: "mg/L" }
        ];

        document.getElementById("lab-chemistry-tbody").innerHTML = labAnalytes.map(a => {
            const isPresent = a.val !== null && a.val !== undefined && a.val !== "";
            const isManualOverride = latestLab && Object.keys(latestLab).some(k => latestLab[k] === a.val);
            return `
                <tr>
                    <td><strong>${esc(a.name)}</strong></td>
                    <td>${isPresent ? fmtNum(a.val, 2) : `<span style="color:var(--text-muted);">${esc(t("not_measured"))}</span>`}</td>
                    <td class="mono">${esc(a.unit)}</td>
                    <td>${isManualOverride ? esc(latestLab.lab_source || "Manual Lab") : esc(sample.provenance)}</td>
                    <td>${isPresent ? `<span class="badge ${isManualOverride ? "badge-manual" : "badge-simulated"}">${isManualOverride ? esc(t("manual_lab_badge")) : esc(sample.provenance)}</span>` : `<span class="badge badge-neutral">${esc(t("not_measured"))}</span>`}</td>
                </tr>
            `;
        }).join("");

        const histContainer = document.getElementById("lab-history-container");
        histContainer.innerHTML = manualHist.length ? `
            <div class="table-wrap">
                <table class="data-table">
                    <thead><tr><th>Date</th><th>Lab / Source</th><th>Method</th><th>Detection Limit</th><th>Notes</th></tr></thead>
                    <tbody>
                        ${manualHist.map(h => `
                            <tr>
                                <td class="mono ltr-num">${esc(h.analysis_date)}</td>
                                <td>${esc(h.lab_source)}</td>
                                <td>${esc(h.method || "—")}</td>
                                <td>${esc(h.detection_limit || "—")}</td>
                                <td>${esc(h.notes || "—")}</td>
                            </tr>
                        `).join("")}
                    </tbody>
                </table>
            </div>
        ` : `<div class="empty-state">${esc(t("wa_no_lab_history"))}</div>`;

        // Data Validation & Quality Control
        const missing = labAnalytes.filter(a => a.val === null || a.val === undefined || a.val === "").map(a => a.name);
        const warnings = s.riskPrediction?.warnings || [];
        document.getElementById("validation-qc-panel").innerHTML = `
            <div class="alert-banner alert-info" style="margin-bottom:12px;">
                <span>${esc(t("val_charge_balance_note"))}</span>
            </div>
            <div class="kpi-grid">
                <div class="kpi-card">
                    <div class="kpi-label">${esc(t("val_status"))}</div>
                    <div class="kpi-value" style="font-size:18px;text-transform:uppercase;">${esc(sample.quality_flag)}</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">${esc(t("val_completeness"))}</div>
                    <div class="kpi-value"><span class="ltr-num">${computeDataCompleteness(sample)}%</span></div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">${esc(t("val_cation_total"))}</div>
                    <div class="kpi-value" style="font-size:14px;color:var(--text-muted);">${esc(t("not_integrated"))}</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">${esc(t("val_anion_total"))}</div>
                    <div class="kpi-value" style="font-size:14px;color:var(--text-muted);">${esc(t("not_integrated"))}</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">${esc(t("val_cbe"))}</div>
                    <div class="kpi-value" style="font-size:14px;color:var(--text-muted);">${esc(t("not_integrated"))}</div>
                </div>
            </div>
            <div style="font-size:13px;">
                <p><strong>${esc(t("val_missing"))}:</strong> ${missing.length ? missing.map(m => `<span class="badge badge-neutral" style="margin:2px;">${esc(m)}</span>`).join("") : "None"}</p>
                <p style="margin-top:8px;"><strong>${esc(t("val_warnings"))}:</strong> ${warnings.length ? esc(warnings.join(" | ")) : "No active backend bound errors."}</p>
            </div>
        `;
    }

    // 3. TREATMENT CONFIGURATION
    function renderTreatmentConfig() {
        const s = ST.get();
        const tbody = document.getElementById("treatment-units-tbody");
        tbody.innerHTML = CFG.TREATMENT_UNITS.map(u => {
            const cfg = s.unitConfigs[u.id] || { enabled: u.defaultEnabled, bypassCandidate: u.bypassEligible };
            const isSim = u.availability === "simulation";
            const badge = isSim
                ? `<span class="badge badge-simulated">${esc(t("tc_available_sim"))}</span>`
                : `<span class="badge badge-neutral">${esc(t("tc_unsupported"))}</span>`;
            return `
                <tr>
                    <td><strong>${esc(t(u.nameKey))}</strong></td>
                    <td>${esc(u.stage)}</td>
                    <td>${badge}</td>
                    <td><input type="checkbox" class="unit-enable-chk" data-unit="${esc(u.id)}" ${cfg.enabled ? "checked" : ""} ${!isSim ? "disabled" : ""}></td>
                    <td><input type="checkbox" class="unit-bypass-chk" data-unit="${esc(u.id)}" ${cfg.bypassCandidate ? "checked" : ""} ${!u.bypassEligible ? "disabled" : ""}></td>
                    <td style="font-size:12px;color:var(--text-secondary);">${esc(u.constraints)}</td>
                    <td>
                        <button class="btn btn-secondary btn-sm test-unit-btn" data-backend="${esc(u.backendKey)}" ${!isSim ? "disabled" : ""} type="button">
                            ${esc(t("tc_run_module_test"))}
                        </button>
                    </td>
                </tr>
            `;
        }).join("");

        document.querySelectorAll(".test-unit-btn").forEach(btn => {
            btn.addEventListener("click", async () => {
                const modName = btn.getAttribute("data-backend");
                const sample = ST.get().activeSample;
                if (!sample) return;
                btn.disabled = true;
                try {
                    const res = await API.evaluateModule({
                        module_name: modName,
                        inlet_quality: {
                            ph: sample.ph,
                            temperature_c: sample.temperature_c,
                            ec_ms_cm: sample.ec_ms_cm,
                            tds_mg_l: sample.tds_mg_l,
                            turbidity_ntu: sample.turbidity_ntu,
                            oil_mg_l: sample.oil_mg_l,
                            tss_mg_l: sample.optional_measurements?.tss_mg_l ?? null
                        },
                        operating_conditions: { flow_rate_l_min: sample.flow_rate_l_min || 1.8 }
                    });
                    const card = document.getElementById("module-sim-result-card");
                    const body = document.getElementById("module-sim-result-body");
                    card.style.display = "block";
                    body.innerHTML = `
                        <div style="display:grid;gap:8px;font-size:13px;">
                            <div><strong>Module:</strong> <span class="mono">${esc(res.module_name)}</span> · <strong>Model:</strong> ${esc(res.model_version)} (${esc(res.provenance)})</div>
                            <div><strong>Predicted Outlet:</strong> Oil=${fmtNum(res.predicted_outlet_quality.oil_mg_l)} mg/L, Turbidity=${fmtNum(res.predicted_outlet_quality.turbidity_ntu)} NTU, TDS=${fmtNum(res.predicted_outlet_quality.tds_mg_l, 0)} mg/L</div>
                            <div><strong>Energy Estimate:</strong> ${fmtNum(res.energy_estimate_kwh_m3)} kWh/m³ · <strong>Chemical Dosing:</strong> ${fmtNum(res.chemical_estimate_mg_l)} mg/L</div>
                        </div>
                    `;
                    ST.logActivity("Module Simulated", `${modName} evaluated on ${sample.sample_id}`, "info");
                } catch (err) {
                    showGlobalError(err.message);
                } finally {
                    btn.disabled = false;
                }
            });
        });
    }

    // 4. SCALING RISK
    function renderScalingRisk() {
        const s = ST.get();
        const sample = s.activeSample;
        if (!sample) return;
        const opt = sample.optional_measurements || {};

        const minerals = [
            { name: "Calcite (CaCO₃)", ions: `Ca²⁺: ${opt.ca_mg_l ?? t("not_measured")} mg/L, HCO₃⁻: ${opt.hco3_mg_l ?? t("not_measured")} mg/L`, si: t("not_integrated") },
            { name: "Barite (BaSO₄)", ions: `Ba²⁺: ${opt.ba_mg_l ?? t("not_measured")} mg/L, SO₄²⁻: ${opt.so4_mg_l ?? t("not_measured")} mg/L`, si: t("not_integrated") },
            { name: "Celestite (SrSO₄)", ions: `Sr²⁺: ${opt.sr_mg_l ?? t("not_measured")} mg/L, SO₄²⁻: ${opt.so4_mg_l ?? t("not_measured")} mg/L`, si: t("not_integrated") },
            { name: "Gypsum (CaSO₄·2H₂O)", ions: `Ca²⁺: ${opt.ca_mg_l ?? t("not_measured")} mg/L, SO₄²⁻: ${opt.so4_mg_l ?? t("not_measured")} mg/L`, si: t("not_integrated") },
            { name: "Anhydrite (CaSO₄)", ions: `Ca²⁺: ${opt.ca_mg_l ?? t("not_measured")} mg/L, SO₄²⁻: ${opt.so4_mg_l ?? t("not_measured")} mg/L`, si: t("not_integrated") },
            { name: "Silica Scales (SiO₂)", ions: `SiO₂: ${opt.extra_ions?.sio2_mg_l ?? t("not_measured")}`, si: t("not_integrated") },
            { name: "Iron Sulfide (FeS)", ions: `Fe: ${opt.extra_ions?.fe_mg_l ?? t("not_measured")}, H₂S: ${opt.extra_ions?.h2s_mg_l ?? t("not_measured")}`, si: t("not_integrated") }
        ];

        document.getElementById("scaling-minerals-table").innerHTML = `
            <div class="table-wrap">
                <table class="data-table">
                    <thead><tr><th>Mineral</th><th>Relevant Input Chemistry</th><th>Saturation Index (SI)</th></tr></thead>
                    <tbody>
                        ${minerals.map(m => `
                            <tr>
                                <td><strong>${esc(m.name)}</strong></td>
                                <td style="font-size:12px;">${esc(m.ions)}</td>
                                <td><span class="badge badge-neutral">${esc(m.si)}</span></td>
                            </tr>
                        `).join("")}
                    </tbody>
                </table>
            </div>
        `;

        const risk = s.riskPrediction;
        document.getElementById("scaling-supporting-risk").innerHTML = risk ? `
            <div style="display:grid;gap:8px;font-size:13px;">
                <div><strong>Overall Risk Level:</strong> <span class="badge badge-danger">${esc(risk.risk_level.toUpperCase())}</span> (Score: <span class="ltr-num">${risk.risk_score}</span>)</div>
                <div><strong>Scaling Flagged:</strong> ${risk.risk_types?.includes("scaling") ? "Yes (Heuristic Screening)" : "No"}</div>
                <p style="font-size:12px;color:var(--text-secondary);">Note: Scaling Risk is a supporting engineering constraint in treatment-route evaluation, not the sole route-selection criterion.</p>
            </div>
        ` : `<div class="empty-state">${esc(t("not_available"))}</div>`;
    }

    // 5. TREATMENT RECOMMENDATIONS (NO Target Use / End-Use Selector!)
    function renderRecommendations() {
        const s = ST.get();
        const container = document.getElementById("recommendations-container");
        const rec = s.routeEvaluation;

        if (!rec) {
            container.innerHTML = `<div class="empty-state">${esc(t("not_available"))}</div>`;
            return;
        }

        const routes = rec.feasible_routes || rec.valid_routes || [];
        const rejected = rec.rejected_routes || [];

        let html = `
            <div class="alert-banner alert-info">
                <span>Routes evaluated by backend engine (<span class="mono">${esc(rec.model_version)}</span> · ${esc(rec.provenance)}). No Target Use / End-Use override is active.</span>
            </div>
            <div class="card">
                <div class="card-header">
                    <span class="card-title">Candidate Treatment Trains Comparison</span>
                    <span class="badge badge-simulated">${routes.length} Feasible Routes</span>
                </div>
                <div class="table-wrap">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>Route ID</th>
                                <th>Treatment Sequence</th>
                                <th>Expected Outlet (Oil / Turb / TDS)</th>
                                <th>OPEX (P50)</th>
                                <th>CAPEX</th>
                                <th>Binding Constraints &amp; Warnings</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${routes.map((r, idx) => {
                                const cost = s.costByRoute[r.route_id];
                                const out = r.expected_outlet_quality || {};
                                const p50 = cost?.distribution?.p50 ?? cost?.opex_usd_per_m3;
                                return `
                                    <tr>
                                        <td>
                                            <strong class="mono">${esc(r.route_id)}</strong>
                                            ${idx === 0 ? `<div style="margin-top:4px;"><span class="badge badge-measured">${esc(t("tr_recommended_badge"))}</span></div>` : ""}
                                        </td>
                                        <td>${r.modules.map(m => `<span class="tool-chip">${esc(m)}</span>`).join(" → ")}</td>
                                        <td class="ltr-num" style="font-size:12px;">
                                            Oil: ${out.oil_mg_l ?? "—"} mg/L<br>
                                            Turb: ${out.turbidity_ntu ?? "—"} NTU<br>
                                            TDS: ${out.tds_mg_l != null ? Number(out.tds_mg_l).toLocaleString() : "—"} mg/L
                                        </td>
                                        <td class="ltr-num">${p50 != null ? `$${Number(p50).toFixed(2)}/m³` : esc(t("not_available"))}</td>
                                        <td class="ltr-num">${cost?.capex_usd != null ? `$${Number(cost.capex_usd).toLocaleString()}` : esc(t("not_available"))}</td>
                                        <td style="font-size:12px;">
                                            ${(r.binding_constraints || []).map(bc => `<span class="badge badge-neutral">${esc(bc)}</span>`).join(" ")}
                                            <div style="color:var(--text-secondary);margin-top:4px;">${esc(r.recommendation_rationale || "")}</div>
                                        </td>
                                    </tr>
                                `;
                            }).join("")}
                        </tbody>
                    </table>
                </div>
            </div>
        `;

        if (rejected.length) {
            html += `
                <div class="card">
                    <div class="card-header">
                        <span class="card-title">${esc(t("tr_rejected_title"))}</span>
                    </div>
                    <div class="table-wrap">
                        <table class="data-table">
                            <thead><tr><th>Route ID</th><th>Modules</th><th>Rejection Reason</th></tr></thead>
                            <tbody>
                                ${rejected.map(rr => `
                                    <tr>
                                        <td class="mono">${esc(rr.route_id)}</td>
                                        <td>${(rr.modules || []).join(" → ")}</td>
                                        <td style="color:var(--danger);">${esc(rr.rejection_reason)}</td>
                                    </tr>
                                `).join("")}
                            </tbody>
                        </table>
                    </div>
                </div>
            `;
        }

        container.innerHTML = html;
    }

    // 6. MODEL EXPLAINABILITY (SHAP)
    function renderExplainability() {
        const s = ST.get();
        const shap = s.shapExplanation;
        const kpiEl = document.getElementById("shap-summary-kpis");
        const tblEl = document.getElementById("shap-table-container");

        if (!shap || !(shap.feature_attributions || shap.top_features || []).length) {
            kpiEl.innerHTML = "";
            tblEl.innerHTML = `<div class="empty-state">${esc(t("ex_no_data"))}</div>`;
            return;
        }

        document.getElementById("shap-model-badge").textContent = `${shap.model_version} · ${shap.provenance}`;
        kpiEl.innerHTML = `
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("ex_base_score"))}</div>
                <div class="kpi-value ltr-num">${shap.base_risk_score}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("ex_pred_score"))}</div>
                <div class="kpi-value ltr-num">${shap.predicted_risk_score}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">${esc(t("ex_model_ver"))}</div>
                <div class="kpi-value mono" style="font-size:16px;">${esc(shap.model_version)}</div>
                <div class="kpi-meta"><span class="badge badge-simulated">${esc(shap.provenance)}</span></div>
            </div>
        `;

        CH.renderShapBarChart("shap-bar-chart", shap);
        CH.renderShapWaterfallChart("shap-waterfall-chart", shap);

        const feats = shap.feature_attributions || shap.top_features || [];
        tblEl.innerHTML = `
            <div class="table-wrap">
                <table class="data-table">
                    <thead><tr><th>Feature</th><th>Sample Value</th><th>SHAP Attribution</th><th>Direction</th></tr></thead>
                    <tbody>
                        ${feats.map(f => `
                            <tr>
                                <td><strong>${esc(f.feature_name)}</strong></td>
                                <td class="ltr-num">${f.feature_value ?? "—"}</td>
                                <td class="mono ltr-num" style="color:${f.shap_value >= 0 ? "var(--danger)" : "var(--turquoise)"};font-weight:700;">
                                    ${f.shap_value >= 0 ? "+" : ""}${f.shap_value}
                                </td>
                                <td><span class="badge ${f.shap_value >= 0 ? "badge-danger" : "badge-measured"}">${esc(f.direction)}</span></td>
                            </tr>
                        `).join("")}
                    </tbody>
                </table>
            </div>
        `;
    }

    // 8. REPORTS & HISTORY
    async function renderReports() {
        await loadReportsAndConversations();
        const s = ST.get();
        const repContainer = document.getElementById("reports-list-container");
        if (!s.reports || !s.reports.length) {
            repContainer.innerHTML = `<div class="empty-state">${esc(t("rp_empty"))}</div>`;
        } else {
            repContainer.innerHTML = `
                <div class="table-wrap">
                    <table class="data-table">
                        <thead><tr><th>Report ID</th><th>Title</th><th>Sample</th><th>Mode</th><th>Created</th><th>Action</th></tr></thead>
                        <tbody>
                            ${s.reports.map(r => `
                                <tr>
                                    <td class="mono">${esc(r.report_id)}</td>
                                    <td>${esc(r.title)}</td>
                                    <td class="mono">${esc(r.sample_id)}</td>
                                    <td><span class="badge badge-simulated">${esc(r.execution_mode)}</span></td>
                                    <td class="mono ltr-num" style="font-size:11.5px;">${esc(r.created_at)}</td>
                                    <td><a class="btn btn-primary btn-sm" style="text-decoration:none;" href="${esc(API.getReportDownloadUrl(r.report_id))}" target="_blank" rel="noopener">${esc(t("download_pdf"))}</a></td>
                                </tr>
                            `).join("")}
                        </tbody>
                    </table>
                </div>
            `;
        }

        const confContainer = document.getElementById("confirmations-history-container");
        confContainer.innerHTML = s.confirmations.length ? `
            <ul style="list-style:none;display:grid;gap:8px;font-size:12.5px;">
                ${s.confirmations.map(c => `
                    <li style="padding:10px;background:var(--bg-surface-alt);border:1px solid var(--border-subtle);border-radius:6px;">
                        <strong>${esc(c.sample_id)} → ${esc(c.route_id)}</strong>
                        <span class="badge badge-measured">${esc(c.status)}</span>
                        <div style="color:var(--text-muted);font-size:11px;margin-top:4px;">${esc(c.timestamp)} · ${esc(c.engineer_id)}</div>
                    </li>
                `).join("")}
            </ul>
        ` : `<div class="empty-state">No confirmed recommendations recorded yet.</div>`;

        const convContainer = document.getElementById("conversations-history-container");
        convContainer.innerHTML = s.conversations.length ? `
            <ul style="list-style:none;display:grid;gap:8px;font-size:12.5px;">
                ${s.conversations.map(cv => `
                    <li style="padding:10px;background:var(--bg-surface-alt);border:1px solid var(--border-subtle);border-radius:6px;">
                        <strong class="mono">${esc(cv.conversation_id)}</strong> (${cv.message_count} msgs · ${esc(cv.active_sample_id)})
                        <div style="color:var(--text-secondary);margin-top:4px;">${esc(cv.last_message_preview || "")}</div>
                    </li>
                `).join("")}
            </ul>
        ` : `<div class="empty-state">No backend agent conversations found yet.</div>`;
    }

    // 9. SYSTEM SETTINGS
    function renderSettings() {
        const s = ST.get();
        document.getElementById("settings-api-url").value = CFG.getApiBaseUrl();
        ["groq", "openrouter"].forEach(prov => {
            const mode = CFG.getProviderKeyMode ? CFG.getProviderKeyMode(prov) : "default";
            const savedKey = CFG.getProviderApiKey ? CFG.getProviderApiKey(prov) : "";
            const keyEl = document.getElementById(`byok-${prov}-key`);
            const defBtn = document.getElementById(`byok-${prov}-default-btn`);
            const ownBtn = document.getElementById(`byok-${prov}-own-btn`);
            const badge = document.getElementById(`byok-${prov}-status`);
            if (keyEl) keyEl.value = savedKey;
            if (defBtn) {
                defBtn.classList.toggle("btn-primary", mode !== "byok");
                defBtn.classList.toggle("btn-secondary", mode === "byok");
            }
            if (ownBtn) {
                ownBtn.classList.toggle("btn-primary", mode === "byok");
                ownBtn.classList.toggle("btn-secondary", mode !== "byok");
            }
            if (badge) {
                badge.className = `badge ${mode === "byok" ? "badge-manual" : "badge-neutral"}`;
                badge.textContent = t(mode === "byok" ? "st_byok_status_byok" : "st_byok_status_default");
            }
        });
        const modeStatus = document.getElementById("settings-mode-status");
        modeStatus.textContent = `Current active backend mode: ${s.executionMode}`;

        const slots = s.registryStatus?.slots || {};
        const regEl = document.getElementById("settings-registry-table");
        if (!Object.keys(slots).length) {
            regEl.innerHTML = `<div class="empty-state">${esc(t("not_available"))}</div>`;
        } else {
            regEl.innerHTML = `
                <div class="table-wrap">
                    <table class="data-table">
                        <thead><tr><th>Slot</th><th>Team</th><th>DEMO</th><th>REAL</th><th>Active</th></tr></thead>
                        <tbody>
                            ${Object.entries(slots).map(([slot, info]) => `
                                <tr>
                                    <td class="mono"><strong>${esc(slot)}</strong></td>
                                    <td>${esc(info.team)}</td>
                                    <td>${info.demo_available ? "✓" : "✕"}</td>
                                    <td>${info.real_configured ? "✓" : "✕"}</td>
                                    <td><span class="badge ${info.active_adapter === "NOT_CONFIGURED" ? "badge-danger" : "badge-simulated"}">${esc(info.active_adapter)}</span></td>
                                </tr>
                            `).join("")}
                        </tbody>
                    </table>
                </div>
            `;
        }
    }

    // =========================================================================
    // Event Listeners & Modals
    // =========================================================================
    function bindEvents() {
        document.querySelectorAll(".nav-item").forEach(btn => {
            btn.addEventListener("click", () => navigateTo(btn.getAttribute("data-page")));
        });

        document.getElementById("sidebar-collapse-btn")?.addEventListener("click", () => {
            document.getElementById("sidebar").classList.toggle("collapsed");
        });

        document.getElementById("mobile-menu-btn")?.addEventListener("click", () => {
            document.getElementById("sidebar").classList.toggle("mobile-open");
        });

        document.getElementById("theme-toggle-btn")?.addEventListener("click", () => {
            const next = ST.get().theme === "dark" ? "light" : "dark";
            ST.setTheme(next);
            applyThemeAndLang();
            renderCurrentPage();
        });

        document.getElementById("lang-toggle-btn")?.addEventListener("click", () => {
            const next = ST.get().lang === "ar" ? "en" : "ar";
            ST.setLang(next);
            applyThemeAndLang();
            checkBackendAndRegistry();
            renderCurrentPage();
            if (typeof window.PETRONARM_COPILOT_RETRANSLATE === "function") {
                window.PETRONARM_COPILOT_RETRANSLATE();
            }
        });

        document.getElementById("global-sample-select")?.addEventListener("change", (e) => {
            ST.get().activeSampleId = e.target.value;
            hydrateActiveSampleData();
        });

        document.getElementById("refresh-all-btn")?.addEventListener("click", async () => {
            await checkBackendAndRegistry();
            await hydrateActiveSampleData();
        });

        // EC Factor Save
        document.getElementById("apply-ec-factor-btn")?.addEventListener("click", () => {
            const sample = ST.get().activeSample;
            if (!sample) return;
            const factor = parseFloat(document.getElementById("ec-tds-factor-input").value);
            const validated = document.getElementById("ec-tds-validated-select").value === "true";
            if (Number.isNaN(factor) || factor <= 0) return;
            ST.saveEcFactor(sample.sample_id, { factor, validated });
            ST.logActivity("EC-TDS Factor Updated", `${sample.sample_id}: ${factor} (validated=${validated})`, "info");
            renderWaterAnalysis();
            renderOverview();
        });

        // Lab Modal
        const labModal = document.getElementById("lab-modal");
        document.getElementById("open-lab-modal-btn")?.addEventListener("click", () => labModal.classList.add("open"));
        document.getElementById("close-lab-modal-btn")?.addEventListener("click", () => labModal.classList.remove("open"));
        document.getElementById("cancel-lab-modal-btn")?.addEventListener("click", () => labModal.classList.remove("open"));
        document.getElementById("lab-entry-form")?.addEventListener("submit", (e) => {
            e.preventDefault();
            const fd = new FormData(e.target);
            const rec = {};
            fd.forEach((val, key) => {
                if (val !== "") rec[key] = val;
            });
            const sampleId = ST.get().activeSampleId;
            ST.saveLabRecord(sampleId, rec);
            ST.logActivity("Lab Result Saved", `Manual chemistry recorded for ${sampleId}`, "info");
            labModal.classList.remove("open");
            e.target.reset();
            renderWaterAnalysis();
        });

        // Save Unit Configs
        document.getElementById("save-unit-configs-btn")?.addEventListener("click", () => {
            const configs = { ...ST.get().unitConfigs };
            document.querySelectorAll(".unit-enable-chk").forEach(chk => {
                const id = chk.getAttribute("data-unit");
                configs[id] = { ...(configs[id] || {}), enabled: chk.checked };
            });
            document.querySelectorAll(".unit-bypass-chk").forEach(chk => {
                const id = chk.getAttribute("data-unit");
                configs[id] = { ...(configs[id] || {}), bypassCandidate: chk.checked };
            });
            ST.saveUnitConfigs(configs);
            ST.logActivity("Treatment Config Saved", "Updated candidate unit configuration", "info");
        });

        // Direct Confirm Recommendation Modal
        const confirmModal = document.getElementById("confirm-modal");
        document.getElementById("direct-confirm-rec-btn")?.addEventListener("click", () => {
            const s = ST.get();
            const sample = s.activeSample;
            const topRoute = (s.routeEvaluation?.feasible_routes || [])[0];
            const body = document.getElementById("confirm-modal-body");
            const submitBtn = document.getElementById("submit-confirm-btn");

            const isStale = sample?.quality_flag === "stale";
            const hasDecisionId = Boolean(s.latestDecisionRecordId);

            body.innerHTML = `
                <div style="display:grid;gap:10px;font-size:13px;">
                    <div><strong>Sample:</strong> <span class="mono">${esc(sample?.sample_id || "—")}</span></div>
                    <div><strong>Selected Route:</strong> <span class="mono">${esc(topRoute?.route_id || "None")}</span> (${(topRoute?.modules || []).join(" → ")})</div>
                    ${isStale ? `<div class="alert-banner alert-warning">${esc(t("tr_confirm_warning_stale"))}</div>` : ""}
                    ${!hasDecisionId ? `<div class="alert-banner alert-info">${esc(t("tr_confirm_no_decision"))}</div>` : `<div><strong>Backend Decision ID:</strong> <span class="mono">${esc(s.latestDecisionRecordId)}</span></div>`}
                    <div class="form-field">
                        <label>Engineer Comments</label>
                        <textarea id="confirm-engineer-comments" class="textarea-input" rows="2" placeholder="Optional engineering sign-off notes..."></textarea>
                    </div>
                </div>
            `;
            submitBtn.disabled = !hasDecisionId || !topRoute;
            submitBtn.textContent = hasDecisionId ? "Confirm via Backend (/api/v1/approvals)" : "Backend Decision ID Required";
            confirmModal.classList.add("open");
        });

        document.getElementById("close-confirm-modal-btn")?.addEventListener("click", () => confirmModal.classList.remove("open"));
        document.getElementById("cancel-confirm-modal-btn")?.addEventListener("click", () => confirmModal.classList.remove("open"));
        document.getElementById("submit-confirm-btn")?.addEventListener("click", async () => {
            const s = ST.get();
            const topRoute = (s.routeEvaluation?.feasible_routes || [])[0];
            if (!s.latestDecisionRecordId || !topRoute) return;
            const comments = document.getElementById("confirm-engineer-comments")?.value || "";
            try {
                const res = await API.submitApproval({
                    decision_id: s.latestDecisionRecordId,
                    engineer_id: "engineer_operator",
                    action: "approve",
                    comments
                });
                ST.saveConfirmation({
                    approval_id: res.approval_id,
                    decision_id: res.decision_id,
                    sample_id: s.activeSampleId,
                    route_id: topRoute.route_id,
                    engineer_id: res.engineer_id,
                    status: res.status,
                    timestamp: res.approved_at
                });
                ST.logActivity("Recommendation Confirmed", `Approved ${topRoute.route_id} (${res.approval_id})`, "info");
                confirmModal.classList.remove("open");
                renderOverview();
                renderRecommendations();
            } catch (err) {
                showGlobalError(err.message);
            }
        });

        // Reports Generation via Backend Agent ReportLab Tool
        document.getElementById("generate-pdf-report-btn")?.addEventListener("click", async () => {
            const btn = document.getElementById("generate-pdf-report-btn");
            btn.disabled = true;
            try {
                await API.chatWithAgent({
                    message: "Generate a complete engineering PDF report for this sample.",
                    sample_id: ST.get().activeSampleId,
                    execution_mode: ST.get().executionMode,
                    provider: "default",
                    model: "deterministic-rules"
                });
                ST.logActivity("PDF Report Compiled", `Generated complete PDF for ${ST.get().activeSampleId}`, "info");
                await renderReports();
            } catch (err) {
                showGlobalError(err.message);
            } finally {
                btn.disabled = false;
            }
        });
        document.getElementById("refresh-reports-btn")?.addEventListener("click", renderReports);

        // Settings
        document.getElementById("settings-save-api-btn")?.addEventListener("click", async () => {
            const val = document.getElementById("settings-api-url").value.trim();
            if (val) {
                localStorage.setItem("petronarm_api_base_url", val);
                await checkBackendAndRegistry();
                await loadSamplesList();
                await hydrateActiveSampleData();
            }
        });

        // AI Provider Settings (Optional Session-Only BYOK for Groq & OpenRouter)
        ["groq", "openrouter"].forEach(prov => {
            const keyInput = document.getElementById(`byok-${prov}-key`);
            const badge = document.getElementById(`byok-${prov}-status`);

            document.getElementById(`byok-${prov}-default-btn`)?.addEventListener("click", () => {
                CFG.setProviderKeyMode(prov, "default");
                renderSettings();
            });
            document.getElementById(`byok-${prov}-own-btn`)?.addEventListener("click", () => {
                CFG.setProviderKeyMode(prov, "byok");
                if (keyInput && keyInput.value.trim()) {
                    CFG.setProviderApiKey(prov, keyInput.value.trim());
                }
                renderSettings();
            });
            keyInput?.addEventListener("input", () => {
                const v = keyInput.value.trim();
                CFG.setProviderApiKey(prov, v);
                if (v) CFG.setProviderKeyMode(prov, "byok");
            });
            document.getElementById(`byok-${prov}-remove-btn`)?.addEventListener("click", () => {
                CFG.removeProviderApiKey(prov);
                if (keyInput) keyInput.value = "";
                renderSettings();
            });
            document.getElementById(`byok-${prov}-test-btn`)?.addEventListener("click", async () => {
                const mode = CFG.getProviderKeyMode(prov);
                const key = mode === "byok" ? (keyInput?.value || "").trim() : "";
                if (mode === "byok" && key) CFG.setProviderApiKey(prov, key);
                if (badge) {
                    badge.className = "badge badge-neutral";
                    badge.textContent = t("st_byok_status_testing");
                }
                try {
                    const res = await API.testProviderConnection(prov, mode, key);
                    if (badge) {
                        badge.className = `badge ${res.ok ? "badge-measured" : "badge-danger"}`;
                        badge.textContent = res.ok ? t("st_byok_status_ok") : (res.message || t("st_byok_status_err"));
                    }
                } catch (err) {
                    if (badge) {
                        badge.className = "badge badge-danger";
                        badge.textContent = err.message || t("st_byok_status_err");
                    }
                }
            });
        });

        ["demo", "real"].forEach(m => {
            document.getElementById(`mode-${m}-btn`)?.addEventListener("click", async () => {
                try {
                    await API.setRegistryMode(m.toUpperCase());
                    await checkBackendAndRegistry();
                    renderSettings();
                    renderOverview();
                } catch (err) {
                    showGlobalError(err.message);
                }
            });
        });
    }

    // =========================================================================
    // Initialization
    // =========================================================================
    async function init() {
        applyThemeAndLang();
        bindEvents();

        const hash = window.location.hash.replace("#", "");
        if (hash) navigateTo(hash);

        await checkBackendAndRegistry();
        await loadSamplesList();
        await hydrateActiveSampleData();
    }

    document.addEventListener("DOMContentLoaded", init);
})();

