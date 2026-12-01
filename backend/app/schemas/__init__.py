from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from ..models import Decision, Role


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _strong(value: str) -> str:
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ValueError("Use at least one letter and one number")
    return value


class Password(Strict):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    password: str = Field(min_length=10, max_length=128)
    _check = field_validator("password")(_strong)


class Register(Password):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120, pattern=r"\S")


class Login(Strict):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class ChangePassword(Password):
    current_password: str = Field(min_length=1, max_length=128)


class Forgot(Strict):
    email: EmailStr


class Reset(Password):
    token: str = Field(min_length=10, max_length=200)


class ProfileUpdate(Strict):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 -]{7,20}$")
    address: str | None = Field(default=None, max_length=500)
    date_of_birth: date | None = None
    preferred_language: str | None = Field(default=None, pattern=r"^(en|hi|ta|te|bn|mr)$")

    @field_validator("full_name", "preferred_language", mode="before")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("Cannot be empty")
        return value

    @field_validator("date_of_birth")
    @classmethod
    def in_past(cls, value):
        if value and value >= date.today():
            raise ValueError("Must be in the past")
        return value


Answers = dict[str, str | int | float | bool | None]


class EligibilityAnswers(Strict):
    answers: Answers = Field(max_length=40)


class NewApplication(Strict):
    service_slug: str = Field(min_length=1, max_length=80)


class ApplicationUpdate(Strict):
    form_data: Answers = Field(max_length=40)


class AttachDocument(Strict):
    document_id: int


class Submit(Strict):
    consent: bool


class DocumentMeta(Strict):
    category: Literal["identity", "address", "income", "birth", "education", "supporting"]
    expires_on: date | None = None


class ConfirmedFields(Strict):
    name: str | None = Field(default=None, max_length=120)
    date_of_birth: date | None = None
    address: str | None = Field(default=None, max_length=300)
    annual_income: str | None = Field(default=None, pattern=r"^\d{1,10}$")
    document_number: str | None = Field(default=None, pattern=r"^••••[A-Za-z0-9]{4}$")


class Confirm(Strict):
    fields: ConfirmedFields


class AssistantContext(Strict):
    service_slug: str | None = Field(default=None, max_length=80)
    pending: str | None = Field(default=None, max_length=60)
    answers: Answers | None = Field(default=None, max_length=20)


class AssistantMessage(Strict):
    message: str = Field(min_length=1, max_length=500)
    language: Literal["en", "hi"] = "en"
    context: AssistantContext = AssistantContext()


class KnowledgeMeta(Strict):
    title: str = Field(min_length=4, max_length=200)
    department_id: int
    service_slug: str | None = Field(default=None, max_length=80)


class KnowledgeStatus(Strict):
    is_active: bool


class Assign(Strict):
    officer_id: int


class Priority(Strict):
    priority: int = Field(ge=0, le=2)


class Comment(Strict):
    body: str = Field(min_length=1, max_length=2000)
    is_internal: bool = True


class MakeDecision(Strict):
    decision: Decision
    reason: str = Field(min_length=10, max_length=1000)
    report_id: int | None
    documents_reviewed: bool


class DepartmentInput(Strict):
    code: str = Field(pattern=r"^[A-Z0-9]{2,20}$")
    name: str = Field(min_length=2, max_length=120)


class FormFieldInput(Strict):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,40}$")
    label: str = Field(min_length=2, max_length=120)
    type: Literal["text", "number", "date", "boolean"]
    required: bool = True


class RuleInput(Strict):
    field: str = Field(min_length=2, max_length=60)
    operator: Literal["eq", "gte", "lte"]
    value: bool | int | float
    message: str = Field(min_length=5, max_length=300)


class PolicyInput(Strict):
    title: str = Field(min_length=4, max_length=200)
    source: str = Field(min_length=4, max_length=300)
    rules: list[RuleInput] = Field(max_length=20)


Category = Literal["identity", "address", "income", "birth", "education", "supporting"]
Text = Annotated[str, Field(min_length=2, max_length=2000)]


class ServiceUpdate(Strict):
    name: str | None = Field(default=None, min_length=3, max_length=150)
    description: Text | None = None
    jurisdiction: str | None = Field(default=None, min_length=2, max_length=120)
    instructions: Text | None = None
    processing_stages: list[Text] | None = Field(default=None, min_length=1, max_length=12)
    required_documents: list[Category] | None = Field(default=None, max_length=6)
    form_fields: list[FormFieldInput] | None = Field(default=None, min_length=1, max_length=30)
    fee_amount: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    fee_source: str | None = Field(default=None, max_length=300)
    processing_target_days: int | None = Field(default=None, ge=1, le=365)
    is_active: bool | None = None
    is_sample: bool | None = None

    @field_validator("name", "description", "jurisdiction", "instructions", "processing_stages",
                     "required_documents", "form_fields", "is_active", "is_sample",
                     mode="before")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("Cannot be empty")
        return value


class ServiceCreate(ServiceUpdate):
    slug: str = Field(pattern=r"^[a-z0-9-]{3,80}$")
    department_id: int
    name: str = Field(min_length=3, max_length=150)
    description: Text
    jurisdiction: str = Field(min_length=2, max_length=120)
    instructions: Text
    processing_stages: list[Text] = Field(min_length=1, max_length=12)
    required_documents: list[Category] = Field(max_length=6)
    form_fields: list[FormFieldInput] = Field(min_length=1, max_length=30)
    is_active: bool = True
    is_sample: bool = True
    policy: PolicyInput


class AdminCreateUser(Register):
    role: Role
    department_id: int | None = None
    employee_code: str | None = Field(default=None, min_length=2, max_length=30)


class AdminUpdateUser(Strict):
    is_active: bool
