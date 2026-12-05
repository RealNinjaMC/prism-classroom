from typing import Literal

from pydantic import BaseModel, Field

SummaryMode = Literal["llm", "basic"]


class Term(BaseModel):
    term: str
    meaning: str = Field(description="Plain-language meaning in at most 20 words")


class LectureSummary(BaseModel):
    key_points: list[str] = Field(default_factory=list, max_length=8)
    simple: str = Field(default="", description="Explanation for a grade 6 reader")
    standard: str = Field(default="", description="Explanation for a grade 10 reader")
    terms: list[Term] = Field(default_factory=list)

    def is_empty(self) -> bool:
        return not (self.key_points or self.simple or self.standard or self.terms)
