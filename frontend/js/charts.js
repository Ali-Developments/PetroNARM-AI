/**
 * PETRONARM AI — Modular Chart.js Wrappers
 * Theme-aware, RTL-safe, and strictly grounded in backend data.
 */
window.PETRONARM_CHARTS = (() => {
    const instances = {};

    function getThemeColors() {
        const isDark = document.documentElement.getAttribute("data-theme") === "dark";
        return {
            text: isDark ? "#cbd5e1" : "#1e293b",
            muted: isDark ? "#94a3b8" : "#64748b",
            grid: isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(15, 23, 42, 0.08)",
            navy: isDark ? "#38bdf8" : "#0b2d52",
            turquoise: "#0ea5a4",
            cyan: "#06b6d4",
            danger: "#dc2626",
            success: "#059669",
            warning: "#d97706"
        };
    }

    function destroyChart(canvasId) {
        if (instances[canvasId]) {
            instances[canvasId].destroy();
            delete instances[canvasId];
        }
    }

    function renderWaterProfileChart(canvasId, sample) {
        destroyChart(canvasId);
        const canvas = document.getElementById(canvasId);
        if (!canvas || typeof Chart === "undefined" || !sample) return;

        const c = getThemeColors();
        const opt = sample.optional_measurements || {};
        const labels = ["pH (×10)", "Turbidity (NTU)", "Oil (mg/L)", "EC (mS/cm)", "Ca²⁺ (÷10)", "SO₄²⁻ (mg/L)"];
        const values = [
            sample.ph != null ? +(sample.ph * 10).toFixed(1) : 0,
            sample.turbidity_ntu ?? 0,
            sample.oil_mg_l ?? 0,
            sample.ec_ms_cm ?? 0,
            opt.ca_mg_l != null ? +(opt.ca_mg_l / 10).toFixed(1) : 0,
            opt.so4_mg_l ?? 0
        ];

        instances[canvasId] = new Chart(canvas.getContext("2d"), {
            type: "bar",
            data: {
                labels,
                datasets: [{
                    label: `${sample.sample_id} (${sample.provenance || "DEMO_SYNTHETIC"})`,
                    data: values,
                    backgroundColor: [c.navy, c.cyan, c.danger, c.turquoise, "#3b82f6", c.warning],
                    borderRadius: 6,
                    maxBarThickness: 44
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        labels: { color: c.text, font: { family: "Inter, Tajawal, sans-serif", size: 12 } }
                    },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${ctx.parsed.y}`
                        }
                    }
                },
                scales: {
                    x: { ticks: { color: c.muted }, grid: { display: false } },
                    y: { ticks: { color: c.muted }, grid: { color: c.grid }, beginAtZero: true }
                }
            }
        });
    }

    function renderShapBarChart(canvasId, shapData) {
        destroyChart(canvasId);
        const canvas = document.getElementById(canvasId);
        if (!canvas || typeof Chart === "undefined" || !shapData) return;

        const features = shapData.feature_attributions || shapData.top_features || [];
        if (!features.length) return;

        const c = getThemeColors();
        const sorted = [...features].sort((a, b) => Math.abs(b.shap_value) - Math.abs(a.shap_value));
        const labels = sorted.map(f => `${f.feature_name}${f.feature_value != null ? ` (${f.feature_value})` : ""}`);
        const vals = sorted.map(f => f.shap_value);
        const bgColors = vals.map(v => (v >= 0 ? c.danger : c.turquoise));

        instances[canvasId] = new Chart(canvas.getContext("2d"), {
            type: "bar",
            data: {
                labels,
                datasets: [{
                    label: "Local SHAP Contribution (Δ Risk Score)",
                    data: vals,
                    backgroundColor: bgColors,
                    borderRadius: 5,
                    maxBarThickness: 32
                }]
            },
            options: {
                indexAxis: "y",
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { labels: { color: c.text } }
                },
                scales: {
                    x: {
                        ticks: { color: c.muted },
                        grid: { color: c.grid },
                        title: { display: true, text: "SHAP Value (Impact on Model Output)", color: c.muted }
                    },
                    y: { ticks: { color: c.text }, grid: { display: false } }
                }
            }
        });
    }

    function renderShapWaterfallChart(canvasId, shapData) {
        destroyChart(canvasId);
        const canvas = document.getElementById(canvasId);
        if (!canvas || typeof Chart === "undefined" || !shapData) return;

        const features = shapData.feature_attributions || shapData.top_features || [];
        if (!features.length) return;

        const c = getThemeColors();
        const base = shapData.base_risk_score ?? shapData.base_value ?? 0.35;
        let running = base;

        const labels = ["Base Value", ...features.map(f => f.feature_name), "Predicted Output"];
        const bars = [[0, base]];
        const colors = [c.muted];

        features.forEach(f => {
            const next = +(running + f.shap_value).toFixed(4);
            bars.push([Math.min(running, next), Math.max(running, next)]);
            colors.push(f.shap_value >= 0 ? c.danger : c.turquoise);
            running = next;
        });

        const finalVal = shapData.predicted_risk_score ?? running;
        bars.push([0, finalVal]);
        colors.push(c.navy);

        instances[canvasId] = new Chart(canvas.getContext("2d"), {
            type: "bar",
            data: {
                labels,
                datasets: [{
                    label: "SHAP Waterfall Trajectory",
                    data: bars,
                    backgroundColor: colors,
                    borderRadius: 4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const raw = ctx.raw;
                                if (Array.isArray(raw)) {
                                    return `Range: ${raw[0].toFixed(3)} → ${raw[1].toFixed(3)}`;
                                }
                                return String(raw);
                            }
                        }
                    }
                },
                scales: {
                    x: { ticks: { color: c.muted }, grid: { display: false } },
                    y: { ticks: { color: c.muted }, grid: { color: c.grid }, min: 0, max: 1 }
                }
            }
        });
    }

    return {
        renderWaterProfileChart,
        renderShapBarChart,
        renderShapWaterfallChart,
        destroyAll() {
            Object.keys(instances).forEach(destroyChart);
        }
    };
})();

