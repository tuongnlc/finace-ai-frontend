from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class AgentState(TypedDict):
    """State shared by the agent and tool nodes."""

    messages: Annotated[list[dict[str, Any]], operator.add]
