from pydantic import BaseModel, Field


class ResolveRequest(BaseModel):
    query: str = Field(min_length=1)
    platform: str = "windows"


class VersionsRequest(BaseModel):
    software_id: int | None = None
    slug: str | None = None
    platform: str = "windows"


class PlanRequest(BaseModel):
    software_id: int
    version: str
    platform: str
    force: bool = False


class FeedbackRequest(BaseModel):
    plan_id: int | None = None
    software_name: str = ""
    version: str = ""
    platform: str = ""
    rating: str
    comment: str = ""


class AdminLoginRequest(BaseModel):
    password: str


class PlanUpdateRequest(BaseModel):
    markdown: str
    script: str | None = None
    install_mode: str | None = None
    official_url: str | None = None


class FeedbackProcessRequest(BaseModel):
    processed: bool = True
