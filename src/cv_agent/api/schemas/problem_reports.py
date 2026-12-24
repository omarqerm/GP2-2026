from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from cv_agent.api.schemas.common import ORMModel

Topic = Literal["result", "upload", "speed", "account", "suggestion", "other"]


class ProblemReportIn(BaseModel):
    topic: Topic = "other"
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4000)
    ]


class ProblemReportOut(ORMModel):
    id: uuid.UUID
    topic: str
    message: str
    created_at: datetime
    resolved_at: datetime | None


class Reporter(ORMModel):
    first_name: str
    last_name: str
    email: str


class ProblemReportAdminOut(ProblemReportOut):
    user: Reporter


class ProblemReportUpdateIn(BaseModel):
    resolved: bool
