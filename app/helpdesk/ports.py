from typing import Protocol


class Gateway(Protocol):
    def generate(self, capability: str, task: str, content: str) -> str:
        """Generate a completion for a logical capability."""
