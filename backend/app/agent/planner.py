"""
Gated Intent Classification & Tool Planning Module for PetroNarm AI.

Ensures casual, general-knowledge, and low-confidence queries never trigger
unnecessary engineering tools, and enforces strict tool-registry validation.
"""
import re
from typing import List, Literal, Optional, Set, Tuple
from pydantic import BaseModel, Field

CONFIDENCE_THRESHOLD = 0.70

APPROVED_TOOLS: Tuple[str, ...] = (
    "get_water_sample",
    "validate_sample",
    "get_risk_prediction",
    "get_shap_explanation",
    "get_feasible_routes",
    "estimate_treatment_cost",
    "generate_engineering_report_pdf",
)
APPROVED_TOOL_SET: Set[str] = set(APPROVED_TOOLS)

IntentType = Literal[
    "casual",
    "domain_knowledge",
    "sample_analysis",
    "risk_assessment",
    "shap_explanation",
    "treatment_routes",
    "cost_estimation",
    "report_generation",
    "complete_advisory",
    "clarification",
]


class IntentPlan(BaseModel):
    """Validated structured output from the gated intent classifier."""
    intent: IntentType
    needs_tools: bool
    required_tools: List[str] = Field(default_factory=list)
    sample_id: Optional[str] = None
    extracted_sample_id: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)


SAMPLE_ID_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])(?:sample\s+)?(PW[-_][A-Za-z0-9_-]+)(?![A-Za-z0-9])",
    re.IGNORECASE,
)

CASUAL_PATTERNS = (
    "ازيك", "أزيك", "عامل ايه", "عامل ايه؟", "أخبارك", "اخبارك", "كيف حالك", "شلونك",
    "اهلا", "أهلا", "أهلاً", "مرحبا", "مرحباً", "السلام عليكم",
    "صباح الخير", "مساء الخير", "شكرا", "شكراً", "تسلم", "تمام",
    "hi", "hello", "hey", "how are you", "who are you", "good morning", "good afternoon",
    "good evening", "thanks", "thank you", "bye", "goodbye", "ok", "okay",
)

ACTIVE_SAMPLE_REFS = (
    "this sample", "current sample", "active sample", "this water",
    "the sample", "these measurements", "this water sample",
    "العينة الحالية", "هذه العينة", "العينة النشطة", "العينة دي", "حلل العينة",
)

HARDWARE_KEYWORDS = (
    "execute treatment", "actuate", "start pump", "open valve", "hardware",
)

DOMAIN_KNOWLEDGE_MARKERS = (
    # English conceptual / engineering questions
    "what is the difference between", "difference between",
    "explain the working principle", "working principle", "principle of",
    "explain what", "explain how", "how does", "how do", "why does", "why do",
    "what are the principles", "define ", "can we use", "is it possible to use",
    "what is produced water", "what is ec", "what is tds", "what is tss", "what is shap",
    # Modern Standard Arabic
    "ما الفرق", "ما هو", "ما هي", "ما هي المياه المنتجة", "اشرح مفهوم", "كيف يعمل", "كيف تؤثر",
    "هل يمكن استخدام", "مبدأ عمل",
    # Egyptian Arabic
    "إيه الفرق", "ايه الفرق", "إيه هو", "ايه هو", "إيه هي", "ايه هي",
    "إزاي", "ازاي", "هل ينفع", "ينفع نستخدم", "بيأثروا", "بتأثر", "تأثير",
    "يعني إيه", "يعني ايه", "بتشتغل إزاي", "بتشتغل ازاي",
)


def extract_sample_id_pair(query: str) -> Tuple[Optional[str], Optional[str]]:
    """Return (raw_extracted_id, normalized_uppercase_id) if present."""
    match = SAMPLE_ID_PATTERN.search(query or "")
    if not match:
        return None, None
    raw_id = match.group(1)
    norm_id = raw_id.upper().replace("_", "-")
    return raw_id, norm_id


def extract_explicit_sample_id(query: str) -> Optional[str]:
    """Return an explicitly mentioned sample ID normalized to uppercase canonical form."""
    _, norm_id = extract_sample_id_pair(query)
    return norm_id


def references_active_sample(query: str) -> bool:
    q = (query or "").lower()
    return any(ref in q for ref in ACTIVE_SAMPLE_REFS)


def filter_approved_tools(tools: List[str]) -> Tuple[List[str], List[str]]:
    """Validate requested tools against APPROVED_TOOL_SET.

    Returns (approved_list, rejected_list).
    """
    approved: List[str] = []
    rejected: List[str] = []
    for t in tools:
        if t in APPROVED_TOOL_SET:
            if t not in approved:
                approved.append(t)
        else:
            rejected.append(t)
    return approved, rejected


def compute_skipped_tools(selected: List[str]) -> List[str]:
    selected_set = set(selected)
    return [t for t in APPROVED_TOOLS if t not in selected_set]


def plan_intent(
    user_query: str,
    context_sample_id: Optional[str] = None,
    allow_context_sample_fallback: bool = False,
) -> IntentPlan:
    """Classify user intent and produce a gated, validated IntentPlan."""
    raw = (user_query or "").strip()
    q = raw.lower()

    if not raw:
        return IntentPlan(
            intent="clarification",
            needs_tools=False,
            required_tools=[],
            sample_id=None,
            confidence=0.30,
        )

    # 1. Casual / conversational check
    cleaned = re.sub(r"[!؟?.,،]+", "", q).strip()
    if cleaned in CASUAL_PATTERNS or (
        len(cleaned.split()) <= 4 and any(cleaned == p or cleaned.startswith(p + " ") for p in CASUAL_PATTERNS)
    ):
        return IntentPlan(
            intent="casual",
            needs_tools=False,
            required_tools=[],
            sample_id=None,
            confidence=0.97,
        )

    raw_extracted_id, explicit_id = extract_sample_id_pair(raw)
    has_active_ref = references_active_sample(raw)

    # 2. Domain knowledge (petroleum, produced water, water chemistry, treatment tech) without a sample
    if not explicit_id and not has_active_ref:
        is_domain_q = any(q.startswith(p) or p in q for p in DOMAIN_KNOWLEDGE_MARKERS)
        if is_domain_q and not any(k in q for k in ("pdf", "generate report", "engineering report", "risk score", "my water sample")):
            return IntentPlan(
                intent="domain_knowledge",
                needs_tools=False,
                required_tools=[],
                sample_id=None,
                confidence=0.93,
            )

    # Resolve target sample_id strictly
    resolved_sample_id: Optional[str] = None
    if explicit_id:
        resolved_sample_id = explicit_id
    elif has_active_ref and context_sample_id:
        resolved_sample_id = context_sample_id
    elif allow_context_sample_fallback and context_sample_id:
        resolved_sample_id = context_sample_id

    # 3. Hardware safety check (ADR-003)
    if any(k in q for k in HARDWARE_KEYWORDS):
        return IntentPlan(
            intent="treatment_routes",
            needs_tools=False,
            required_tools=[],
            sample_id=resolved_sample_id,
            confidence=0.95,
        )

    # 4. Complete advisory / complete engineering report (explicitly requested)
    if any(k in q for k in (
        "complete engineering report", "full engineering assessment", "complete engineering assessment",
        "full advisory", "comprehensive assessment", "complete assessment", "end-to-end analysis",
        "تقييم هندسي شامل", "تقييم شامل", "تقرير هندسي شامل",
    )):
        if not resolved_sample_id:
            return IntentPlan(intent="clarification", needs_tools=False, required_tools=[], sample_id=None, confidence=0.60)
        tools = [
            "get_water_sample",
            "validate_sample",
            "get_risk_prediction",
            "get_shap_explanation",
            "get_feasible_routes",
            "estimate_treatment_cost",
        ]
        if any(k in q for k in ("pdf", "report", "تقرير")):
            tools.append("generate_engineering_report_pdf")
        return IntentPlan(
            intent="complete_advisory",
            needs_tools=True,
            required_tools=tools,
            sample_id=resolved_sample_id,
            confidence=0.95,
        )

    # 5. Report / PDF generation (only when explicitly requested)
    if any(k in q for k in ("pdf", "generate report", "engineering report", "download report", "export report", "assessment report", "تقرير pdf")):
        if not resolved_sample_id:
            return IntentPlan(intent="clarification", needs_tools=False, required_tools=[], sample_id=None, confidence=0.60)
        return IntentPlan(
            intent="report_generation",
            needs_tools=True,
            required_tools=["get_water_sample", "validate_sample", "generate_engineering_report_pdf"],
            sample_id=resolved_sample_id,
            confidence=0.95,
        )

    # 6. SHAP explanation (SHAP tools only)
    if any(k in q for k in ("shap", "feature contribution", "feature importance", "drivers", "attribution", "تفسير shap")):
        if not resolved_sample_id:
            return IntentPlan(intent="clarification", needs_tools=False, required_tools=[], sample_id=None, confidence=0.60)
        return IntentPlan(
            intent="shap_explanation",
            needs_tools=True,
            required_tools=["get_water_sample", "validate_sample", "get_shap_explanation"],
            sample_id=resolved_sample_id,
            confidence=0.94,
        )

    # 7. Risk assessment (risk tools only)
    if any(k in q for k in (
        "risk", "hazard", "scaling", "fouling", "corrosion",
        "خطورة", "خطيرة", "مخاطر", "المخاطر", "الخطورة",
        "مستوى خطورة", "درجة الخطورة", "درجة خطورة", "مخاطر العينة",
        "حلل المخاطر", "حلل مخاطر", "عوامل الخطر", "اشرح المخاطر",
    )):
        if not resolved_sample_id:
            return IntentPlan(intent="clarification", needs_tools=False, required_tools=[], sample_id=None, extracted_sample_id=raw_extracted_id, confidence=0.60)
        return IntentPlan(
            intent="risk_assessment",
            needs_tools=True,
            required_tools=["get_water_sample", "validate_sample", "get_risk_prediction"],
            sample_id=resolved_sample_id,
            extracted_sample_id=raw_extracted_id,
            confidence=0.93,
        )

    # 8. Cost estimation (cost tools only, or routes+cost when cheapest route ranking asked)
    if any(k in q for k in ("cost", "opex", "capex", "savings", "economics", "cheap", "cheapest", "التكلفة")):
        if not resolved_sample_id:
            return IntentPlan(intent="clarification", needs_tools=False, required_tools=[], sample_id=None, confidence=0.60)
        tools = ["get_water_sample", "validate_sample"]
        if any(k in q for k in ("route", "routes", "cheapest", "cheap", "treatment route")):
            tools.append("get_feasible_routes")
        tools.append("estimate_treatment_cost")
        return IntentPlan(
            intent="cost_estimation",
            needs_tools=True,
            required_tools=tools,
            sample_id=resolved_sample_id,
            confidence=0.91,
        )

    # 9. Treatment routes / optimization / recommendation (route tools only)
    if any(k in q for k in ("compare treatment", "treatment route", "routes", "optimize", "optimization", "recommend", "treatment train", "reinjection", "مسار المعالجة", "توصية")):
        if not resolved_sample_id:
            return IntentPlan(intent="clarification", needs_tools=False, required_tools=[], sample_id=None, confidence=0.60)
        return IntentPlan(
            intent="treatment_routes",
            needs_tools=True,
            required_tools=["get_water_sample", "validate_sample", "get_feasible_routes"],
            sample_id=resolved_sample_id,
            confidence=0.91,
        )

    # 10. Sample analysis (sample retrieval + validation only)
    if any(k in q for k in ("analyze", "analysis", "water quality", "sample", "measurements", "parameters", "turbidity", "ph", "tds", "ec", "oil", "salinity", "conductivity", "temperature", "تحليل", "جودة المياه", "العينة")):
        if not resolved_sample_id:
            return IntentPlan(intent="clarification", needs_tools=False, required_tools=[], sample_id=None, confidence=0.62)
        return IntentPlan(
            intent="sample_analysis",
            needs_tools=True,
            required_tools=["get_water_sample", "validate_sample"],
            sample_id=resolved_sample_id,
            confidence=0.90,
        )

    # 11. Ambiguous / Low confidence -> clarification without tools
    return IntentPlan(
        intent="clarification",
        needs_tools=False,
        required_tools=[],
        sample_id=None,
        confidence=0.45,
    )
