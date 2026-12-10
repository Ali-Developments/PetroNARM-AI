import re
from pathlib import Path
from playwright.sync_api import sync_playwright

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def test_i18n_key_parity_and_dashboard_coverage():
    i18n_js = (FRONTEND_DIR / "js" / "i18n.js").read_text(encoding="utf-8")
    dashboard_html = (FRONTEND_DIR / "dashboard.html").read_text(encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.set_content("<html><body></body></html>")
        page.add_script_tag(content=i18n_js)

        result = page.evaluate(
            """() => {
                const dicts = window.PETRONARM_I18N;
                if (!dicts || !dicts.en || !dicts.ar) return { error: "PETRONARM_I18N.en/ar missing" };
                const enKeys = Object.keys(dicts.en || {});
                const arKeys = Object.keys(dicts.ar || {});
                const missingInAr = enKeys.filter(k => !(k in dicts.ar));
                const missingInEn = arKeys.filter(k => !(k in dicts.en));
                const emptyEn = enKeys.filter(k => !String(dicts.en[k]).trim());
                const emptyAr = arKeys.filter(k => !String(dicts.ar[k]).trim());
                return { enCount: enKeys.length, arCount: arKeys.length, missingInAr, missingInEn, emptyEn, emptyAr, enKeys };
            }"""
        )
        browser.close()

    assert "error" not in result, result
    assert result["missingInAr"] == [], f"Keys missing in Arabic: {result['missingInAr']}"
    assert result["missingInEn"] == [], f"Keys missing in English: {result['missingInEn']}"
    assert result["emptyEn"] == [], f"Empty English keys: {result['emptyEn']}"
    assert result["emptyAr"] == [], f"Empty Arabic keys: {result['emptyAr']}"

    html_keys = set(re.findall(r'data-i18n(?:-placeholder|-title)?="([^"]+)"', dashboard_html))
    defined_keys = set(result["enKeys"])
    missing_from_dict = sorted(html_keys - defined_keys)
    assert missing_from_dict == [], f"data-i18n keys in dashboard.html missing from i18n.js: {missing_from_dict}"


def test_markdown_xss_tables_equations_lists_and_bidi():
    md_js = (FRONTEND_DIR / "js" / "markdown.js").read_text(encoding="utf-8")

    sample_md = """### التحليل الهندسي للعينة PW-001

القيمة المقاسة هي TDS = 60,000 mg/L و Turbidity = 82 NTU و Oil = 120 mg/L، وقيمة SHAP = +0.28 باستخدام petronarm:pilot.

1. المرحلة الأولى:
   - فحص الملوحة 150,000 mg/L
   - فحص التوصيل الكهربائي 85 mS/cm

| Parameter | Value | Unit |
| --- | --- | --- |
| TDS | 60,000 | mg/L |
| SHAP | +0.28 | score |

$$
SI = \\log_{10}\\left(\\frac{IAP}{K_{sp}}\\right)
$$

<script>alert('xss')</script>
<img src=x onerror="alert(1)">
"""

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.set_content("<html><body><div id='out'></div></body></html>")
        page.add_script_tag(content=md_js)

        rendered = page.evaluate(
            """(md) => {
                const html = window.PETRONARM_MARKDOWN.render(md);
                document.getElementById('out').innerHTML = html;
                return {
                    html,
                    tables: document.querySelectorAll('#out table.md-table').length,
                    equations: document.querySelectorAll('#out .md-equation[dir="ltr"]').length,
                    nestedLists: document.querySelectorAll('#out ol.md-list li').length,
                    bdiCount: document.querySelectorAll('#out bdi[dir="ltr"].bidi-tech').length,
                    dirAutoCount: document.querySelectorAll('#out [dir="auto"]').length,
                    scriptCount: document.querySelectorAll('#out script').length,
                    imgCount: document.querySelectorAll('#out img').length,
                    text: document.getElementById('out').innerText,
                };
            }""",
            sample_md,
        )
        browser.close()

    assert rendered["scriptCount"] == 0
    assert rendered["imgCount"] == 0
    assert "onerror=" not in rendered["html"].lower() or "&lt;img" in rendered["html"]
    assert rendered["tables"] == 1
    assert rendered["equations"] == 1
    assert rendered["nestedLists"] >= 1
    assert rendered["bdiCount"] >= 5
    assert rendered["dirAutoCount"] >= 2
    assert "+0.28" in rendered["text"]
    assert "60,000 mg/L" in rendered["text"]
    assert "PW-001" in rendered["text"]
