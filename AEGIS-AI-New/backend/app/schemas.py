from pydantic import BaseModel, EmailStr, Field
from typing import Optional

class RegisterIn(BaseModel):
    name: str
    email: EmailStr
    password: str = Field(min_length=8)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    station_id: Optional[int] = None
    class Config: from_attributes = True

class Assessment(BaseModel):
    severity: int = Field(ge=1, le=10)
    summary: str
    estimated_affected: Optional[int] = Field(default=None, ge=0)
    people_needing_water: Optional[int] = Field(default=None, ge=0)
    meal_recipients: Optional[int] = Field(default=None, ge=0)
    estimated_injured: Optional[int] = Field(default=None, ge=0)
    estimated_displaced: Optional[int] = Field(default=None, ge=0)
    estimated_missing: Optional[int] = Field(default=None, ge=0)
    explicit_resource_requests: dict[str, int] = Field(default_factory=dict)
    reasoning: str
    uncertainties: list[str] = Field(default_factory=list)

class IncidentCreate(BaseModel):
    title: str
    report_ids: list[int]
