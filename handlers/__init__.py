from .start import router as start_router
from .afisha import router as afisha_router
from .plan_visit import router as plan_visit_router
from .teacher import router as teacher_router
from .survey import router as survey_router
from .fallback import router as fallback_router

__all__ = [
    "start_router",
    "afisha_router",
    "plan_visit_router",
    "teacher_router",
    "survey_router",
    "fallback_router",
]
