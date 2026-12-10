from datetime import datetime, timezone
import logging
import time
from typing import Any, Dict, List, Optional
import uuid

from langgraph.graph import END, START, StateGraph

from app.agent.planner import (
    APPROVED_TOOLS,
    CONFIDENCE_THRESHOLD,
    compute_skipped_tools,
    filter_approved_tools,
    plan_intent,
)
from app.agent.state import AgentState, ChatMessage, ToolExecutionRecord

routing_logger = logging.getLogger("petronarm.agent.routing")
from app.agent.tools import EngineeringToolbox
from app.domain.interfaces import (
    CostService,
    ExplainabilityService,
    RecommendationService,
    RiskService,
    TreatmentModuleService,
    ValidationService,
)
from app.repositories.in_memory.conversation_repo import (
    ConversationMessage,
    ConversationSession,
    InMemoryConversationRepository,
)
from app.repositories.interfaces import DecisionRepository, SampleRepository
from app.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    ToolEventSchema,
)
from app.schemas.decision import ApprovalStatus, DecisionRecord
from app.schemas.report import ReportType
from app.schemas.route import TreatmentRoute
from app.schemas.water import ExecutionMode, WaterQuality, WaterSample
from app.services.llm_provider import DEFAULT_MODELS, get_llm, normalize_provider
from app.services.registry import ServiceRegistry
from app.services.reporting.report_generator import DynamicReportService
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage


class AgentWorkflowEngine:
    """LangGraph-based AI Engineering Copilot Orchestrator with Modular Model Slots."""

    def __init__(
        self,
        sample_repo: SampleRepository,
        decision_repo: DecisionRepository,
        validation_service: ValidationService,
        risk_service: RiskService,
        recommendation_service: RecommendationService,
        cost_service: CostService,
        explainability_service: ExplainabilityService,
        module_service: Optional[TreatmentModuleService] = None,
        conversation_repo: Optional[InMemoryConversationRepository] = None,
        registry: Optional[ServiceRegistry] = None,
        report_service: Optional[DynamicReportService] = None,
    ):
        self.sample_repo = sample_repo
        self.decision_repo = decision_repo
        self.validation_service = validation_service
        self.risk_service = risk_service
        self.recommendation_service = recommendation_service
        self.cost_service = cost_service
        self.explainability_service = explainability_service
        self.module_service = module_service or getattr(recommendation_service, "module_service", None)
        self.conversation_repo = conversation_repo or InMemoryConversationRepository()
        self.report_service = report_service or DynamicReportService()

        # Service Registry for Ports-and-Adapters integration
        if registry:
            self.registry = registry
        else:
            self.registry = ServiceRegistry(mode=ExecutionMode.DEMO)
            self.registry.register_demo_adapter("risk", self.risk_service)
            if self.module_service:
                self.registry.register_demo_adapter("module", self.module_service)
            self.registry.register_demo_adapter("recommendation", self.recommendation_service)
            self.registry.register_demo_adapter("cost", self.cost_service)
            self.registry.register_demo_adapter("explainability", self.explainability_service)

        # Instantiate deterministic engineering toolbox
        self.toolbox = EngineeringToolbox(
            sample_repo=self.sample_repo,
            decision_repo=self.decision_repo,
            validation_service=self.validation_service,
            risk_service=self.risk_service,
            module_service=self.module_service,
            recommendation_service=self.recommendation_service,
            cost_service=self.cost_service,
            explainability_service=self.explainability_service,
            report_service=self.report_service,
        )

        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(AgentState)

        # Register workflow nodes
        builder.add_node("parse_request", self._node_parse_request)
        builder.add_node("fetch_data", self._node_fetch_data)
        builder.add_node("validate_data", self._node_validate_data)
        builder.add_node("risk_analysis", self._node_risk_analysis)
        builder.add_node("run_shap", self._node_run_shap)
        builder.add_node("route_workflow", self._node_route_workflow)
        builder.add_node("cost_workflow", self._node_cost_workflow)
        builder.add_node("report_workflow", self._node_report_workflow)
        builder.add_node("decision_builder", self._node_decision_builder)
        builder.add_node("generate_response", self._node_generate_response)

        # Entry pipeline: Gated planner -> either direct response or fetch_data
        builder.add_edge(START, "parse_request")
        builder.add_conditional_edges(
            "parse_request",
            self._route_after_plan,
            {
                "generate_response": "generate_response",
                "fetch_data": "fetch_data",
            },
        )

        # Unknown sample gate: halt tool chain if sample not found
        builder.add_conditional_edges(
            "fetch_data",
            self._route_after_fetch,
            {
                "generate_response": "generate_response",
                "validate_data": "validate_data",
            },
        )

        # Intent-driven routing from validation (strictly gated by required_tools)
        builder.add_conditional_edges(
            "validate_data",
            self._route_from_validation,
            {
                "generate_response": "generate_response",
                "report_workflow": "report_workflow",
                "risk_analysis": "risk_analysis",
                "run_shap": "run_shap",
                "route_workflow": "route_workflow",
                "cost_workflow": "cost_workflow",
            },
        )

        # Gated routing from risk_analysis (no unconditional SHAP)
        builder.add_conditional_edges(
            "risk_analysis",
            self._route_from_risk,
            {
                "run_shap": "run_shap",
                "route_workflow": "route_workflow",
                "cost_workflow": "cost_workflow",
                "generate_response": "generate_response",
            },
        )

        # Gated routing from SHAP
        builder.add_conditional_edges(
            "run_shap",
            self._route_from_shap,
            {
                "route_workflow": "route_workflow",
                "cost_workflow": "cost_workflow",
                "decision_builder": "decision_builder",
                "generate_response": "generate_response",
            },
        )

        # Gated routing from Route workflow
        builder.add_conditional_edges(
            "route_workflow",
            self._route_from_route,
            {
                "cost_workflow": "cost_workflow",
                "decision_builder": "decision_builder",
                "generate_response": "generate_response",
            },
        )

        builder.add_conditional_edges(
            "cost_workflow",
            self._route_from_cost,
            {
                "report_workflow": "report_workflow",
                "decision_builder": "decision_builder",
            },
        )
        builder.add_edge("decision_builder", "generate_response")
        builder.add_edge("report_workflow", "generate_response")
        builder.add_edge("generate_response", END)

        return builder.compile()

    def _route_after_plan(self, state: AgentState) -> str:
        # Hard safety gate: if needs_tools is False or confidence < 0.70, tools are impossible
        if not state.get("needs_tools", False):
            return "generate_response"
        if float(state.get("planner_confidence", 0.0)) < CONFIDENCE_THRESHOLD:
            return "generate_response"
        if not state.get("required_tools"):
            return "generate_response"
        return "fetch_data"

    def _route_after_fetch(self, state: AgentState) -> str:
        if state.get("errors") or not state.get("sample"):
            return "generate_response"
        return "validate_data"

    def _route_from_validation(self, state: AgentState) -> str:
        req = set(state.get("required_tools") or [])
        intent = state.get("intent")
        if "generate_engineering_report_pdf" in req and intent != "complete_advisory":
            return "report_workflow"
        if "get_risk_prediction" in req:
            return "risk_analysis"
        if "get_shap_explanation" in req:
            return "run_shap"
        if "get_feasible_routes" in req:
            return "route_workflow"
        if "estimate_treatment_cost" in req:
            return "cost_workflow"
        return "generate_response"

    def _route_from_risk(self, state: AgentState) -> str:
        req = set(state.get("required_tools") or [])
        if "get_shap_explanation" in req:
            return "run_shap"
        if "get_feasible_routes" in req:
            return "route_workflow"
        if "estimate_treatment_cost" in req:
            return "cost_workflow"
        return "generate_response"

    def _route_from_shap(self, state: AgentState) -> str:
        req = set(state.get("required_tools") or [])
        if "get_feasible_routes" in req:
            return "route_workflow"
        if "estimate_treatment_cost" in req:
            return "cost_workflow"
        if state.get("intent") in ("full_advisory", "complete_advisory"):
            return "decision_builder"
        return "generate_response"

    def _route_from_route(self, state: AgentState) -> str:
        req = set(state.get("required_tools") or [])
        if "estimate_treatment_cost" in req:
            return "cost_workflow"
        if state.get("intent") in ("recommendation", "treatment_routes", "full_advisory", "complete_advisory"):
            return "decision_builder"
        return "generate_response"

    def _route_from_cost(self, state: AgentState) -> str:
        req = set(state.get("required_tools") or [])
        if "generate_engineering_report_pdf" in req:
            return "report_workflow"
        return "decision_builder"

    # --- Node Implementations ---

    def _node_parse_request(self, state: AgentState) -> Dict[str, Any]:
        query = state.get("user_query", "").lower()
        if not state.get("request_id"):
            state["request_id"] = f"REQ-{uuid.uuid4().hex[:8].upper()}"

        # Determine execution mode (DEMO vs REAL)
        mode = state.get("execution_mode")
        if not mode:
            if "mode: real" in query or "mode=real" in query or "real mode" in query:
                mode = "REAL"
            else:
                mode = self.registry.mode.value

        # Gated Intent Classification + Tool Planning stage
        plan = plan_intent(
            user_query=state.get("user_query", ""),
            context_sample_id=state.get("sample_id"),
            allow_context_sample_fallback=bool(state.get("allow_context_sample_fallback", False)),
        )

        approved_tools, rejected_tools = filter_approved_tools(plan.required_tools)
        warnings = list(state.get("warnings", []))
        if rejected_tools:
            warnings.append(f"Rejected unapproved tool(s): {', '.join(rejected_tools)}")

        intent = plan.intent
        confidence = plan.confidence
        needs_tools = bool(plan.needs_tools and approved_tools and confidence >= CONFIDENCE_THRESHOLD)
        if not needs_tools:
            approved_tools = []
            if confidence < CONFIDENCE_THRESHOLD and intent not in ("casual", "domain_knowledge", "general_knowledge"):
                intent = "clarification"

        skipped_tools = compute_skipped_tools(approved_tools)

        # If report generation, detect specific report type
        report_type = ReportType.COMPLETE_ASSESSMENT
        if intent == "report_generation":
            if "water quality" in query or "quality" in query:
                report_type = ReportType.WATER_QUALITY
            elif "risk" in query or "shap" in query:
                report_type = ReportType.RISK_AND_SHAP
            elif "module" in query or "unit" in query:
                report_type = ReportType.MODULE_EVALUATION
            elif "route" in query or "comparison" in query:
                report_type = ReportType.ROUTE_COMPARISON
            elif "cost" in query or "economic" in query or "capex" in query or "opex" in query:
                report_type = ReportType.ECONOMIC_ANALYSIS
            elif "decision" in query or "record" in query:
                report_type = ReportType.DECISION_RECORD
            else:
                report_type = ReportType.COMPLETE_ASSESSMENT

        # LLM Provider and Model extraction
        provider_req = state.get("provider")
        model_req = state.get("model")
        try:
            norm_provider = normalize_provider(provider_req)
        except Exception as e:
            norm_provider = None
            warnings.append(f"Invalid provider requested: {str(e)}")

        routing_logger.info(
            "AgentRouting | raw_query=%r extracted_sample_id=%s normalized_sample_id=%s intent=%s confidence=%.2f needs_tools=%s selected_tools=%s skipped_tools=%s provider=%s model=%s",
            state.get("user_query", ""),
            plan.extracted_sample_id,
            plan.sample_id,
            intent,
            confidence,
            needs_tools,
            approved_tools,
            skipped_tools,
            norm_provider or "default",
            model_req or "deterministic-rules",
        )

        return {
            "request_id": state["request_id"],
            "intent": intent,
            "needs_tools": needs_tools,
            "required_tools": approved_tools,
            "skipped_tools": skipped_tools,
            "planner_confidence": confidence,
            "sample_id": plan.sample_id,
            "report_type": report_type.value,
            "execution_mode": mode,
            "provider": norm_provider,
            "model": model_req,
            "target_end_use": state.get("target_end_use", "subsurface_reinjection"),
            "warnings": warnings,
            "errors": state.get("errors", []),
            "approval_required": intent in ("recommendation", "full_advisory") or any(
                k in query for k in ("execute", "actuate", "start pump", "open valve", "hardware")
            ),
            "provenance": {"is_synthetic": (mode == "DEMO"), "adapters_used": [], "execution_mode": mode},
            "tool_execution_history": state.get("tool_execution_history", []),
            "evidence_sources": state.get("evidence_sources", []),
            "missing_measurements": state.get("missing_measurements", []),
            "uncertainty_notes": state.get("uncertainty_notes", []),
        }

    def _node_fetch_data(self, state: AgentState) -> Dict[str, Any]:
        sample_id = state.get("sample_id", "PW-001")
        sample = self.toolbox.get_water_sample(sample_id)
        tool_history = list(state.get("tool_execution_history", []))
        evidence = list(state.get("evidence_sources", []))

        if not sample:
            tool_history.append(ToolExecutionRecord(
                tool_name="get_water_sample",
                status="failed",
                message=f"Sample '{sample_id}' not found in repository.",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={"sample_id": sample_id}
            ))
            return {
                "errors": state.get("errors", []) + [f"Sample '{sample_id}' not found in repository."],
                "sample": None,
                "tool_execution_history": tool_history
            }

        tool_history.append(ToolExecutionRecord(
            tool_name="get_water_sample",
            status="completed",
            message=f"Retrieved water sample '{sample_id}' (TDS: {sample.tds_mg_l} mg/L, Oil: {sample.oil_mg_l} mg/L, pH: {sample.ph}).",
            timestamp=datetime.now(timezone.utc).isoformat(),
            details={"sample_id": sample_id, "quality_flag": sample.quality_flag.value}
        ))
        evidence.append(f"SampleRepository: {sample_id} ({sample.source}, {sample.timestamp.isoformat()})")

        missing = []
        if sample.optional_measurements:
            if sample.optional_measurements.ba_mg_l is None:
                missing.append("Barium (Ba)")
            if sample.optional_measurements.so4_mg_l is None:
                missing.append("Sulfate (SO4)")
            if sample.optional_measurements.ca_mg_l is None:
                missing.append("Calcium (Ca)")

        return {
            "sample": sample,
            "sample_id": sample_id,
            "tool_execution_history": tool_history,
            "evidence_sources": evidence,
            "missing_measurements": missing
        }

    def _node_validate_data(self, state: AgentState) -> Dict[str, Any]:
        sample = state.get("sample")
        if not sample:
            return {"validation_result": None}

        tool_history = list(state.get("tool_execution_history", []))
        evidence = list(state.get("evidence_sources", []))

        try:
            val = self.toolbox.validate_sample(sample)
            warnings = state.get("warnings", []) + val.warnings
            errors = state.get("errors", []) + val.errors
            tool_history.append(ToolExecutionRecord(
                tool_name="validate_sample",
                status="completed",
                message=f"Validation completed with status '{val.quality_flag.value}'. Valid for inference: {val.is_valid_for_inference}.",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={"quality_flag": val.quality_flag.value, "warnings": val.warnings}
            ))
            evidence.append(f"ValidationService: Flag={val.quality_flag.value}")
        except Exception as e:
            val = None
            warnings = state.get("warnings", []) + [f"Validation service degraded: {str(e)}."]
            errors = state.get("errors", [])
            tool_history.append(ToolExecutionRecord(
                tool_name="validate_sample",
                status="failed",
                message=f"Validation failed: {str(e)}",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={"error": str(e)}
            ))

        return {
            "validation_result": val,
            "warnings": warnings,
            "errors": errors,
            "tool_execution_history": tool_history,
            "evidence_sources": evidence
        }

    def _node_risk_analysis(self, state: AgentState) -> Dict[str, Any]:
        sample = state.get("sample")
        if not sample:
            return {}
        mode = state.get("execution_mode", "DEMO")
        prov = state.get("provenance", {})
        tool_history = list(state.get("tool_execution_history", []))
        evidence = list(state.get("evidence_sources", []))
        uncertainty = list(state.get("uncertainty_notes", []))
        warnings = list(state.get("warnings", []))

        # Check REAL mode configuration
        if mode == "REAL" and not self.registry.is_slot_configured("risk", ExecutionMode.REAL):
            warnings.append("[REAL MODE] Risk Prediction Model (Team: Rana & Hesham) is NOT_CONFIGURED. No empirical weights loaded.")
            return {"risk_result": None, "warnings": warnings}

        try:
            risk = self.toolbox.get_risk_prediction(sample)
            prov["adapters_used"] = list(set(prov.get("adapters_used", []) + ["mock_risk", "risk_service"]))
            tool_history.append(ToolExecutionRecord(
                tool_name="get_risk_prediction",
                status="completed",
                message=f"Risk inferred as '{risk.risk_level.value.upper()}' (score: {risk.risk_score}). Identified hazards: {', '.join(risk.risk_types) or 'None'}.",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={"level": risk.risk_level.value, "score": risk.risk_score, "ood": risk.ood_flag}
            ))
            evidence.append(f"RiskService ({risk.model_version}): Level={risk.risk_level.value}, Score={risk.risk_score}")
            if risk.is_synthetic:
                uncertainty.append("Risk assessment is generated by an operational mock heuristic (mock-v1), not an empirically validated ML model.")
            return {
                "risk_result": risk,
                "provenance": prov,
                "tool_execution_history": tool_history,
                "evidence_sources": evidence,
                "uncertainty_notes": uncertainty
            }
        except Exception as e:
            warnings.append(f"Risk service degraded: {str(e)}.")
            tool_history.append(ToolExecutionRecord(
                tool_name="get_risk_prediction",
                status="failed",
                message=f"Risk service call failed: {str(e)}",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={"error": str(e)}
            ))
            return {
                "risk_result": None,
                "warnings": warnings,
                "provenance": prov,
                "tool_execution_history": tool_history
            }

    def _node_run_shap(self, state: AgentState) -> Dict[str, Any]:
        sample = state.get("sample")
        if not sample:
            return {}
        mode = state.get("execution_mode", "DEMO")
        prov = state.get("provenance", {})
        tool_history = list(state.get("tool_execution_history", []))
        evidence = list(state.get("evidence_sources", []))
        warnings = list(state.get("warnings", []))

        if mode == "REAL" and not self.registry.is_slot_configured("explainability", ExecutionMode.REAL):
            warnings.append("[REAL MODE] SHAP Explainability Model (Team: Ali & Roya) is NOT_CONFIGURED.")
            return {"shap_result": None, "warnings": warnings}

        try:
            shap = self.toolbox.get_shap_explanation(sample)
            prov["adapters_used"] = list(set(prov.get("adapters_used", []) + ["mock_shap", "explainability_service"]))
            tool_history.append(ToolExecutionRecord(
                tool_name="get_shap_explanation",
                status="completed",
                message=f"Retrieved SHAP local feature attributions (Base risk: {shap.base_risk_score}, Predicted: {shap.predicted_risk_score}).",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={"top_features": [f.model_dump() for f in shap.top_features]}
            ))
            evidence.append(f"ExplainabilityService ({shap.model_version}): SHAP local attributions")
            return {
                "shap_result": shap,
                "provenance": prov,
                "tool_execution_history": tool_history,
                "evidence_sources": evidence
            }
        except Exception as e:
            warnings.append(f"Explainability service degraded: {str(e)}.")
            tool_history.append(ToolExecutionRecord(
                tool_name="get_shap_explanation",
                status="failed",
                message=f"SHAP explanation failed: {str(e)}",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={"error": str(e)}
            ))
            return {
                "shap_result": None,
                "warnings": warnings,
                "provenance": prov,
                "tool_execution_history": tool_history
            }

    def _node_route_workflow(self, state: AgentState) -> Dict[str, Any]:
        sample = state.get("sample")
        if not sample:
            return {}
        mode = state.get("execution_mode", "DEMO")
        target_end_use = state.get("target_end_use", "subsurface_reinjection")
        prov = state.get("provenance", {})
        tool_history = list(state.get("tool_execution_history", []))
        evidence = list(state.get("evidence_sources", []))
        uncertainty = list(state.get("uncertainty_notes", []))
        warnings = list(state.get("warnings", []))

        if mode == "REAL" and not self.registry.is_slot_configured("recommendation", ExecutionMode.REAL):
            warnings.append("[REAL MODE] Route Optimization Engine (Team: Nada & Rana) is NOT_CONFIGURED.")
            return {"valid_routes": [], "selected_route": None, "warnings": warnings}

        try:
            rec = self.toolbox.get_feasible_routes(sample, target_end_use)
            selected = rec.valid_routes[0] if rec.valid_routes else None
            prov["adapters_used"] = list(set(prov.get("adapters_used", []) + ["mock_recommendation", "recommendation_service"]))
            warnings = warnings + rec.warnings

            tool_history.append(ToolExecutionRecord(
                tool_name="get_feasible_routes",
                status="completed",
                message=f"Route search for '{target_end_use}' identified {len(rec.valid_routes)} valid and {len(rec.rejected_routes)} rejected trains.",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={
                    "valid_count": len(rec.valid_routes),
                    "rejected_count": len(rec.rejected_routes),
                    "selected_route_id": selected.route_id if selected else None
                }
            ))
            evidence.append(f"RecommendationService ({rec.model_version}): Target={target_end_use}, Selected={selected.route_id if selected else 'None'}")

            for w in rec.warnings:
                if "TBD" in w:
                    uncertainty.append(w)

            return {
                "valid_routes": rec.valid_routes,
                "candidate_routes": rec.valid_routes,
                "selected_route": selected,
                "warnings": warnings,
                "provenance": prov,
                "tool_execution_history": tool_history,
                "evidence_sources": evidence,
                "uncertainty_notes": uncertainty
            }
        except Exception as e:
            warnings.append(f"Route recommendation degraded: {str(e)}.")
            tool_history.append(ToolExecutionRecord(
                tool_name="get_feasible_routes",
                status="failed",
                message=f"Route recommendation failed: {str(e)}",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={"error": str(e)}
            ))
            return {
                "valid_routes": [],
                "candidate_routes": [],
                "selected_route": None,
                "warnings": warnings,
                "provenance": prov,
                "tool_execution_history": tool_history
            }

    def _node_cost_workflow(self, state: AgentState) -> Dict[str, Any]:
        sample = state.get("sample")
        if not sample:
            return {}
        valid_routes = state.get("valid_routes") or [
            TreatmentRoute(
                route_id="R-02",
                modules=["flotation", "media_filtration"],
                expected_outlet_quality=WaterQuality(),
            )
        ]

        mode = state.get("execution_mode", "DEMO")
        if mode == "REAL" and not self.registry.is_slot_configured("cost", ExecutionMode.REAL):
            warnings = list(state.get("warnings", [])) + ["[REAL MODE] Economic Cost Engine (Team: Ali & Roya) is NOT_CONFIGURED."]
            return {"cost_result": None, "warnings": warnings}

        query = state.get("user_query", "").lower()
        is_cost_comparison = any(k in query for k in [
            "cheap", "cheapest", "lowest cost", "minimize cost", "least expensive", "economic"
        ])

        cost_map = {}
        prov = state.get("provenance", {})
        warnings = list(state.get("warnings", []))
        tool_history = list(state.get("tool_execution_history", []))
        evidence = list(state.get("evidence_sources", []))

        for r in valid_routes:
            try:
                c = self.toolbox.estimate_treatment_cost(r, sample)
                cost_map[r.route_id] = (r, c)
            except Exception as e:
                warnings.append(f"Cost estimation degraded for route {r.route_id}: {str(e)}.")

        if not cost_map:
            return {"cost_result": None, "warnings": warnings}

        prov["adapters_used"] = list(set(prov.get("adapters_used", []) + ["mock_cost", "cost_service"]))

        if is_cost_comparison:
            sorted_by_cost = sorted(cost_map.values(), key=lambda item: item[1].distribution.p50 or float("inf"))
            selected_route, selected_cost = sorted_by_cost[0]
        else:
            selected_route = state.get("selected_route") or valid_routes[0]
            selected_cost = cost_map.get(selected_route.route_id, list(cost_map.values())[0])[1]

        tool_history.append(ToolExecutionRecord(
            tool_name="estimate_treatment_cost",
            status="completed",
            message=f"Estimated treatment economics for '{selected_route.route_id}': P50=${selected_cost.distribution.p50}/m³, Net daily savings=${selected_cost.economic_comparison.daily_savings_usd}/day.",
            timestamp=datetime.now(timezone.utc).isoformat(),
            details={
                "route_id": selected_route.route_id,
                "p50": selected_cost.distribution.p50,
                "daily_savings_usd": selected_cost.economic_comparison.daily_savings_usd
            }
        ))
        evidence.append(f"CostService: Baseline disposal=${selected_cost.economic_comparison.baseline_disposal_cost_usd_m3}/m³, P50=${selected_cost.distribution.p50}/m³")

        return {
            "cost_result": selected_cost,
            "selected_route": selected_route,
            "warnings": warnings,
            "provenance": prov,
            "tool_execution_history": tool_history,
            "evidence_sources": evidence
        }

    def _node_report_workflow(self, state: AgentState) -> Dict[str, Any]:
        """Dynamically generate, compile, and store requested PDF engineering report."""
        sample = state.get("sample")
        sample_id = state.get("sample_id", "PW-001")
        if not sample:
            sample = self.toolbox.get_water_sample(sample_id)

        tool_history = list(state.get("tool_execution_history", []))
        evidence = list(state.get("evidence_sources", []))
        warnings = list(state.get("warnings", []))

        report_type_str = state.get("report_type", "COMPLETE_ASSESSMENT")
        try:
            report_type = ReportType(report_type_str)
        except Exception:
            report_type = ReportType.COMPLETE_ASSESSMENT

        target_end_use = state.get("target_end_use", "subsurface_reinjection")
        operator_id = state.get("user_id") or "engineer_operator"
        conv_id = state.get("conversation_id")
        mode = state.get("execution_mode", "DEMO")

        try:
            report_res = self.toolbox.generate_engineering_report_pdf(
                sample_id=sample_id,
                report_type=report_type,
                target_end_use=target_end_use,
                operator_id=operator_id,
                conversation_id=conv_id,
                execution_mode=mode
            )

            tool_history.append(ToolExecutionRecord(
                tool_name="generate_engineering_report_pdf",
                status="completed",
                message=f"Compiled PDF report '{report_res.file_name}' ({report_res.page_count} pages, {report_res.file_size_bytes/1024:.1f} KB).",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={
                    "report_id": report_res.report_id,
                    "report_type": report_res.report_type.value,
                    "download_url": report_res.download_url,
                    "page_count": report_res.page_count
                }
            ))
            evidence.append(f"DynamicReportService: {report_res.report_id} ({report_res.file_name})")

            return {
                "downloadable_report": report_res.model_dump(),
                "tool_execution_history": tool_history,
                "evidence_sources": evidence,
                "warnings": warnings
            }
        except Exception as e:
            warnings.append(f"PDF report generation failed: {str(e)}")
            tool_history.append(ToolExecutionRecord(
                tool_name="generate_engineering_report_pdf",
                status="failed",
                message=f"PDF compilation failed: {str(e)}",
                timestamp=datetime.now(timezone.utc).isoformat(),
                details={"error": str(e)}
            ))
            return {
                "downloadable_report": None,
                "tool_execution_history": tool_history,
                "warnings": warnings
            }

    def _node_decision_builder(self, state: AgentState) -> Dict[str, Any]:
        sample = state.get("sample")
        sample_id = state.get("sample_id", "PW-001")
        risk = state.get("risk_result")
        shap = state.get("shap_result")
        selected_route = state.get("selected_route")
        cost = state.get("cost_result")
        val = state.get("validation_result")
        warnings = list(state.get("warnings", []))

        dec_id = f"DEC-{uuid.uuid4().hex[:8].upper()}"
        top_features = [f.model_dump() for f in shap.top_features] if shap else []

        record = DecisionRecord(
            decision_id=dec_id,
            sample_id=sample_id,
            created_at=datetime.now(timezone.utc),
            risk=risk,
            recommended_route=selected_route,
            expected_quality=selected_route.expected_outlet_quality if selected_route else None,
            cost=cost.distribution if cost else None,
            binding_constraints=selected_route.binding_constraints if selected_route else [],
            explainability={"top_features": top_features},
            warnings=warnings,
            approval_required=True,
            approval_status=ApprovalStatus.PENDING,
            versions={"architecture": "1.0.0-modular", "agent": "copilot-v2"}
        )
        self.decision_repo.save(record)

        return {
            "decision_record_id": dec_id,
            "approval_required": True
        }

    def _node_generate_response(self, state: AgentState) -> Dict[str, Any]:
        intent = state.get("intent", "full_advisory")
        sample_id = state.get("sample_id", "PW-001")
        risk = state.get("risk_result")
        shap = state.get("shap_result")
        selected = state.get("selected_route")
        cost = state.get("cost_result")
        sample = state.get("sample")
        query = state.get("user_query", "").lower()
        mode = state.get("execution_mode", "DEMO")
        report = state.get("downloadable_report")
        provider = state.get("provider")
        model = state.get("model")

        # Unknown sample ID error gate: explicit error, zero fabrication
        not_found_errors = [e for e in state.get("errors", []) if "not found in repository" in e]
        if not_found_errors:
            return {
                "final_response": f"ERROR: {not_found_errors[0]} No measurements, risk scores, or treatment recommendations were fabricated.",
                "provider": provider or "default",
                "model": model or "deterministic-rules",
            }

        # Low-confidence clarification gate (no tools executed)
        if intent == "clarification":
            return {
                "final_response": (
                    "Could you clarify your request? If you want to inspect or evaluate a water sample, "
                    "please include the sample ID (for example, PW-001) or refer to the active sample and specify "
                    "whether you need water quality analysis, risk assessment, SHAP explanation, treatment routes, or a PDF report."
                ),
                "provider": provider or "default",
                "model": model or "deterministic-rules",
            }

        # Hardware safety lockout (ADR-003)
        if any(k in query for k in ["execute", "actuate", "start pump", "open valve", "hardware"]):
            summary = (
                f"SAFETY NOTICE: Direct hardware actuation via the AI Copilot is strictly prohibited. "
                f"PW-ADAPT enforces an isolated human-in-the-loop safety gate (ADR-003). "
                f"To execute recommended route '{selected.route_id if selected else 'R-02'}', an authorized operations engineer "
                f"must review Decision Record '{state.get('decision_record_id', 'DEC-PENDING')}' and sign off via the "
                f"Engineer Approval panel or POST /api/v1/approvals."
            )
            return {"final_response": summary, "provider": provider or "default", "model": model or "deterministic-rules"}

        # Check for unconfigured REAL mode
        real_unconfigured = [w for w in state.get("warnings", []) if "[REAL MODE]" in w]
        if real_unconfigured:
            unconf_str = " ".join(real_unconfigured)
            summary = (
                f"[REAL MODE EXECUTION NOTICE] The following model integration slots are NOT_CONFIGURED: "
                f"{unconf_str} Real model weights have not yet been delivered by other project teams. "
                f"Please switch to DEMO mode for complete virtual simulation."
            )
            return {"final_response": summary, "provider": provider or "default", "model": model or "deterministic-rules"}

        # PDF Download Response
        if report:
            summary = (
                f"Official {report['title']} has been successfully compiled and stored.\n\n"
                f"• Report ID: {report['report_id']}\n"
                f"• Type: {report['report_type']}\n"
                f"• File Name: {report['file_name']} ({report['page_count']} pages, {report['file_size_bytes']/1024:.1f} KB)\n"
                f"• Download URL: {report['download_url']}\n"
                f"• Included Sections: {', '.join(report['sections_included'])}\n\n"
                f"Click the download action card below or navigate to the download endpoint to retrieve your PDF."
            )
            return {"final_response": summary, "provider": provider or "default", "model": model or "deterministic-rules"}

        # Request-level duplicate LLM call guard
        if state.get("llm_invoked", False):
            return {
                "final_response": state.get("final_response") or "",
                "provider": provider or "default",
                "model": model or "deterministic-rules",
                "llm_call_count": int(state.get("llm_call_count", 1)),
            }

        # LLM Provider Branch (Groq, OpenRouter, Local Karnak, PetroNarm Pilot, or Ollama)
        if provider in ("groq", "openrouter", "karnak", "petronarm", "ollama"):
            try:
                llm, resolved_provider, resolved_model = get_llm(provider, model)
                if llm:
                    base_training_prompt = (
                        "You are PetroNarm AI, an engineering copilot specialized in produced-water analysis and treatment. "
                        "Respond in the user's language, using natural Egyptian Arabic when requested. "
                        "Preserve engineering terminology, numerical values, units, module identifiers, and warnings. "
                        "Ground your answers in the supplied engineering context. "
                        "Do not invent measurements, model outputs, treatment recommendations, or experimental results. "
                        "Clearly communicate uncertainty and missing information."
                    )
                    if state.get("needs_tools", False):
                        system_prompt = (
                            f"{base_training_prompt}\n"
                            "CRITICAL CONSTRAINTS:\n"
                            "1. Strict Human-In-The-Loop: Direct hardware actuation, pump activation, or valve opening is prohibited (ADR-003). All decisions require engineer sign-off.\n"
                            "2. Grounding: Rely strictly on the verified simulation data and calculations provided below. Do not fabricate water quality measurements, costs, or risk numbers.\n"
                            f"3. Mode transparency: Current execution mode is {mode}. In DEMO mode, mention that heuristics and simulated models are in use.\n"
                            "4. Format: Respond with clear markdown, bullet points where helpful, and actionable technical advice."
                        )
                    else:
                        system_prompt = base_training_prompt

                    if state.get("needs_tools", False):
                        context_parts = [
                            f"Execution Mode: {mode}",
                            f"Sample ID: {sample_id}",
                            f"Detected Intent: {intent}",
                        ]
                        if sample:
                            context_parts.append(
                                f"Water Quality: Flag={sample.quality_flag.value}, pH={sample.ph}, Oil={sample.oil_mg_l} mg/L, "
                                f"TDS={sample.tds_mg_l} mg/L, Turbidity={sample.turbidity_ntu} NTU, EC={sample.ec_ms_cm} mS/cm, "
                                f"Temperature={sample.temperature_c}°C, Flow={sample.flow_rate_l_min} L/min"
                            )
                        if risk:
                            context_parts.append(
                                f"Risk Assessment: Level={risk.risk_level.value.upper()} (score: {risk.risk_score}), "
                                f"Identified Types: {', '.join(risk.risk_types) or 'None'}"
                            )
                        if shap and shap.top_features:
                            feat_strs = [f"{f.feature_name}: {f.shap_value:+.2f} ({f.direction})" for f in shap.top_features]
                            context_parts.append(
                                f"SHAP Feature Attributions (Base={shap.base_risk_score}, Predicted={shap.predicted_risk_score}): "
                                f"{', '.join(feat_strs)}"
                            )
                        if selected:
                            cost_info = ""
                            if cost and hasattr(cost, 'distribution') and hasattr(cost, 'economic_comparison'):
                                cost_info = (
                                    f", OPEX P50=${cost.distribution.p50}/m³, "
                                    f"Daily Savings=${cost.economic_comparison.daily_savings_usd}/day"
                                )
                            context_parts.append(
                                f"Recommended Treatment Route: {selected.route_id} (Modules: {' + '.join(selected.modules)}), "
                                f"Compliance Status: {selected.compliance_status}{cost_info}"
                            )
                        if state.get("decision_record_id"):
                            context_parts.append(f"Decision Record ID: {state.get('decision_record_id')}")
                        if state.get("warnings"):
                            context_parts.append(f"Engineering Warnings: {'; '.join(state.get('warnings'))}")

                        context_block = "\n".join(context_parts)
                        user_msg_content = f"ENGINEERING SIMULATION CONTEXT:\n{context_block}\n\nOPERATOR QUERY:\n{state.get('user_query', '')}"
                    else:
                        # Casual or general knowledge: answer directly without injecting active sample data
                        user_msg_content = state.get("user_query", "")

                    messages = [
                        SystemMessage(content=system_prompt),
                    ]

                    history = state.get("conversation_history", [])
                    if history:
                        for h in history[-6:-1]:
                            role = h.get("role")
                            content = h.get("content", "")
                            if role == "user":
                                messages.append(HumanMessage(content=content))
                            elif role == "assistant":
                                messages.append(AIMessage(content=content))

                    user_msg_content = user_msg_content
                    messages.append(HumanMessage(content=user_msg_content))

                    tool_history = list(state.get("tool_execution_history", []))
                    t0 = time.perf_counter()
                    llm_res = llm.invoke(messages)
                    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    llm_text = llm_res.content if hasattr(llm_res, "content") else str(llm_res)

                    # Extract real token & speed telemetry from Ollama / LangChain metadata
                    resp_meta = getattr(llm_res, "response_metadata", {}) or {}
                    usage_meta = getattr(llm_res, "usage_metadata", {}) or {}
                    gen_tokens = resp_meta.get("eval_count") or usage_meta.get("output_tokens")
                    eval_duration_ns = resp_meta.get("eval_duration")
                    tokens_per_sec = None
                    if gen_tokens and eval_duration_ns and eval_duration_ns > 0:
                        tokens_per_sec = round(gen_tokens / (eval_duration_ns / 1e9), 2)
                    elif gen_tokens and latency_ms > 0:
                        tokens_per_sec = round(gen_tokens / (latency_ms / 1000.0), 2)

                    model_role = (
                        "fine-tuned" if resolved_provider == "petronarm"
                        else ("base" if resolved_provider in ("karnak", "ollama") else "cloud")
                    )
                    llm_metrics = {
                        "latency_ms": latency_ms,
                        "generated_tokens": gen_tokens,
                        "tokens_per_sec": tokens_per_sec,
                        "model_role": model_role,
                    }

                    tool_history.append(ToolExecutionRecord(
                        tool_name=f"llm_inference_{resolved_provider}",
                        status="completed",
                        message=f"Received response from {resolved_provider.upper()} ({resolved_model}) in {latency_ms} ms.",
                        timestamp=datetime.now(timezone.utc).isoformat(),
                        details={"provider": resolved_provider, "model": resolved_model, **llm_metrics}
                    ))

                    return {
                        "final_response": llm_text,
                        "provider": resolved_provider,
                        "model": resolved_model,
                        "response_source": "llm",
                        "llm_invoked": True,
                        "llm_call_count": int(state.get("llm_call_count", 0)) + 1,
                        "llm_metrics": llm_metrics,
                        "tool_execution_history": tool_history
                    }
            except Exception as e:
                err_msg = f"[LLM Provider Error ({provider.upper()})]: {str(e)}"
                tool_history = list(state.get("tool_execution_history", []))
                tool_history.append(ToolExecutionRecord(
                    tool_name=f"llm_inference_{provider}",
                    status="failed",
                    message=err_msg,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    details={"error": str(e), "provider": provider, "model": model}
                ))
                return {
                    "final_response": f"Failed to generate response using requested provider '{provider}': {str(e)}",
                    "provider": provider,
                    "model": model,
                    "response_source": "deterministic",
                    "llm_invoked": True,
                    "llm_call_count": int(state.get("llm_call_count", 0)) + 1,
                    "errors": list(state.get("errors", [])) + [err_msg],
                    "tool_execution_history": tool_history
                }

        # Deterministic Rules Engine Fallback / Default
        if intent == "casual":
            summary = "Hello! I am the PetroNarm AI Engineering Copilot. Ask me about produced-water concepts or specify a sample ID (e.g., PW-001) to run an analysis."
        elif intent in ("domain_knowledge", "general_knowledge"):
            summary = (
                "Domain Knowledge Mode (Deterministic Engine): Select an LLM provider (Groq, OpenRouter, Karnak 6B, or PetroNarm 6B Pilot) "
                "for detailed conceptual explanations, or specify a sample ID (e.g., PW-001) to run engineering tools."
            )
        elif intent in ("data_query", "sample_analysis"):
            if sample:
                summary = (
                    f"Sample {sample_id} status: Quality is '{sample.quality_flag.value}'. "
                    f"pH: {sample.ph}, Oil: {sample.oil_mg_l} mg/L, TDS: {sample.tds_mg_l} mg/L, "
                    f"Turbidity: {sample.turbidity_ntu} NTU, EC: {sample.ec_ms_cm} mS/cm."
                )
            else:
                summary = f"Sample {sample_id} could not be retrieved from repository."
        elif intent == "risk_assessment" and risk:
            summary = (
                f"Risk assessment for {sample_id}: Level is '{risk.risk_level.value.upper()}' "
                f"(score: {risk.risk_score}). Identified risk types: {', '.join(risk.risk_types) or 'None'}. "
                f"Note: Risk score is generated by an operational mock heuristic (mock-v1)."
            )
        elif intent in ("shap_explanation", "shap_explainability") and shap:
            feat_strs = [f"{f.feature_name}: {f.shap_value:+.2f} ({f.direction})" for f in shap.top_features]
            summary = (
                f"SHAP feature attributions for {sample_id} (Base risk: {shap.base_risk_score}, Predicted: {shap.predicted_risk_score}): "
                f"{', '.join(feat_strs)}. Note: SHAP explains statistical feature influence in the predictive risk model; it does not establish physical causation."
            )
        elif intent in ("cost_estimation", "cost_analysis") and cost:
            b = cost.cost_breakdown
            summary = (
                f"Economic Cost Analysis for {sample_id} (Route {selected.route_id if selected else 'R-02'}): "
                f"OPEX Distribution is P10=${cost.distribution.p10}/m³, P50=${cost.distribution.p50}/m³, P90=${cost.distribution.p90}/m³. "
                f"Breakdown: Energy ${b.energy_cost}/m³, Chemicals ${b.chemical_cost}/m³, Amortized CAPEX ${b.capex_amortized}/m³. "
                f"Compared to deep-well disposal baseline (${cost.economic_comparison.baseline_disposal_cost_usd_m3}/m³), "
                f"net unit savings are ${cost.economic_comparison.net_saving_usd_m3}/m³ ({cost.economic_comparison.saving_percent}%), "
                f"yielding ${cost.economic_comparison.daily_savings_usd}/day in operational benefit."
            )
        elif selected:
            compliance_note = ""
            if selected.compliance_status == "unverified_tbd" or selected.meets_target is not True:
                compliance_note = (
                    " (Note: Target specifications include unfinalized TBD limits; final compliance cannot be certified until regulatory thresholds are finalized.)"
                )

            cost_str = ""
            if cost and hasattr(cost, 'distribution') and hasattr(cost, 'economic_comparison'):
                cost_str = (
                    f" Estimated cost: ${cost.distribution.p50}/m³, generating ${cost.economic_comparison.daily_savings_usd}/day "
                    f"in net savings compared to deep-well disposal baseline."
                )

            summary = (
                f"Recommendation for {sample_id} ({state.get('target_end_use')}): Route {selected.route_id} "
                f"({' + '.join(selected.modules)}) satisfies verified physical limits.{compliance_note}"
                f"{cost_str} Engineer approval is required prior to actuation."
            )
        else:
            summary = f"Workflow complete for sample {sample_id}. Mode: {mode}. Engineer review recommended."

        return {
            "final_response": summary,
            "provider": "default",
            "model": "deterministic-rules",
            "response_source": "deterministic",
        }

    def run(self, initial_state: AgentState, config: Optional[Dict[str, Any]] = None) -> AgentState:
        """Execute LangGraph StateGraph (preserves test suite contracts and attaches LangSmith metadata)."""
        mode = initial_state.get("execution_mode", "DEMO")
        sample_id = initial_state.get("sample_id", "PW-001")
        conv_id = initial_state.get("conversation_id", "STANDALONE")
        provider = initial_state.get("provider") or "default"
        model = initial_state.get("model") or "deterministic-rules"

        # Build tracing config with rich domain metadata
        run_config: Dict[str, Any] = {
            "run_name": f"PW-ADAPT-Copilot-Workflow-{provider}",
            "tags": [
                "pw-adapt",
                "copilot-agent",
                f"mode:{mode}",
                f"sample:{sample_id}",
                f"provider:{provider}",
                f"model:{model}",
            ],
            "metadata": {
                "execution_mode": mode,
                "sample_id": sample_id,
                "conversation_id": conv_id,
                "provider": provider,
                "model": model,
                "model_version": f"{provider}:{model}",
                "provenance": initial_state.get("provenance", {}),
                "target_end_use": initial_state.get("target_end_use", "subsurface_reinjection"),
            }
        }
        if config:
            if "tags" in config and isinstance(config["tags"], list):
                run_config["tags"] = list(set(run_config["tags"] + config["tags"]))
            if "metadata" in config and isinstance(config["metadata"], dict):
                run_config["metadata"].update(config["metadata"])
            for k, v in config.items():
                if k not in ("tags", "metadata"):
                    run_config[k] = v

        return self.graph.invoke(initial_state, config=run_config)

    def chat(self, request: AgentChatRequest) -> AgentChatResponse:
        """Interactive multi-turn AI Engineering Copilot engine with session persistence."""
        conv_id = request.conversation_id or f"CONV-{uuid.uuid4().hex[:8].upper()}"
        session = self.conversation_repo.get_by_id(conv_id)
        if not session:
            session = ConversationSession(
                conversation_id=conv_id,
                user_id=request.user_id,
                active_sample_id=request.sample_id or "PW-001",
                target_end_use=request.target_end_use or "subsurface_reinjection",
                metadata=request.dashboard_context or {}
            )

        active_sample_id = request.sample_id or session.active_sample_id or "PW-001"
        target_end_use = request.target_end_use or session.target_end_use or "subsurface_reinjection"
        mode = request.execution_mode or "DEMO"

        session.active_sample_id = active_sample_id
        session.target_end_use = target_end_use
        session.messages.append(ConversationMessage(role="user", content=request.message))

        # Resolve provider and model
        try:
            norm_provider = normalize_provider(request.provider)
        except Exception:
            norm_provider = None

        provider = norm_provider or "default"
        if provider in DEFAULT_MODELS:
            model = (request.model.strip() if request.model and request.model.strip() else DEFAULT_MODELS[provider])
        else:
            model = "deterministic-rules"

        run_id = f"RUN-{uuid.uuid4().hex[:12].upper()}"
        copilot_mode = (request.copilot_mode or "agent").strip().lower()

        # Direct LLM Mode: bypasses LangGraph planning, intent classification, and all engineering tools
        if copilot_mode == "direct_llm":
            skipped = list(APPROVED_TOOLS)
            if provider == "default":
                reply = (
                    "Direct LLM Mode requires a real LLM provider (Karnak 6B, PetroNarm 6B Pilot, Groq, or OpenRouter). "
                    "Deterministic Rules Engine cannot run in Direct LLM Mode."
                )
                session.messages.append(ConversationMessage(role="assistant", content=reply, tool_events=[]))
                self.conversation_repo.save(session)
                return AgentChatResponse(
                    conversation_id=conv_id,
                    reply=reply,
                    intent="direct_llm",
                    confidence=1.0,
                    needs_tools=False,
                    selected_tools=[],
                    skipped_tools=skipped,
                    copilot_mode="direct_llm",
                    response_source="deterministic",
                    sample_id="",
                    target_end_use=target_end_use,
                    execution_mode=mode,
                    provider="default",
                    model="deterministic-rules",
                    llm_call_count=0,
                    llm_metrics={},
                    run_id=run_id,
                    approval_required=False,
                    warnings=[],
                    provenance={"is_synthetic": False, "unverified_model_output": True, "copilot_mode": "direct_llm"},
                )

            direct_system_prompt = (
                "You are PetroNarm AI, an engineering copilot specialized in produced-water analysis and treatment. "
                "Respond in the user's language, using natural Egyptian Arabic when requested. "
                "Preserve engineering terminology, numerical values, units, module identifiers, and warnings. "
                "Ground your answers in the supplied engineering context. "
                "Do not invent measurements, model outputs, treatment recommendations, or experimental results. "
                "Clearly communicate uncertainty and missing information."
            )
            messages = [SystemMessage(content=direct_system_prompt)]
            for h in session.messages[-6:-1]:
                if h.role == "user":
                    messages.append(HumanMessage(content=h.content))
                elif h.role == "assistant":
                    messages.append(AIMessage(content=h.content))
            messages.append(HumanMessage(content=request.message))

            try:
                llm, resolved_provider, resolved_model = get_llm(provider, model)
                t0 = time.perf_counter()
                llm_res = llm.invoke(messages)
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                reply = llm_res.content if hasattr(llm_res, "content") else str(llm_res)

                resp_meta = getattr(llm_res, "response_metadata", {}) or {}
                usage_meta = getattr(llm_res, "usage_metadata", {}) or {}
                gen_tokens = resp_meta.get("eval_count") or usage_meta.get("output_tokens")
                eval_duration_ns = resp_meta.get("eval_duration")
                tokens_per_sec = None
                if gen_tokens and eval_duration_ns and eval_duration_ns > 0:
                    tokens_per_sec = round(gen_tokens / (eval_duration_ns / 1e9), 2)
                elif gen_tokens and latency_ms > 0:
                    tokens_per_sec = round(gen_tokens / (latency_ms / 1000.0), 2)

                model_role = (
                    "fine-tuned" if resolved_provider == "petronarm"
                    else ("base" if resolved_provider in ("karnak", "ollama") else "cloud")
                )
                llm_metrics = {
                    "latency_ms": latency_ms,
                    "generated_tokens": gen_tokens,
                    "tokens_per_sec": tokens_per_sec,
                    "model_role": model_role,
                }
                te = ToolEventSchema(
                    tool_name=f"llm_inference_{resolved_provider}",
                    status="completed",
                    message=f"Direct LLM response from {resolved_provider.upper()} ({resolved_model}) in {latency_ms} ms.",
                    details={"provider": resolved_provider, "model": resolved_model, **llm_metrics},
                )
                session.messages.append(ConversationMessage(role="assistant", content=reply, tool_events=[te.model_dump()]))
                self.conversation_repo.save(session)
                return AgentChatResponse(
                    conversation_id=conv_id,
                    reply=reply,
                    intent="direct_llm",
                    confidence=1.0,
                    needs_tools=False,
                    selected_tools=[],
                    skipped_tools=skipped,
                    copilot_mode="direct_llm",
                    response_source="llm",
                    sample_id="",
                    target_end_use=target_end_use,
                    execution_mode=mode,
                    provider=resolved_provider,
                    model=resolved_model,
                    llm_call_count=1,
                    llm_metrics=llm_metrics,
                    run_id=run_id,
                    tool_events=[te],
                    approval_required=False,
                    details={"llm_metrics": llm_metrics, "unverified_model_output": True},
                    warnings=[],
                    provenance={"is_synthetic": False, "unverified_model_output": True, "copilot_mode": "direct_llm"},
                )
            except Exception as e:
                err_reply = f"Failed to generate Direct LLM response using '{provider}': {str(e)}"
                session.messages.append(ConversationMessage(role="assistant", content=err_reply, tool_events=[]))
                self.conversation_repo.save(session)
                return AgentChatResponse(
                    conversation_id=conv_id,
                    reply=err_reply,
                    intent="direct_llm",
                    confidence=1.0,
                    needs_tools=False,
                    selected_tools=[],
                    skipped_tools=skipped,
                    copilot_mode="direct_llm",
                    response_source="deterministic",
                    sample_id="",
                    target_end_use=target_end_use,
                    execution_mode=mode,
                    provider=provider,
                    model=model,
                    llm_call_count=0,
                    llm_metrics={},
                    run_id=run_id,
                    approval_required=False,
                    warnings=[err_reply],
                    provenance={"is_synthetic": False, "unverified_model_output": True, "copilot_mode": "direct_llm"},
                )

        # Run LangGraph pipeline with conversational state
        initial_state: AgentState = {
            "conversation_id": conv_id,
            "user_id": request.user_id,
            "user_query": request.message,
            "sample_id": active_sample_id,
            "allow_context_sample_fallback": False,
            "target_end_use": target_end_use,
            "execution_mode": mode,
            "requested_provider": request.provider or "default",
            "provider": provider,
            "model": model,
            "run_id": run_id,
            "llm_invoked": False,
            "llm_call_count": 0,
            "conversation_history": [{"role": m.role, "content": m.content} for m in session.messages],
            "active_dashboard_context": request.dashboard_context or {},
            "warnings": [],
            "errors": [],
            "provenance": {"is_synthetic": (mode == "DEMO"), "adapters_used": [], "execution_mode": mode},
            "tool_execution_history": [],
            "evidence_sources": [],
            "missing_measurements": [],
            "uncertainty_notes": []
        }

        chat_config = {
            "run_name": f"PW-ADAPT-Agent-Chat-{provider}",
            "tags": [
                "pw-adapt",
                "copilot-agent",
                f"mode:{mode}",
                f"sample:{active_sample_id}",
                f"conv:{conv_id}",
                f"provider:{provider}",
                f"model:{model}",
            ],
            "metadata": {
                "execution_mode": mode,
                "sample_id": active_sample_id,
                "conversation_id": conv_id,
                "provider": provider,
                "model": model,
                "run_id": run_id,
                "model_version": f"{provider}:{model}",
                "provenance": {"is_synthetic": (mode == "DEMO"), "adapters_used": [], "execution_mode": mode},
                "target_end_use": target_end_use,
                "user_id": request.user_id or "engineer_operator",
            }
        }

        result = self.run(initial_state, config=chat_config)

        tool_events = [
            ToolEventSchema(
                tool_name=t["tool_name"],
                status=t["status"],
                message=t["message"],
                timestamp=t["timestamp"],
                details=t["details"]
            )
            for t in result.get("tool_execution_history", [])
        ]

        reply = result.get("final_response", "Engineering analysis completed.")

        session.messages.append(ConversationMessage(
            role="assistant",
            content=reply,
            tool_events=[e.model_dump() for e in tool_events]
        ))
        self.conversation_repo.save(session)

        details = {}
        if result.get("sample"):
            details["sample"] = result["sample"].model_dump()
        if result.get("risk_result"):
            details["risk"] = result["risk_result"].model_dump()
        if result.get("selected_route"):
            details["recommended_route"] = result["selected_route"].model_dump()
        if result.get("cost_result"):
            details["cost"] = result["cost_result"].model_dump()
        if result.get("shap_result"):
            details["explainability"] = result["shap_result"].model_dump()
        if result.get("downloadable_report"):
            details["downloadable_report"] = result["downloadable_report"]
        if result.get("llm_metrics"):
            details["llm_metrics"] = result["llm_metrics"]
        details["routing_plan"] = {
            "intent": result.get("intent", "clarification"),
            "confidence": result.get("planner_confidence", 0.0),
            "needs_tools": result.get("needs_tools", False),
            "selected_tools": result.get("required_tools", []),
            "skipped_tools": result.get("skipped_tools", []),
            "requested_provider": request.provider or "default",
            "resolved_provider": result.get("provider", provider),
            "model": result.get("model", model),
            "llm_call_count": result.get("llm_call_count", 0),
        }

        routing_logger.info(
            "AgentChatComplete | conv_id=%s intent=%s confidence=%.2f needs_tools=%s selected_tools=%s skipped_tools=%s requested_provider=%s resolved_provider=%s model=%s llm_call_count=%d",
            conv_id,
            result.get("intent"),
            float(result.get("planner_confidence", 0.0)),
            result.get("needs_tools", False),
            result.get("required_tools", []),
            result.get("skipped_tools", []),
            request.provider or "default",
            result.get("provider", provider),
            result.get("model", model),
            int(result.get("llm_call_count", 0)),
        )

        resp_source = result.get("response_source") or ("llm" if int(result.get("llm_call_count", 0)) > 0 else "deterministic")

        return AgentChatResponse(
            conversation_id=conv_id,
            reply=reply,
            intent=result.get("intent", "clarification"),
            confidence=float(result.get("planner_confidence", 0.0)),
            needs_tools=bool(result.get("needs_tools", False)),
            selected_tools=list(result.get("required_tools", [])),
            skipped_tools=list(result.get("skipped_tools", [])),
            copilot_mode="agent",
            response_source=resp_source,
            sample_id=result.get("sample_id") or "",
            target_end_use=target_end_use,
            execution_mode=mode,
            provider=result.get("provider", provider),
            model=result.get("model", model),
            llm_call_count=int(result.get("llm_call_count", 0)),
            llm_metrics=result.get("llm_metrics", {}),
            run_id=result.get("run_id", run_id),
            tool_events=tool_events,
            evidence_sources=result.get("evidence_sources", []),
            missing_measurements=result.get("missing_measurements", []),
            uncertainty_notes=result.get("uncertainty_notes", []),
            approval_required=result.get("approval_required", True),
            decision_record_id=result.get("decision_record_id"),
            downloadable_report=result.get("downloadable_report"),
            details=details,
            warnings=result.get("warnings", []),
            provenance=result.get("provenance", {"is_synthetic": (mode == "DEMO"), "execution_mode": mode})
        )
