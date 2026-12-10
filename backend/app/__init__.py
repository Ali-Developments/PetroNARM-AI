"""PW-ADAPT — AI-assisted Produced Water treatment decision system."""

import inspect
import starlette.applications
import starlette.routing

# Compatibility shim for Starlette 1.7.0+ with FastAPI APIRouter & applications
if not hasattr(starlette.applications.Starlette, "max_body_size"):
    starlette.applications.Starlette.max_body_size = None

_orig_router_init = starlette.routing.Router.__init__
if "on_startup" not in inspect.signature(_orig_router_init).parameters:
    def _patched_router_init(self, *args, **kwargs):
        kwargs.pop("on_startup", None)
        kwargs.pop("on_shutdown", None)
        _orig_router_init(self, *args, **kwargs)
        if not hasattr(self, "on_startup"):
            self.on_startup = []
        if not hasattr(self, "on_shutdown"):
            self.on_shutdown = []

    starlette.routing.Router.__init__ = _patched_router_init
