/**
 * PETRONARM AI — XSS-Safe Bidirectional Markdown, Table & Equation Renderer
 * Preserves exact model output without rewriting, summarizing, or altering numbers/signs.
 * Automatically detects per-block direction (dir="auto") and isolates technical values/units (<bdi dir="ltr">).
 */
window.PETRONARM_MARKDOWN = (() => {
    function escapeHtml(str) {
        return String(str ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    /**
     * Wrap technical identifiers, equations like "TDS = 60,000 mg/L", signed numbers like "+0.28",
     * and number+unit expressions inside <bdi dir="ltr" class="bidi-tech"> so Arabic prose
     * never scrambles their order.
     */
    function isolateTechnicalTokens(htmlText) {
        // Protect already-created HTML tags from token wrapping
        const tagStore = [];
        let masked = htmlText.replace(/<[^>]+>/g, (m) => {
            const idx = tagStore.length;
            tagStore.push(m);
            return `\u0001TAG${idx}\u0001`;
        });

        // 1. Key = Value Unit expressions (e.g. TDS = 60,000 mg/L, SHAP = +0.28, Oil = 120 mg/L)
        masked = masked.replace(
            /\b([A-Za-z][A-Za-z0-9_/-]{0,18}\s*=\s*[+-]?\d[\d,]*(?:\.\d+)?(?:\s*(?:mg\/L|mS\/cm|NTU|L\/min|m³\/d|m3\/d|USD\/m³|kWh\/m³|bar|°C|ppm|ppb|%))?)/g,
            '<bdi dir="ltr" class="bidi-tech">$1</bdi>'
        );

        // 2. Model IDs / Sample IDs / Route IDs (e.g. petronarm:pilot, karnak-6b, PW-001, R-02)
        masked = masked.replace(
            /\b((?:PW|DEC|REP|CONV|RUN)-[A-Za-z0-9-]+|R-\d{2}|petronarm:pilot|karnak-6b)\b/g,
            (full, _g, offset, src) => {
                // Skip if already inside a <bdi>
                const before = src.slice(Math.max(0, offset - 35), offset);
                if (before.includes('class="bidi-tech">') && !before.includes("</bdi>")) return full;
                return `<bdi dir="ltr" class="bidi-tech">${full}</bdi>`;
            }
        );

        // 3. Standalone number + engineering unit (e.g. 85 mS/cm, 150,000 mg/L, 82 NTU, $1.42/m³)
        masked = masked.replace(
            /(?:^|(?<=[\s(,:،]))([+-]?\$?\d[\d,]*(?:\.\d+)?\s*(?:mg\/L|mS\/cm|NTU|L\/min|m³\/d|m3\/d|USD\/m³|\/m³|kWh\/m³|bar|°C|ppm|ppb))/g,
            (full, cap, offset, src) => {
                const before = src.slice(Math.max(0, offset - 40), offset);
                if (before.includes('class="bidi-tech">') && !before.includes("</bdi>")) return full;
                return `<bdi dir="ltr" class="bidi-tech">${cap}</bdi>`;
            }
        );

        // 4. Signed numbers like +0.28 or -0.15
        masked = masked.replace(
            /(?:^|(?<=[\s(,:،]))([+-]\d+(?:\.\d+)?)(?=$|[\s).,،؛؟!])/g,
            (full, cap, offset, src) => {
                const before = src.slice(Math.max(0, offset - 40), offset);
                if (before.includes('class="bidi-tech">') && !before.includes("</bdi>")) return full;
                return `<bdi dir="ltr" class="bidi-tech">${cap}</bdi>`;
            }
        );

        return masked.replace(/\u0001TAG(\d+)\u0001/g, (_, idx) => tagStore[Number(idx)]);
    }

    function formatInline(rawEscaped, mathInlineStore) {
        let s = rawEscaped;

        // Inline code
        const codeStore = [];
        s = s.replace(/`([^`]+)`/g, (_, code) => {
            const idx = codeStore.length;
            codeStore.push(`<code class="md-inline-code" dir="ltr">${code}</code>`);
            return `\u0002CODE${idx}\u0002`;
        });

        // Inline math \( ... \)
        s = s.replace(/\\\((.+?)\\\)/g, (_, eq) => {
            const idx = mathInlineStore.length;
            mathInlineStore.push(`<span class="md-math-inline" dir="ltr">${eq}</span>`);
            return `\u0002MATHI${idx}\u0002`;
        });

        // Bold & italic
        s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
        s = s.replace(/__([^_]+)__/g, "<strong>$1</strong>");
        s = s.replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, "<em>$1</em>");

        // Isolate engineering tokens & units
        s = isolateTechnicalTokens(s);

        // Restore inline math and inline code
        s = s.replace(/\u0002MATHI(\d+)\u0002/g, (_, i) => mathInlineStore[Number(i)]);
        s = s.replace(/\u0002CODE(\d+)\u0002/g, (_, i) => codeStore[Number(i)]);
        return s;
    }

    function isTableSeparator(line) {
        return /^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$/.test(line);
    }

    function splitTableRow(line) {
        const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
        return trimmed.split("|").map(c => c.trim());
    }

    function render(text) {
        if (!text) return "";
        const normalized = String(text).replace(/\r\n?/g, "\n");
        let escaped = escapeHtml(normalized);

        // 1. Extract fenced code blocks ```lang ... ```
        const codeBlocks = [];
        escaped = escaped.replace(/```([A-Za-z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, body) => {
            const idx = codeBlocks.length;
            const langLabel = lang ? `<div class="md-code-lang">${lang}</div>` : "";
            codeBlocks.push(`<div class="md-code-wrap" dir="ltr">${langLabel}<pre class="md-code-block"><code>${body.replace(/\n$/, "")}</code></pre></div>`);
            return `\n\u0003CODEBLK${idx}\u0003\n`;
        });

        // 2. Extract display math blocks $$...$$ or \[...\]
        const mathBlocks = [];
        escaped = escaped.replace(/\$\$([\s\S]+?)\$\$/g, (_, eq) => {
            const idx = mathBlocks.length;
            mathBlocks.push(`<div class="md-equation" dir="ltr">${eq.trim()}</div>`);
            return `\n\u0003MATHBLK${idx}\u0003\n`;
        });
        escaped = escaped.replace(/\\\[([\s\S]+?)\\\]/g, (_, eq) => {
            const idx = mathBlocks.length;
            mathBlocks.push(`<div class="md-equation" dir="ltr">${eq.trim()}</div>`);
            return `\n\u0003MATHBLK${idx}\u0003\n`;
        });

        const mathInlineStore = [];
        const lines = escaped.split("\n");
        const out = [];
        let i = 0;

        while (i < lines.length) {
            const line = lines[i];
            const trimmed = line.trim();

            if (!trimmed) {
                i++;
                continue;
            }

            // Placeholder blocks
            const codeMatch = trimmed.match(/^\u0003CODEBLK(\d+)\u0003$/);
            if (codeMatch) {
                out.push(codeBlocks[Number(codeMatch[1])]);
                i++;
                continue;
            }
            const mathMatch = trimmed.match(/^\u0003MATHBLK(\d+)\u0003$/);
            if (mathMatch) {
                out.push(mathBlocks[Number(mathMatch[1])]);
                i++;
                continue;
            }

            // Horizontal rule
            if (/^(\-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
                out.push('<hr class="md-hr">');
                i++;
                continue;
            }

            // Headings
            const hMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
            if (hMatch) {
                const level = hMatch[1].length;
                const tag = level === 1 ? "h2" : (level === 2 ? "h3" : "h4");
                out.push(`<${tag} class="md-heading md-h${level}" dir="auto">${formatInline(hMatch[2], mathInlineStore)}</${tag}>`);
                i++;
                continue;
            }

            // Markdown Table
            if (trimmed.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
                const headers = splitTableRow(trimmed);
                i += 2;
                const rows = [];
                while (i < lines.length && lines[i].trim().includes("|") && lines[i].trim() !== "") {
                    rows.push(splitTableRow(lines[i]));
                    i++;
                }
                const thHtml = headers.map(h => `<th dir="auto">${formatInline(h, mathInlineStore)}</th>`).join("");
                const trHtml = rows.map(r => {
                    const cells = headers.map((_, ci) => `<td dir="auto">${formatInline(r[ci] ?? "", mathInlineStore)}</td>`).join("");
                    return `<tr>${cells}</tr>`;
                }).join("");
                out.push(`<div class="md-table-wrap"><table class="md-table"><thead><tr>${thHtml}</tr></thead><tbody>${trHtml}</tbody></table></div>`);
                continue;
            }

            // Blockquote
            if (trimmed.startsWith("&gt;")) {
                const quoteLines = [];
                while (i < lines.length && lines[i].trim().startsWith("&gt;")) {
                    quoteLines.push(lines[i].trim().replace(/^&gt;\s?/, ""));
                    i++;
                }
                out.push(`<blockquote class="md-blockquote" dir="auto">${quoteLines.map(ql => formatInline(ql, mathInlineStore)).join("<br>")}</blockquote>`);
                continue;
            }

            // Ordered or unordered list (supports nested indentation)
            const listRegex = /^(\s*)([-*•]|\d+\.)\s+(.+)$/;
            if (listRegex.test(line)) {
                const items = [];
                while (i < lines.length && listRegex.test(lines[i])) {
                    const m = lines[i].match(listRegex);
                    items.push({
                        indent: m[1].length,
                        ordered: /^\d+\./.test(m[2]),
                        content: m[3]
                    });
                    i++;
                }
                const isRootOrdered = items[0].ordered;
                const listTag = isRootOrdered ? "ol" : "ul";
                const liHtml = items.map(it => {
                    const cls = it.indent >= 2 ? ' class="md-li-nested"' : "";
                    return `<li${cls} dir="auto">${formatInline(it.content, mathInlineStore)}</li>`;
                }).join("");
                out.push(`<${listTag} class="md-list">${liHtml}</${listTag}>`);
                continue;
            }

            // Standard paragraph (collect consecutive non-special lines)
            const paraLines = [];
            while (
                i < lines.length &&
                lines[i].trim() !== "" &&
                !/^(#{1,4})\s+/.test(lines[i].trim()) &&
                !lines[i].trim().startsWith("&gt;") &&
                !listRegex.test(lines[i]) &&
                !/^\u0003(?:CODEBLK|MATHBLK)\d+\u0003$/.test(lines[i].trim()) &&
                !(lines[i].trim().includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
            ) {
                paraLines.push(lines[i].trim());
                i++;
            }
            if (paraLines.length) {
                out.push(`<p class="md-para" dir="auto">${paraLines.map(pl => formatInline(pl, mathInlineStore)).join("<br>")}</p>`);
            }
        }

        return out.join("");
    }

    return { render, isolateTechnicalTokens };
})();

