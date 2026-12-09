from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    name: str = ""
    password: str = Field(min_length=8)
    role: str = "member"
    monthly_budget_usd: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class UserUpdate(BaseModel):
    name: str | None = None
    role: str | None = None
    monthly_budget_usd: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    language: str | None = None
    password: str | None = Field(default=None, min_length=8)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str
    role: str
    monthly_budget_usd: float
    language: str


class LoginIn(BaseModel):
    email: str
    password: str


class TestResult(BaseModel):
    ok: bool
    message: str
