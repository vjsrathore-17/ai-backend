from abc import ABC, abstractmethod
from typing import Any, ClassVar

from app.llm.types import ToolSpec


class Tool(ABC):
    """A capability the model can call. Subclass it and register it to add a tool."""

    name: ClassVar[str]
    description: ClassVar[str]
    input_schema: ClassVar[dict[str, Any]]

    @abstractmethod
    def run(self, **kwargs: Any) -> str:
        """Do the work. The returned text is sent back to the model."""

    def spec(self) -> ToolSpec:
        return ToolSpec(name=self.name, description=self.description, input_schema=self.input_schema)
