from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from adjudicator.contracts.enums import ProvenanceMode


class ConfigError(RuntimeError):
    pass


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_profile: Literal["live", "test"] = "live"
    course_llm_base_url: str = "https://api.portkey.ai/v1"
    course_llm_api_key: SecretStr = SecretStr("")
    course_llm_model: str = "@30875-fall26-openai/gpt-5-nano"
    # D-043: GPT-5 hidden reasoning used the whole output cap in about half the live calls (F-013).
    course_llm_reasoning_effort: Literal["minimal", "low", "medium", "high"] | None = "low"
    sqlite_path: Path = Path("var/adjudicator.sqlite3")
    upload_root: Path = Path("var/uploads")
    policy_manifest_path: Path = Path("configs/policy_manifest.json")
    weather_mode: ProvenanceMode = ProvenanceMode.LIVE
    max_replans: int = Field(2, ge=0)
    max_tool_attempts: int = Field(8, ge=1)
    max_active_seconds: int = Field(120, ge=1)
    max_tokens: int = Field(60000, ge=1)  # Per claim incl. follow-ups; live runs used 12-33k, a follow-up can need ~20k more
    upload_max_mb: int = Field(10, ge=1)

    @property
    def upload_max_bytes(self) -> int:
        return self.upload_max_mb * 1024 * 1024

    def require_live_model(self) -> None:
        """Fail live startup with variable names only; values are never echoed."""
        if self.app_profile != "live":
            return
        missing = [
            name
            for name, value in (
                ("COURSE_LLM_BASE_URL", self.course_llm_base_url),
                ("COURSE_LLM_API_KEY", self.course_llm_api_key.get_secret_value()),
                ("COURSE_LLM_MODEL", self.course_llm_model),
            )
            if not value.strip()
        ]
        if missing:
            raise ConfigError(f"Missing required live configuration: {', '.join(missing)}. Copy .env.example to .env and fill them in.")
