"""API shapes for making training examples from files. apps/web/lib/builds-types.ts mirrors this file by hand;
test_m4_contracts checks the field names match.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# What the trained AI should do; decides how examples are written (prompt set per goal).
GoalId = Literal["answer_questions", "brand_voice", "support_bot", "extract_classify"]
GOALS: dict[str, tuple[str, str]] = {
    # id: (label, one plain sentence)
    "answer_questions": ("Answer questions about my documents", "Questions people might ask, answered from your files."),
    "brand_voice": ("Talk in my brand's style", "Replies and short texts written the way your files are written."),
    "support_bot": ("Customer support", "Conversations between a customer and a helpful support person."),
    "extract_classify": ("Sort or pull out information", "Examples of picking out details or putting text in a category."),
}

BuildStatus = Literal[
    "draft",  # adding files
    "extracting",  # reading text out of files
    "ready",  # text ready; can estimate and generate
    "generating",
    "reviewing",  # examples ready for people to check
    "failed",
]
SourceStatus = Literal["pending", "extracting", "ready", "failed"]
SourceKind = Literal["file", "url"]
Role = Literal["system", "user", "assistant"]

# Problems the quality filter can mark on an example (shown as plain chips in the review table).
IssueCode = Literal[
    "duplicate",  # nearly the same as another example
    "not_in_source",  # the answer says things the source text does not support
    "too_short",
    "too_long",
    "personal_info",  # looks like it contains an email, phone number or similar
]
ExampleFilter = Literal["all", "test", "flagged", "liked", "disliked"]

MAX_SOURCE_BYTES = 50 * 1024 * 1024  # per uploaded file
ALLOWED_EXTENSIONS = (".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx", ".html", ".htm")


class NewBuild(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    goal: GoalId


class SourceOut(BaseModel):
    id: str
    kind: SourceKind
    name: str
    status: SourceStatus
    n_pages: int | None = None
    n_chars: int
    error: str | None = None  # plain sentence


class UrlSource(BaseModel):
    url: str = Field(min_length=8, max_length=2000)


class GenEstimate(BaseModel):
    """Shown before anything is spent: "Creating ~600 examples from 42 pages ≈ $0.35"."""

    n_examples: int
    n_pages: int
    usd: float  # expected LLM cost
    usd_high: float
    minutes: float
    model: str  # the AI model that writes the examples
    explanations: list[str]
    remaining_budget_usd: float  # same monthly budget as GPU runs
    fits_monthly_budget: bool


class BuildOut(BaseModel):
    id: str
    name: str
    goal: GoalId
    status: BuildStatus
    sources: list[SourceOut]
    n_chunks: int
    n_examples: int  # not deleted
    n_test: int
    n_flagged: int
    target_examples: int | None = None
    progress: float | None = None
    gen_cost_usd: float
    error: str | None = None  # plain sentence
    error_detail: str | None = None  # admins only
    dataset_id: str | None = None
    created_at: datetime
    updated_at: datetime


class GenerateRequest(BaseModel):
    target_examples: int | None = Field(default=None, ge=10, le=5000)  # None = the estimate's suggestion


class Message(BaseModel):
    role: Role
    content: str


class ExampleOut(BaseModel):
    id: int
    messages: list[Message]
    rating: int  # -1 | 0 | 1
    is_test: bool
    origin: Literal["generated", "edited", "manual"]
    issues: list[IssueCode]
    source_name: str | None = None


class ExamplePage(BaseModel):
    items: list[ExampleOut]
    total: int


class ExamplePatch(BaseModel):
    messages: list[Message] | None = None
    rating: int | None = Field(default=None, ge=-1, le=1)
    is_test: bool | None = None


class MoreLikeThis(BaseModel):
    example_id: int
    n: int = Field(default=5, ge=1, le=20)
