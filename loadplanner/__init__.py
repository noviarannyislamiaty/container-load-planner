"""3D container load planner: extreme-point packing with load rules for boxed freight."""

from .models import Box, ContainerType, ItemSpec, Placement, CONTAINER_TYPES
from .planner import PlanParams, plan_load
from .validate import validate_plan

__all__ = [
    "Box",
    "ContainerType",
    "ItemSpec",
    "Placement",
    "CONTAINER_TYPES",
    "PlanParams",
    "plan_load",
    "validate_plan",
]
__version__ = "1.0.0"
