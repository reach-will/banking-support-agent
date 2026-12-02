# Ported from tau2-bench (https://github.com/sierra-research/tau2-bench),
# commit eb922f20204e3ed2e639699c87c6844f294d48e2, file src/tau2/environment/toolkit.py.
# Copyright (c) Sierra Research, MIT licence: see data/tau2_banking/LICENSE.
# Changes: kept only the decorators, ToolType, the metaclass and the ToolKitBase
# methods the banking tools use. Dropped get_tools/as_tool (pydantic Tool schemas),
# DB hashing and statistics; this project builds its own tool schemas.

from enum import Enum
from typing import Any, Callable, Dict, Optional

TOOL_ATTR = "__tool__"
TOOL_TYPE_ATTR = "__tool_type__"
MUTATES_STATE_ATTR = "__mutates_state__"
DISCOVERABLE_ATTR = "__discoverable__"


class ToolKitType(type):
    """Metaclass that collects decorated tool methods, including inherited ones."""

    def __init__(cls, name, bases, attrs):
        func_tools = {}
        for attr_name, method in attrs.items():
            if isinstance(method, property):
                method = method.fget
            if hasattr(method, TOOL_ATTR):
                func_tools[attr_name] = method

        @property
        def _func_tools(self) -> Dict[str, Callable]:
            all_func_tools = func_tools.copy()
            try:
                all_func_tools.update(super(cls, self)._func_tools)
            except AttributeError:
                pass
            return all_func_tools

        cls._func_tools = _func_tools


class ToolType(str, Enum):
    READ = "read"
    WRITE = "write"
    THINK = "think"
    GENERIC = "generic"


def is_tool(tool_type: ToolType = ToolType.READ, mutates_state: Optional[bool] = None):
    """Mark a method as a tool. mutates_state defaults to tool_type == WRITE."""
    if mutates_state is None:
        mutates_state = tool_type == ToolType.WRITE

    def decorator(func):
        setattr(func, TOOL_ATTR, True)
        setattr(func, TOOL_TYPE_ATTR, tool_type)
        setattr(func, MUTATES_STATE_ATTR, mutates_state)
        return func

    return decorator


def is_discoverable_tool(
    tool_type: ToolType = ToolType.READ, mutates_state: Optional[bool] = None
):
    """Mark a method as a hidden tool, unlocked through the knowledge base."""
    if mutates_state is None:
        mutates_state = tool_type == ToolType.WRITE

    def decorator(func):
        setattr(func, TOOL_ATTR, True)
        setattr(func, TOOL_TYPE_ATTR, tool_type)
        setattr(func, MUTATES_STATE_ATTR, mutates_state)
        setattr(func, DISCOVERABLE_ATTR, True)
        return func

    return decorator


class ToolKitBase(metaclass=ToolKitType):
    def __init__(self, db: Any = None):
        self.db = db

    @property
    def tools(self) -> Dict[str, Callable]:
        return {name: getattr(self, name) for name in self._func_tools.keys()}

    def has_tool(self, tool_name: str) -> bool:
        return tool_name in self.tools

    def is_discoverable(self, tool_name: str) -> bool:
        if tool_name not in self.tools:
            return False
        return getattr(self.tools[tool_name], DISCOVERABLE_ATTR, False)

    def get_discoverable_tools(self) -> Dict[str, Callable]:
        return {
            name: tool
            for name, tool in self.tools.items()
            if getattr(tool, DISCOVERABLE_ATTR, False)
        }

    def has_discoverable_tool(self, tool_name: str) -> bool:
        return tool_name in self.get_discoverable_tools()

    def tool_type(self, tool_name: str) -> ToolType:
        return getattr(self.tools[tool_name], TOOL_TYPE_ATTR)

    def tool_mutates_state(self, tool_name: str) -> bool:
        return getattr(self.tools[tool_name], MUTATES_STATE_ATTR, True)
