from fastapi import APIRouter
from app.api.v1.health import router as health_router
from app.api.v1.samples import router as samples_router
from app.api.v1.risk import router as risk_router
from app.api.v1.modules import router as modules_router
from app.api.v1.routes import router as routes_router
from app.api.v1.cost import router as cost_router
from app.api.v1.explain import router as explain_router
from app.api.v1.agent import router as agent_router
from app.api.v1.approvals import router as approvals_router
from app.api.v1.hardware import router as hardware_router

api_v1_router = APIRouter(prefix="/api/v1")

api_v1_router.include_router(health_router)
api_v1_router.include_router(samples_router)
api_v1_router.include_router(risk_router)
api_v1_router.include_router(modules_router)
api_v1_router.include_router(routes_router)
api_v1_router.include_router(cost_router)
api_v1_router.include_router(explain_router)
api_v1_router.include_router(agent_router)
api_v1_router.include_router(approvals_router)
api_v1_router.include_router(hardware_router)
