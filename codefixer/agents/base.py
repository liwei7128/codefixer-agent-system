from __future__ import annotations

from abc import ABC, abstractmethod

from codefixer.config import Config


class BaseAgent(ABC):
    """Abstract base class for all agents in the system."""

    def __init__(self, config: Config):
        self.config = config

    @abstractmethod
    def execute(self, *args, **kwargs):
        """Process input and return output. May use LLM or be purely deterministic."""
        ...
