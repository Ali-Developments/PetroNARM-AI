/**
 * PETRONARM AI — AI Engineering Copilot (Agent Playground)
 * Fully localized (English LTR / Arabic RTL), XSS-safe Markdown/Table/Equation rendering,
 * per-block bidirectional text isolation, Copy Response, and independent Execution/Comparison modes.
 */
(() => {
    const CFG = window.PETRONARM_CONFIG;
    const API = window.PETRONARM_API;
    const ST = window.PETRONARM_STATE;

    let executionType = "agent"; // "agent" | "direct_llm"
    let chatMode = "single";     // "single" | "compare"
    let conversationId = "CONV-" + Math.random().toString(36).substring(2, 9).toUpperCase();
    let compareConvA = "CMPA-" + Math.random().toString(36).substring(2, 9).toUpperCase();
    let compareConvB = "CMPB-" + Math.random().toString(36).substring(2, 9).toUpperCase();
    let isPending = false;

    function t(key) {
        const lang = ST.get().lang || "en";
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

    function renderMarkdown(text) {
        if (window.PETRONARM_MARKDOWN) {
            return window.PETRONARM_MARKDOWN.render(text);
        }
        return `<p class="md-para" dir="auto">${esc(text)}</p>`;
    }

    function getModelRoleLabel(provider, responseSource) {
        if (responseSource !== "llm") return t("cp_role_det");
        if (provider === "petronarm") return t("cp_role_ft");
        if (provider === "karnak") return t("cp_role_base");
        return t("cp_role_cloud");
    }

    function getModelRoleBadge(provider, responseSource) {
        const label = getModelRoleLabel(provider, responseSource);
        if (responseSource !== "llm") return `<span class="badge badge-danger">${esc(label)}</span>`;
        if (provider === "petronarm") return `<span class="badge badge-manual">${esc(label)}</span>`;
        if (provider === "karnak") return `<span class="badge badge-neutral">${esc(label)}</span>`;
        return `<span class="badge badge-simulated">${esc(label)}</span>`;
    }

    function buildTransparencyGrid(res, requestedProvider, requestedModel) {
        const m = res.llm_metrics || res.details?.llm_metrics || {};
        const isLlm = res.response_source === "llm";
        const isDirect = res.copilot_mode === "direct_llm";
        const toolsList = (res.selected_tools && res.selected_tools.length)
            ? res.selected_tools.join(", ")
            : (isDirect ? t("cp_tools_bypassed") : t("cp_tools_none"));

        const execModeText = isDirect ? t("cp_exec_direct") : t("cp_exec_agent");
        const sourceText = isLlm ? t("cp_source_llm") : t("cp_source_det");

        return `
            <div class="md-meta-grid mono">
                <div><strong>${esc(t("cp_meta_selected"))}:</strong> <bdi dir="ltr">${esc(requestedProvider)} (${esc(requestedModel)})</bdi></div>
                <div><strong>${esc(t("cp_meta_invoked"))}:</strong> <bdi dir="ltr">${esc(res.provider || "default")} (${esc(res.model || "deterministic-rules")})</bdi></div>
                <div><strong>${esc(t("cp_meta_exec_mode"))}:</strong> ${esc(execModeText)}</div>
                <div><strong>${esc(t("cp_meta_source"))}:</strong> ${esc(sourceText)}</div>
                <div><strong>${esc(t("cp_meta_intent"))}:</strong> <bdi dir="ltr">${esc(res.intent || "—")}${!isDirect && res.confidence != null ? ` (${Number(res.confidence).toFixed(2)})` : ""}</bdi></div>
                <div><strong>${esc(t("cp_meta_llm_calls"))}:</strong> <bdi dir="ltr">${res.llm_call_count ?? 0}</bdi></div>
                <div><strong>${esc(t("cp_meta_latency"))}:</strong> <bdi dir="ltr">${m.latency_ms != null ? `${(m.latency_ms / 1000).toFixed(2)}s` : "—"}</bdi></div>
                <div><strong>${esc(t("cp_meta_tokens"))}:</strong> <bdi dir="ltr">${m.generated_tokens != null ? `${m.generated_tokens} (${m.tokens_per_sec ?? "—"} tok/s)` : "—"}</bdi></div>
                <div style="grid-column:1/-1;"><strong>${esc(t("cp_meta_tools"))}:</strong> <bdi dir="ltr">${esc(toolsList)}</bdi></div>
            </div>
        `;
    }

    function populateAssistantCard(el, res, requestedProvider, requestedModel) {
        const isLlm = res.response_source === "llm";
        const isDirect = res.copilot_mode === "direct_llm";
        const sourceLabel = isLlm ? t("cp_source_llm") : t("cp_source_det");

        const unverifiedBanner = isDirect && isLlm
            ? `<div style="margin-bottom:8px;padding:6px 10px;background:var(--warning-bg);border:1px solid rgba(217,119,6,0.35);border-radius:5px;font-size:12px;color:var(--warning);font-weight:600;">
                ⚠ ${esc(t("cp_unverified_banner"))}
               </div>`
            : "";

        const warningsHtml = (res.warnings || []).length
            ? `<div style="margin-top:8px;font-size:12px;color:var(--warning);" dir="auto">⚠ ${esc(res.warnings.join(" | "))}</div>`
            : "";

        let reportHtml = "";
        if (res.downloadable_report && res.downloadable_report.report_id) {
            const rep = res.downloadable_report;
            const dlUrl = API.getReportDownloadUrl(rep.report_id);
            reportHtml = `
                <div style="margin-top:10px;padding:10px;background:var(--turquoise-soft);border:1px solid var(--turquoise);border-radius:6px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
                    <div style="font-size:12px;">
                        <strong>📄 ${esc(rep.title || "Engineering Report")}</strong><br>
                        <span class="mono ltr-num">${esc(rep.file_name || rep.report_id)}</span>
                    </div>
                    <a class="btn btn-primary btn-sm" style="text-decoration:none;" href="${esc(dlUrl)}" target="_blank" rel="noopener">${esc(t("download_pdf"))}</a>
                </div>
            `;
        }

        el.innerHTML = `
            <div class="chat-msg-meta">
                <span>✦ <bdi dir="ltr">${esc(isLlm ? `${res.provider} (${res.model})` : t("cp_source_det"))}</bdi> ${getModelRoleBadge(res.provider, res.response_source)}</span>
                <span class="chat-msg-actions">
                    <span class="badge ${isLlm ? "badge-measured" : "badge-neutral"}">${esc(sourceLabel)}</span>
                    <button type="button" class="copy-msg-btn">${esc(t("cp_copy_btn"))}</button>
                </span>
            </div>
            ${unverifiedBanner}
            <div class="md-body">${renderMarkdown(res.reply)}</div>
            ${reportHtml}
            ${warningsHtml}
            ${buildTransparencyGrid(res, requestedProvider, requestedModel)}
        `;

        const copyBtn = el.querySelector(".copy-msg-btn");
        if (copyBtn) {
            copyBtn.addEventListener("click", async () => {
                try {
                    await navigator.clipboard.writeText(res.reply || "");
                    copyBtn.textContent = t("cp_copied_btn");
                    setTimeout(() => { copyBtn.textContent = t("cp_copy_btn"); }, 1500);
                } catch {
                    // Fallback copy if clipboard API restricted
                }
            });
        }
    }

    function buildAssistantCard(res, requestedProvider, requestedModel) {
        const el = document.createElement("div");
        el.className = "chat-msg chat-msg-assistant";
        el.style.maxWidth = chatMode === "compare" ? "100%" : "85%";
        el._petronarmPayload = { res, requestedProvider, requestedModel };
        populateAssistantCard(el, res, requestedProvider, requestedModel);
        return el;
    }

    function buildErrorCard(provider, errMsg) {
        const el = document.createElement("div");
        el.className = "chat-msg chat-msg-assistant";
        el.style.borderColor = "var(--danger)";
        el.style.maxWidth = chatMode === "compare" ? "100%" : "85%";
        el._petronarmError = { provider, errMsg };
        el.innerHTML = `
            <div class="chat-msg-meta" style="color:var(--danger);">
                <span>✕ ${esc(t("cp_err_title"))}</span>
                <span class="mono ltr-num">${esc(provider)}</span>
            </div>
            <div style="color:var(--danger);font-size:13px;" dir="auto">${esc(errMsg)}</div>
        `;
        return el;
    }

    function syncCopilotContext() {
        const s = ST.get();
        const sample = s.activeSample;
        const box = document.getElementById("cp-context-summary");
        if (box) {
            const modeBadge = `<span class="badge ${s.executionMode === "REAL" ? "badge-measured" : "badge-simulated"}">${esc(s.executionMode)}</span>`;
            const execBadge = `<span class="badge badge-neutral">${esc(executionType === "direct_llm" ? t("cp_exec_direct") : t("cp_exec_agent"))}</span>`;
            box.innerHTML = sample ? `
                <div style="display:grid;gap:4px;">
                    <div><strong>${esc(t("cp_ctx_sample"))}:</strong> <bdi dir="ltr" class="mono">${esc(sample.sample_id)}</bdi></div>
                    <div><strong>${esc(t("cp_ctx_mode"))}:</strong> ${modeBadge} ${execBadge}</div>
                    <div><bdi dir="ltr" class="bidi-tech"><strong>EC:</strong> ${sample.ec_ms_cm ?? "—"} mS/cm</bdi> · <bdi dir="ltr" class="bidi-tech"><strong>TDS:</strong> ${sample.tds_mg_l != null ? Number(sample.tds_mg_l).toLocaleString("en-US") : "—"} mg/L</bdi></div>
                    <div><bdi dir="ltr" class="bidi-tech"><strong>pH:</strong> ${sample.ph ?? "—"}</bdi> · <bdi dir="ltr" class="bidi-tech"><strong>Oil:</strong> ${sample.oil_mg_l ?? "—"} mg/L</bdi></div>
                </div>
            ` : `<span>${esc(t("cp_ctx_no_sample"))}</span>`;
        }
        const sessEl = document.getElementById("cp-session-id");
        if (sessEl) {
            sessEl.textContent = chatMode === "compare" ? `${compareConvA} | ${compareConvB}` : conversationId;
        }
    }

    function renderWelcomeCardHtml() {
        const bodyParas = String(t("cp_welcome_body") || "")
            .split(/\n\s*\n/)
            .map(p => p.trim())
            .filter(Boolean)
            .map(p => `<p class="md-para" dir="auto">${esc(p)}</p>`)
            .join("");
        return `
            <div class="chat-msg chat-msg-assistant" data-welcome-card="true">
                <div class="chat-msg-meta">
                    <span dir="ltr">✦ ${esc(t("cp_welcome_title"))}</span>
                    <span class="badge badge-neutral">${esc(t("cp_welcome_badge"))}</span>
                </div>
                ${bodyParas}
            </div>
        `;
    }

    function appendWelcomeMessage() {
        const box = document.getElementById("cp-chat-messages");
        if (box) box.innerHTML = renderWelcomeCardHtml();
        const boxA = document.getElementById("cp-compare-messages-a");
        const boxB = document.getElementById("cp-compare-messages-b");
        if (boxA) boxA.innerHTML = `<div class="empty-state" data-compare-empty="true" style="padding:16px;font-size:12.5px;">${esc(t("cp_compare_empty"))}</div>`;
        if (boxB) boxB.innerHTML = `<div class="empty-state" data-compare-empty="true" style="padding:16px;font-size:12.5px;">${esc(t("cp_compare_empty"))}</div>`;
    }

    function retranslateCopilotUI() {
        // Re-translate welcome card, context box, headers, and metadata chrome WITHOUT clearing active chat messages
        const welcome = document.querySelector('[data-welcome-card="true"]');
        if (welcome) {
            welcome.outerHTML = renderWelcomeCardHtml();
        }
        document.querySelectorAll('[data-compare-empty="true"]').forEach(el => {
            el.textContent = t("cp_compare_empty");
        });
        document.querySelectorAll(".chat-msg-assistant").forEach(el => {
            if (el._petronarmPayload) {
                const { res, requestedProvider, requestedModel } = el._petronarmPayload;
                populateAssistantCard(el, res, requestedProvider, requestedModel);
            } else if (el._petronarmError) {
                const { provider, errMsg } = el._petronarmError;
                el.innerHTML = `
                    <div class="chat-msg-meta" style="color:var(--danger);">
                        <span>✕ ${esc(t("cp_err_title"))}</span>
                        <span class="mono ltr-num">${esc(provider)}</span>
                    </div>
                    <div style="color:var(--danger);font-size:13px;" dir="auto">${esc(errMsg)}</div>
                `;
            }
        });

        const hint = document.getElementById("cp-exec-mode-hint");
        if (hint) {
            hint.textContent = executionType === "direct_llm" ? t("cp_hint_direct") : t("cp_hint_agent");
        }
        updateCompareHeaders();
        syncCopilotContext();
    }

    function setExecutionType(nextType) {
        executionType = nextType === "direct_llm" ? "direct_llm" : "agent";
        const isDirect = executionType === "direct_llm";

        document.getElementById("cp-exec-agent-btn")?.classList.toggle("btn-primary", !isDirect);
        document.getElementById("cp-exec-agent-btn")?.classList.toggle("btn-secondary", isDirect);
        document.getElementById("cp-exec-direct-btn")?.classList.toggle("btn-primary", isDirect);
        document.getElementById("cp-exec-direct-btn")?.classList.toggle("btn-secondary", !isDirect);

        const hint = document.getElementById("cp-exec-mode-hint");
        if (hint) hint.textContent = isDirect ? t("cp_hint_direct") : t("cp_hint_agent");

        updateHeaderBadge();
        syncCopilotContext();
    }

    function setChatMode(mode) {
        chatMode = mode === "compare" ? "compare" : "single";
        const isCompare = chatMode === "compare";

        document.getElementById("cp-mode-single-btn")?.classList.toggle("btn-primary", !isCompare);
        document.getElementById("cp-mode-single-btn")?.classList.toggle("btn-secondary", isCompare);
        document.getElementById("cp-mode-compare-btn")?.classList.toggle("btn-primary", isCompare);
        document.getElementById("cp-mode-compare-btn")?.classList.toggle("btn-secondary", !isCompare);

        const singleCtrl = document.getElementById("cp-single-controls");
        const compareCtrl = document.getElementById("cp-compare-controls");
        const singleBox = document.getElementById("cp-chat-messages");
        const compareGrid = document.getElementById("cp-compare-grid");

        if (singleCtrl) singleCtrl.style.display = isCompare ? "none" : "block";
        if (compareCtrl) compareCtrl.style.display = isCompare ? "block" : "none";
        if (singleBox) singleBox.style.display = isCompare ? "none" : "flex";
        if (compareGrid) compareGrid.style.display = isCompare ? "grid" : "none";

        updateCompareHeaders();
        updateHeaderBadge();
        syncCopilotContext();
    }

    function updateHeaderBadge() {
        const badge = document.getElementById("cp-provider-badge");
        if (!badge) return;
        const execTag = executionType === "direct_llm" ? "DIRECT LLM" : "AGENT";
        if (chatMode === "compare") {
            const provA = document.getElementById("cp-compare-a-select")?.value || "karnak";
            const provB = document.getElementById("cp-compare-b-select")?.value || "petronarm";
            badge.textContent = `${execTag} · ${provA} vs ${provB}`;
        } else {
            const prov = document.getElementById("cp-provider-select")?.value || "groq";
            const model = document.getElementById("cp-model-input")?.value || "";
            badge.textContent = `${execTag} · ${prov} · ${model}`;
        }
    }

    function updateCompareHeaders() {
        const provA = document.getElementById("cp-compare-a-select")?.value || "karnak";
        const provB = document.getElementById("cp-compare-b-select")?.value || "petronarm";
        const cfgA = CFG.PROVIDERS[provA] || { label: provA };
        const cfgB = CFG.PROVIDERS[provB] || { label: provB };

        const tA = document.getElementById("cp-col-a-title");
        const tB = document.getElementById("cp-col-b-title");
        const rA = document.getElementById("cp-col-a-role");
        const rB = document.getElementById("cp-col-b-role");
        if (tA) tA.textContent = cfgA.label;
        if (tB) tB.textContent = cfgB.label;
        if (rA) rA.textContent = getModelRoleLabel(provA, "llm");
        if (rB) rB.textContent = getModelRoleLabel(provB, "llm");
        updateHeaderBadge();
    }

    async function runSingleChat(messageText) {
        const s = ST.get();
        const provider = document.getElementById("cp-provider-select")?.value || "groq";
        const model = document.getElementById("cp-model-input")?.value.trim() || CFG.PROVIDERS[provider]?.defaultModel;
        const box = document.getElementById("cp-chat-messages");

        const userEl = document.createElement("div");
        userEl.className = "chat-msg chat-msg-user";
        userEl.setAttribute("dir", "auto");
        userEl.innerHTML = `<p class="md-para" dir="auto">${esc(messageText)}</p>`;
        box.appendChild(userEl);

        const loadingEl = document.createElement("div");
        loadingEl.className = "chat-msg chat-msg-assistant";
        loadingEl.innerHTML = `<div style="color:var(--text-muted);font-size:13px;">${esc(t("cp_running"))} <bdi dir="ltr" class="mono">${esc(provider)} (${esc(model)})</bdi>...</div>`;
        box.appendChild(loadingEl);
        box.scrollTop = box.scrollHeight;

        try {
            const response = await API.chatWithAgent({
                message: messageText,
                conversation_id: conversationId,
                sample_id: s.activeSampleId || "PW-001",
                execution_mode: s.executionMode || "DEMO",
                copilot_mode: executionType,
                provider,
                model,
                user_id: "engineer_operator",
                dashboard_context: {
                    manual_lab_records: s.labRecordsBySample[s.activeSampleId] || [],
                    unit_configs: s.unitConfigs
                }
            });
            loadingEl.remove();
            if (response.conversation_id) {
                conversationId = response.conversation_id;
                syncCopilotContext();
            }
            if (response.decision_record_id) s.latestDecisionRecordId = response.decision_record_id;
            box.appendChild(buildAssistantCard(response, provider, model));
            box.scrollTop = box.scrollHeight;
            ST.logActivity("Copilot Response", `${executionType}: ${provider} (${response.intent})`, "info");
        } catch (err) {
            loadingEl.remove();
            box.appendChild(buildErrorCard(provider, err.message || "Failed to reach /api/v1/agent/chat"));
            box.scrollTop = box.scrollHeight;
        }
    }

    async function runCompareChat(messageText) {
        const s = ST.get();
        const provA = document.getElementById("cp-compare-a-select")?.value || "karnak";
        const provB = document.getElementById("cp-compare-b-select")?.value || "petronarm";
        const modelA = CFG.PROVIDERS[provA]?.defaultModel;
        const modelB = CFG.PROVIDERS[provB]?.defaultModel;
        const boxA = document.getElementById("cp-compare-messages-a");
        const boxB = document.getElementById("cp-compare-messages-b");

        [boxA, boxB].forEach(b => {
            b.querySelectorAll('[data-compare-empty="true"]').forEach(e => e.remove());
            const u = document.createElement("div");
            u.className = "chat-msg chat-msg-user";
            u.style.maxWidth = "100%";
            u.innerHTML = `<p class="md-para" dir="auto">${esc(messageText)}</p>`;
            b.appendChild(u);
        });

        const loadA = document.createElement("div");
        loadA.className = "chat-msg chat-msg-assistant";
        loadA.style.maxWidth = "100%";
        loadA.innerHTML = `${esc(t("cp_running"))} <bdi dir="ltr" class="mono">${esc(provA)} (${esc(modelA)})</bdi>...`;
        boxA.appendChild(loadA);

        const loadB = document.createElement("div");
        loadB.className = "chat-msg chat-msg-assistant";
        loadB.style.maxWidth = "100%";
        loadB.innerHTML = `${esc(t("cp_queued"))} <bdi dir="ltr" class="mono">${esc(provB)} (${esc(modelB)})</bdi>...`;
        boxB.appendChild(loadB);

        const basePayload = {
            message: messageText,
            sample_id: s.activeSampleId || "PW-001",
            execution_mode: s.executionMode || "DEMO",
            copilot_mode: executionType,
            user_id: "engineer_operator",
            dashboard_context: {
                manual_lab_records: s.labRecordsBySample[s.activeSampleId] || [],
                unit_configs: s.unitConfigs
            }
        };

        // Sequential execution preserves 8GB RTX 4060 VRAM stability
        try {
            const resA = await API.chatWithAgent({ ...basePayload, conversation_id: compareConvA, provider: provA, model: modelA });
            loadA.remove();
            boxA.appendChild(buildAssistantCard(resA, provA, modelA));
        } catch (err) {
            loadA.remove();
            boxA.appendChild(buildErrorCard(provA, err.message));
        }

        loadB.innerHTML = `${esc(t("cp_running"))} <bdi dir="ltr" class="mono">${esc(provB)} (${esc(modelB)})</bdi>...`;
        try {
            const resB = await API.chatWithAgent({ ...basePayload, conversation_id: compareConvB, provider: provB, model: modelB });
            loadB.remove();
            boxB.appendChild(buildAssistantCard(resB, provB, modelB));
        } catch (err) {
            loadB.remove();
            boxB.appendChild(buildErrorCard(provB, err.message));
        }
        ST.logActivity("Model Comparison", `[${executionType}] ${provA} vs ${provB}`, "info");
    }

    async function sendChatMessage(messageText) {
        if (isPending || !messageText.trim()) return;
        isPending = true;
        const sendBtn = document.getElementById("cp-send-btn");
        if (sendBtn) sendBtn.disabled = true;

        try {
            if (chatMode === "compare") {
                await runCompareChat(messageText);
            } else {
                await runSingleChat(messageText);
            }
        } finally {
            isPending = false;
            if (sendBtn) sendBtn.disabled = false;
        }
    }

    function initCopilot() {
        appendWelcomeMessage();
        syncCopilotContext();
        updateCompareHeaders();

        const provSelect = document.getElementById("cp-provider-select");
        const modelInput = document.getElementById("cp-model-input");

        if (provSelect && modelInput) {
            provSelect.addEventListener("change", () => {
                const p = provSelect.value;
                modelInput.value = CFG.PROVIDERS[p]?.defaultModel || "deterministic-rules";
                updateHeaderBadge();
            });
            modelInput.addEventListener("input", updateHeaderBadge);
        }

        document.getElementById("cp-exec-agent-btn")?.addEventListener("click", () => setExecutionType("agent"));
        document.getElementById("cp-exec-direct-btn")?.addEventListener("click", () => setExecutionType("direct_llm"));
        document.getElementById("cp-mode-single-btn")?.addEventListener("click", () => setChatMode("single"));
        document.getElementById("cp-mode-compare-btn")?.addEventListener("click", () => setChatMode("compare"));
        document.getElementById("cp-compare-a-select")?.addEventListener("change", updateCompareHeaders);
        document.getElementById("cp-compare-b-select")?.addEventListener("change", updateCompareHeaders);

        document.getElementById("cp-new-session-btn")?.addEventListener("click", () => {
            conversationId = "CONV-" + Math.random().toString(36).substring(2, 9).toUpperCase();
            compareConvA = "CMPA-" + Math.random().toString(36).substring(2, 9).toUpperCase();
            compareConvB = "CMPB-" + Math.random().toString(36).substring(2, 9).toUpperCase();
            syncCopilotContext();
            appendWelcomeMessage();
        });

        document.getElementById("cp-clear-btn")?.addEventListener("click", appendWelcomeMessage);

        const chatInput = document.getElementById("cp-chat-input");
        if (chatInput) {
            chatInput.addEventListener("input", () => {
                chatInput.style.height = "auto";
                const nextH = Math.min(chatInput.scrollHeight, 180);
                chatInput.style.height = nextH + "px";
                chatInput.style.overflowY = chatInput.scrollHeight > 180 ? "auto" : "hidden";
            });
            chatInput.addEventListener("keydown", (e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    document.getElementById("cp-chat-form")?.requestSubmit();
                }
            });
        }

        document.getElementById("cp-chat-form")?.addEventListener("submit", (e) => {
            e.preventDefault();
            if (!chatInput) return;
            const txt = chatInput.value.trim();
            if (!txt) return;
            chatInput.value = "";
            chatInput.style.height = "auto";
            chatInput.style.overflowY = "hidden";
            sendChatMessage(txt);
        });

        document.querySelectorAll(".cp-prompt-btn").forEach(btn => {
            btn.addEventListener("click", () => sendChatMessage(btn.textContent.trim()));
        });
    }

    window.PETRONARM_COPILOT_SYNC = syncCopilotContext;
    window.PETRONARM_COPILOT_RETRANSLATE = retranslateCopilotUI;
    document.addEventListener("DOMContentLoaded", initCopilot);
})();
