from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NewCheck(Input):
    businessName: str | None = Field(
        default=None, max_length=120, validation_alias=AliasChoices("businessName", "name"),
        pattern=r"^[^\x00-\x1f\x7f]*$",
    )


class Exchange(Input):
    capability: str = Field(min_length=30, max_length=200, pattern=r"^[A-Za-z0-9_-]+$")


class Handover(Input):
    sourceHandle: str = Field(max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    sourceRef: str = Field(max_length=128, pattern=r"^[A-Za-z0-9_./-]+$")
    recipeId: str = Field(max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    agencyResourceNames: list[str] = Field(default_factory=list, max_length=3)


class RunRequest(Input):
    rehearsal: bool = False
    diagnostics: bool = False
    wave: Literal[2, 3] = 2


class ResourceUpdate(Input):
    connected: bool
    notify: bool = True


class Decision(Input):
    decision: Literal["accept", "defer", "exceptions"]
    note: str = Field(default="", max_length=2000)
    runId: str | None = Field(default=None, max_length=64)


class Dispute(Input):
    runId: str = Field(max_length=64)
    criterion: str = Field(default="*", max_length=40, pattern=r"^(\*|R-[A-Za-z0-9-]+)$")
    note: str = Field(min_length=1, max_length=2000)


class Review(Input):
    runId: str = Field(max_length=64)
    reviewer: str = Field(min_length=1, max_length=120)
    status: Literal["PASS", "FAIL", "BLOCKED"]
    note: str = Field(min_length=1, max_length=2000)
