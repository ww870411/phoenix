"""项目路由注册表。"""

from __future__ import annotations

from typing import Dict, Optional

from backend.projects.daily_report_25_26.api.router import (
    public_router as daily_report_public_router,
    router as daily_report_router,
)
from backend.projects.daily_report_spring_festval_2026.api.router import (
    public_router as spring_festival_public_router,
    router as spring_festival_router,
)
from backend.projects.monthly_data_pull.api.router import (
    public_router as monthly_data_pull_public_router,
    router as monthly_data_pull_router,
)
from backend.projects.monthly_data_show.api.router import (
    public_router as monthly_data_show_public_router,
    router as monthly_data_show_router,
)
from backend.projects.insulation_pipe_supply_2026.api.router import (
    public_router as insulation_pipe_supply_public_router,
    router as insulation_pipe_supply_router,
)
from backend.projects.page_showcase.api.router import (
    public_router as page_showcase_public_router,
    router as page_showcase_router,
)
from backend.projects.smart_heating_platform.api.router import (
    public_router as smart_heating_platform_public_router,
    router as smart_heating_platform_router,
)
from backend.projects.meeting_seating.api.router import (
    public_router as meeting_seating_public_router,
    router as meeting_seating_router,
)
from backend.projects.meeting_assistant.api.router import (
    public_router as meeting_assistant_public_router,
    router as meeting_assistant_router,
)


PROJECT_ROUTER_REGISTRY: Dict[str, Dict[str, Optional[object]]] = {
    "daily_report_25_26": {
        "router": daily_report_router,
        "public_router": daily_report_public_router,
    },
    "daily_report_spring_festval_2026": {
        "router": spring_festival_router,
        "public_router": spring_festival_public_router,
    },
    "monthly_data_pull": {
        "router": monthly_data_pull_router,
        "public_router": monthly_data_pull_public_router,
    },
    "monthly_data_show": {
        "router": monthly_data_show_router,
        "public_router": monthly_data_show_public_router,
    },
    "insulation_pipe_supply_2026": {
        "router": insulation_pipe_supply_router,
        "public_router": insulation_pipe_supply_public_router,
    },
    "page_showcase": {
        "router": page_showcase_router,
        "public_router": page_showcase_public_router,
    },
    "smart_heating_platform": {
        "router": smart_heating_platform_router,
        "public_router": smart_heating_platform_public_router,
    },
    "meeting_seating": {
        "router": meeting_seating_router,
        "public_router": meeting_seating_public_router,
    },
    "meeting_assistant": {
        "router": meeting_assistant_router,
        "public_router": meeting_assistant_public_router,
    },
}
