"""Gemini client wrapper for Vertex AI with strict schema validation and safe fallback."""

import logging
from typing import Any, Literal, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.config import Settings
from app.models import LanguageCode, UrgencyLevel

logger = logging.getLogger(__name__)
SchemaT = TypeVar("SchemaT", bound=BaseModel)


class TriageItemsSchema(BaseModel):
    """Structured relief item quantities extracted from a request."""

    water: int = Field(default=0, ge=0, le=1000)
    food: int = Field(default=0, ge=0, le=1000)
    medical: int = Field(default=0, ge=0, le=1000)
    blankets: int = Field(default=0, ge=0, le=1000)


class TriageAIOutput(BaseModel):
    """Validated JSON schema returned by Gemini for request triage."""

    language: LanguageCode = "en"
    node: str = Field(min_length=1, max_length=64)
    items: TriageItemsSchema = Field(default_factory=TriageItemsSchema)
    people: int = Field(default=20, ge=1, le=5000)
    vulnerable: bool = False
    urgency: UrgencyLevel = "medium"
    duplicate_of: str | None = Field(default=None, max_length=64)


class PlannerAIOutput(BaseModel):
    """Validated JSON schema returned by Gemini for plan trade-off explanation."""

    explanation: str = Field(min_length=10, max_length=900)


class CommunicatorAIOutput(BaseModel):
    """Validated JSON schema returned by Gemini for driver and requester messages."""

    driver_message: str = Field(min_length=10, max_length=400)
    requester_message: str = Field(min_length=10, max_length=400)


def sanitize_ai_text(text: str) -> str:
    """Remove disallowed UI punctuation such as em dashes from generated text."""
    return text.replace("\u2014", ", ").replace("\u2013", "-").strip()


class GeminiService:
    """Thin wrapper around google-genai configured for Vertex AI."""

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        """Initialize Gemini wrapper with runtime settings and optional test client."""
        self.settings = settings
        self._client = client

    def is_configured(self) -> bool:
        """Return True when a mocked client, Vertex AI project, or API key is available."""
        if self._client is not None:
            return True
        if self.settings.use_vertex_ai and self.settings.google_cloud_project:
            return True
        return bool(self.settings.gemini_api_key)

    def _get_client(self) -> Any | None:
        """Lazily build the google-genai client (Vertex AI primary, API key fallback)."""
        if self._client is not None:
            return self._client
        if not self.is_configured():
            return None
        try:
            if self.settings.use_vertex_ai and self.settings.google_cloud_project:
                self._client = genai.Client(
                    vertexai=True,
                    project=self.settings.google_cloud_project,
                    location=self.settings.google_cloud_location,
                )
            else:
                self._client = genai.Client(api_key=self.settings.gemini_api_key)
            return self._client
        except Exception as exc:
            logger.warning("Gemini client init failed (%s); falling back.", type(exc).__name__)
            return None

    def generate_structured(
        self,
        model: str,
        system_prompt: str,
        user_payload: str,
        schema: type[SchemaT],
        task_label: Literal["triage", "planner", "communicator"],
    ) -> SchemaT | None:
        """Run one Gemini call with JSON schema output and strict Pydantic validation."""
        client = self._get_client()
        if client is None:
            return None
        try:
            response = client.models.generate_content(
                model=model,
                contents=user_payload,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.1,
                    max_output_tokens=512,
                ),
            )
            raw_text = getattr(response, "text", None)
            if not raw_text:
                return None
            return schema.model_validate_json(raw_text)
        except Exception as exc:
            # Never log raw user text or personal details
            logger.warning(
                "Gemini %s call failed (%s); using deterministic fallback.",
                task_label,
                type(exc).__name__,
            )
            return None
