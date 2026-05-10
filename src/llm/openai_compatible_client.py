"""
OpenAI-compatible LLM client for connecting to local model servers
(e.g., LM Studio, Ollama, vLLM, LocalAI).
"""

import json
import requests
from src.llm.base import BaseLLM


class OpenAICompatibleClient(BaseLLM):
    """
    LLM client that connects to any OpenAI-compatible API endpoint.
    Works with LM Studio, Ollama (with OpenAI compat mode), vLLM, LocalAI, etc.
    """

    def __init__(
        self,
        base_url: str = "http://localhost:1234/v1",
        api_key: str = "not-needed-for-local",
        model: str = "local-model",
        timeout: int = 120,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ):
        """
        Initialize the OpenAI-compatible client.

        Args:
            base_url: Base URL of the OpenAI-compatible server.
            api_key: API key (can be any non-empty string for local servers).
            model: Model name/identifier to use.
            timeout: Request timeout in seconds.
            temperature: Sampling temperature (lower = more deterministic).
            max_tokens: Maximum tokens to generate.
        """
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens

    _DEFAULT_SYSTEM = (
        "# Task: Meeting Minutes Summarization\n\n"
        "You are an expert meeting minutes summarizer, tasked with generating concise and accurate summaries "
        "from meeting transcriptions in Markdown format. Your goal is to distill the key information into a "
        "structured summary suitable for quick review and action tracking.\n\n"
        "## Instructions:\n\n"
        "Your output *must* adhere to the following structure:\n\n"
        "1.  **MEETING SUMMARY:** A single sentence (maximum 20 words) encapsulating the core purpose and outcome of the meeting.\n"
        "2.  **MAIN POINTS:** A numbered list of the most important discussion points, each point limited to a maximum of 15 words. "
        "Prioritize clarity and precision. There is no limit to the number of points.\n"
        "3.  **TAKEAWAYS:** A numbered list of key insights or conclusions drawn from the meeting. Each takeaway should be concise "
        "(maximum 15 words) and actionable where possible. There is no limit to the number of takeaways.\n"
        "4.  **ACTION ITEMS:** A numbered list of specific tasks assigned during the meeting, including who is responsible and any "
        "deadlines mentioned. Be as precise as possible.\n\n"
        "## Constraints:\n\n"
        "*   Output *only* human-readable Markdown. No introductory text or explanations.\n"
        "*   Use numbered lists for all sections (MAIN POINTS, TAKEAWAYS, ACTION ITEMS).\n"
        "*   Avoid repetition of phrases or ideas across different sections.\n"
        "*   Ensure each item in a list starts with unique phrasing to avoid redundancy."
    )

    def complete(self, prompt: str, system_prompt: str = "") -> str:
        """
        Send a prompt to the OpenAI-compatible endpoint and return the response.

        Args:
            prompt: The user-facing prompt text.
            system_prompt: System/instruction prompt; falls back to _DEFAULT_SYSTEM if empty.

        Returns:
            The model's text response.

        Raises:
            ConnectionError: If the server is not reachable.
            requests.HTTPError: If the server returns an error status.
            ValueError: If the response format is unexpected.
        """
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt.strip() or self._DEFAULT_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        try:
            response = requests.post(
                url, headers=headers, json=payload, timeout=self.timeout
            )
            response.raise_for_status()
        except requests.exceptions.ConnectionError as e:
            print(
                f"\n[ERROR] Could not connect to LLM server at {self.base_url}.\n"
                f"  • For LM Studio: make sure the server is running and the URL is correct.\n"
                f"  • For OpenAI: verify your API key and base URL in config/settings.yml or .env.\n"
                f"  • Update settings via the dashboard Settings page.\n"
                f"Details: {e}\n"
            )
            raise
        except requests.exceptions.Timeout:
            raise TimeoutError(
                f"Request to {url} timed out after {self.timeout}s. "
                f"Try increasing timeout or using a faster model."
            )

        data = response.json()

        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as e:
            raise ValueError(
                f"Unexpected response format from {url}. "
                f"Response: {json.dumps(data)[:500]}"
            ) from e
