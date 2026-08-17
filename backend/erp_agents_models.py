"""Pydantic request models for the ERP agent endpoints."""
from typing import Literal, Optional

from pydantic import BaseModel


class ErpAgentIn(BaseModel):
    prompt: str
    resource: Optional[str] = None
    field_values: Optional[dict] = None     # Wizard-collected structured values
    force_run: Optional[bool] = False        # Skip needs_input check (LLM-only fallback)


class OracleDefaultsIn(BaseModel):
    procurement_bu: Optional[str] = ""
    legal_employer: Optional[str] = ""
    ledger_name: Optional[str] = ""
    default_currency: Optional[str] = "USD"
    default_country: Optional[str] = "US"
    business_unit: Optional[str] = ""


class DataAccessRowIn(BaseModel):
    business_unit: Optional[str] = ""
    ledger: Optional[str] = ""
    inventory_org: Optional[str] = ""
    subinventory: Optional[str] = ""
    asset_book: Optional[str] = ""


class UserOracleProfileIn(BaseModel):
    oracle_username: Optional[str] = ""
    oracle_password: Optional[str] = ""
    oracle_base_url: Optional[str] = ""
    procurement_bu: Optional[str] = ""
    business_unit: Optional[str] = ""
    legal_employer: Optional[str] = ""
    ledger_name: Optional[str] = ""
    default_currency: Optional[str] = "USD"
    default_country: Optional[str] = "US"
    data_access: Optional[list[DataAccessRowIn]] = None  # None ⇒ leave stored rows untouched


class TestConnectionIn(BaseModel):
    """Optional overrides for the live connection test. Any blank field falls back
    to the user's saved Oracle profile (and finally to the server-wide env)."""
    oracle_base_url: Optional[str] = ""
    oracle_username: Optional[str] = ""
    oracle_password: Optional[str] = ""


class TenantAgentConfigIn(BaseModel):
    """Body for upserting a tenant-level agent override (or creating a custom agent).

    For baked-in agents, blank fields mean "keep the baked-in default". For custom
    agents, ``method``/``oracle_path``/``display_name`` are required.
    """
    method: Optional[Literal["GET", "POST"]] = None
    oracle_path: Optional[str] = ""
    display_name: Optional[str] = ""
    required_hint: Optional[str] = ""
    category: Optional[str] = ""
    hint: Optional[str] = ""        # Prompt placeholder shown in the agent run modal
    enabled: Optional[bool] = True


class CustomAgentIn(TenantAgentConfigIn):
    """Body for creating a brand-new tenant-scoped custom agent."""
    agent_key: str
    method: Literal["GET", "POST"]
    oracle_path: str
    display_name: str


class UserAgentOverrideIn(BaseModel):
    enabled: bool



class UserMenusIn(BaseModel):
    menus: list[str]


class UserRoleIn(BaseModel):
    role: Literal["product_admin", "admin", "maker", "checker", "user"]


class UserPasswordIn(BaseModel):
    password: str


class InviteUserIn(BaseModel):
    email: str
    name: str
    password: str
    role: Literal["product_admin", "admin", "maker", "checker", "user"] = "user"
    company: Optional[str] = ""


class LlmChoiceIn(BaseModel):
    provider: Literal["anthropic", "openai", "google", "watsonx"]
    id: str


class LlmProductSettingsIn(BaseModel):
    parse:    Optional[LlmChoiceIn] = None
    suggest:  Optional[LlmChoiceIn] = None
    insights: Optional[LlmChoiceIn] = None
    whitelist: Optional[list[str]] = None  # ["anthropic/claude-sonnet-4-5-20250929", ...] — empty/None ⇒ everything allowed


class LlmTenantSettingsIn(BaseModel):
    parse:    Optional[LlmChoiceIn] = None
    suggest:  Optional[LlmChoiceIn] = None
    insights: Optional[LlmChoiceIn] = None
    byok_provider: Optional[Literal["anthropic", "openai", "google", "watsonx", ""]] = ""
    byok_api_key:  Optional[str] = ""    # Fernet-encrypted at rest
    byok_project_id: Optional[str] = None  # IBM watsonx project id (BYOK watsonx only)


class WatsonxConfigIn(BaseModel):
    api_key: Optional[str] = ""       # blank ⇒ keep existing
    project_id: Optional[str] = None
    url: Optional[str] = None


class QwenConfigIn(BaseModel):
    api_key: Optional[str] = ""       # blank ⇒ keep existing
    base_url: Optional[str] = None
    model: Optional[str] = None


class ScheduleIn(BaseModel):
    saved_query_id: str
    cadence: Literal["daily", "weekly", "monthly"]
    day_of_week: Optional[int] = 0    # 0=Mon..6=Sun, used for weekly
    day_of_month: Optional[int] = 1   # 1..28, used for monthly
    hour_utc: int = 8                 # 0..23
    enabled: Optional[bool] = True

