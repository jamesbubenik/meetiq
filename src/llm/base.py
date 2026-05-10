"""Abstract base class for LLM clients."""

from abc import ABC, abstractmethod


class BaseLLM(ABC):
    """Abstract base class defining the interface for LLM clients."""

    @abstractmethod
    def complete(self, prompt: str, system_prompt: str = "") -> str:
        """
        Send a prompt to the LLM and return the text completion.

        Args:
            prompt: The user-facing prompt text.
            system_prompt: Optional system/instruction prompt.

        Returns:
            The model's text response.

        Raises:
            Exception: If the LLM call fails.
        """
        ...
