from pydantic import BaseModel
from datetime import date
from typing import Optional
class JobApplicationBase(BaseModel):
    company: str
    role: str
    status: str
    date_applied: date
    link: Optional[str] = None
    notes: Optional[str] = None

class JobApplicationCreate(JobApplicationBase):
    pass

class JobApplicationUpdate(BaseModel):
    company: Optional[str] = None
    role: Optional[str] = None
    status: Optional[str] = None
    date_applied: Optional[date] = None
    link: Optional[str] = None
    notes: Optional[str] = None


class JobApplicationOut(JobApplicationBase):
    id: int

    class Config:
        from_attributes = True 

class JobListingOut(BaseModel):
    id: int
    company: str
    role: str
    location: Optional[str] = None
    link: Optional[str] = None
    posted_date: Optional[date] = None
    notes: Optional[str] = None

    class Config:
        from_attributes = True

class JobListingCreate(BaseModel):
    company: str
    role: str
    location: Optional[str] = None
    link: Optional[str] = None
    posted_date: Optional[date] = None
    notes: Optional[str] = None                