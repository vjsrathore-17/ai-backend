from collections.abc import Iterable

from app.llm.types import ToolCall, ToolResult, ToolSpec
from app.tools.base import Tool


class ToolRegistry:
    """Holds the available tools and runs them by name."""

    def __init__(self, tools: Iterable[Tool] = ()):
        self._tools: dict[str, Tool] = {}
        for tool in tools:
            self.register(tool)

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def specs(self) -> list[ToolSpec]:
        return [tool.spec() for tool in self._tools.values()]

    def execute(self, call: ToolCall) -> ToolResult:
        """Run a tool call. Failures come back as error results the model can read."""
        tool = self._tools.get(call.name)
        if tool is None:
            return ToolResult(call.id, f"Unknown tool: {call.name}", is_error=True)
        try:
            return ToolResult(call.id, str(tool.run(**call.input)))
        except Exception as e:
            return ToolResult(call.id, f"{type(e).__name__}: {e}", is_error=True)
