from app.adapters.mock import (
    MockCostService,
    MockExplainabilityService,
    MockHardwareService,
    MockRecommendationService,
    MockRiskService,
    MockSensorService,
    MockTreatmentModuleService,
)
from app.agent.graph import AgentWorkflowEngine
from app.repositories.in_memory import (
    InMemoryApprovalRepository,
    InMemoryDecisionRepository,
    InMemorySampleRepository,
)
from app.repositories.in_memory.conversation_repo import InMemoryConversationRepository
from app.repositories.in_memory.report_repo import InMemoryReportRepository
from app.schemas.water import ExecutionMode
from app.services.approval_service import ApprovalService
from app.services.registry import ServiceRegistry
from app.services.reporting.report_generator import DynamicReportService
from app.services.validation_service import DefaultValidationService

# Global in-memory singletons for the skeleton
sample_repository = InMemorySampleRepository()
decision_repository = InMemoryDecisionRepository()
approval_repository = InMemoryApprovalRepository()
conversation_repository = InMemoryConversationRepository()
report_repository = InMemoryReportRepository()

validation_service = DefaultValidationService()
risk_service = MockRiskService()
module_service = MockTreatmentModuleService()
recommendation_service = MockRecommendationService(module_service=module_service)
cost_service = MockCostService()
explainability_service = MockExplainabilityService()
sensor_service = MockSensorService()
hardware_service = MockHardwareService(approval_repo=approval_repository)
report_service = DynamicReportService(report_repo=report_repository)

# Central Service Registry for Ports-and-Adapters integration
service_registry = ServiceRegistry(mode=ExecutionMode.DEMO)
service_registry.register_demo_adapter("risk", risk_service)
service_registry.register_demo_adapter("module", module_service)
service_registry.register_demo_adapter("recommendation", recommendation_service)
service_registry.register_demo_adapter("cost", cost_service)
service_registry.register_demo_adapter("explainability", explainability_service)

approval_service = ApprovalService(
    approval_repo=approval_repository,
    decision_repo=decision_repository
)

agent_workflow = AgentWorkflowEngine(
    sample_repo=sample_repository,
    decision_repo=decision_repository,
    validation_service=validation_service,
    risk_service=risk_service,
    recommendation_service=recommendation_service,
    cost_service=cost_service,
    explainability_service=explainability_service,
    module_service=module_service,
    conversation_repo=conversation_repository,
    registry=service_registry,
    report_service=report_service,
)


def get_sample_repository():
    return sample_repository


def get_decision_repository():
    return decision_repository


def get_approval_repository():
    return approval_repository


def get_conversation_repository():
    return conversation_repository


def get_report_repository():
    return report_repository


def get_report_service():
    return report_service


def get_service_registry():
    return service_registry


def get_validation_service():
    return validation_service


def get_risk_service():
    return risk_service


def get_module_service():
    return module_service


def get_recommendation_service():
    return recommendation_service


def get_cost_service():
    return cost_service


def get_explainability_service():
    return explainability_service


def get_hardware_service():
    return hardware_service


def get_approval_service():
    return approval_service


def get_agent_workflow():
    return agent_workflow
