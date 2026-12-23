import re
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

Status = Literal["Applicable", "Conditional", "Not established"]


class CompanyProfile(BaseModel):
    """Money is in crore rupees. None always means 'not provided', never zero."""
    model_config = ConfigDict(extra="ignore")
    name: Optional[str] = None
    company_type: Optional[Literal["private", "public", "opc", "section8"]] = None
    industry: Optional[str] = None
    turnover_cr: Optional[float] = Field(None, ge=0)
    paid_up_capital_cr: Optional[float] = Field(None, ge=0)
    net_worth_cr: Optional[float] = None
    net_profit_cr: Optional[float] = None
    borrowings_cr: Optional[float] = Field(None, ge=0)
    deposits_cr: Optional[float] = Field(None, ge=0)
    employees: Optional[int] = Field(None, ge=0)
    workers: Optional[int] = Field(None, ge=0)
    is_listed: Optional[bool] = None
    is_subsidiary: Optional[bool] = None
    is_holding: Optional[bool] = None
    parent_is_public: Optional[bool] = None
    uses_power: Optional[bool] = None
    has_foreign_investment: Optional[bool] = None
    has_msme_dues_over_45_days: Optional[bool] = None


class Condition(BaseModel):
    field: str
    op: Literal[">=", ">", "<=", "<", "==", "!=", "in"]
    value: Any

    @field_validator("value")
    @classmethod
    def tidy(cls, v):
        """Models sometimes send "500" or "true" as text."""
        if isinstance(v, list):
            return [cls.tidy(x) for x in v]
        if isinstance(v, str):
            v = v.strip().lower()
            if v in ("true", "false"):
                return v == "true"
            try:
                return float(v.replace(",", ""))
            except ValueError:
                return v
        return v


class Extraction(BaseModel):
    """One legal requirement as read from one source. The model proposes it; code checks it."""
    source_id: str
    act: str
    section: str
    rule: Optional[str] = None
    title: str
    obligation: str
    quotes: list[str]
    # Any one inner list being fully true makes the requirement apply. None means the model found no usable test.
    conditions: Optional[list[list[Condition]]] = None
    effective_date: Optional[str] = None
    instrument_status: Literal["in_force", "bill", "draft", "repealed"] = "in_force"
    external_condition: Optional[str] = None
    category: str = "company_law"
    interpretation_note: Optional[str] = None
    derives: Optional[Literal["is_small_company"]] = None

    @field_validator("section")
    @classmethod
    def bare_section(cls, v: str) -> str:
        return re.sub(r"^\s*(sections?|sec\.?|s\.)\s*(?=\d)", "", v, flags=re.I).strip()


class ResearchRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    profile: CompanyProfile = Field(default_factory=CompanyProfile)
