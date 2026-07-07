from sqlalchemy import Column, Integer, String, Date, ForeignKey, Boolean, LargeBinary, Float
from database import Base
class JobApplication(Base):
    __tablename__ = "job_applications"

    id = Column(Integer, primary_key=True, index=True)
    company = Column(String, nullable=False)
    role = Column(String, nullable=False)
    status = Column(String, nullable=False)
    date_applied = Column(Date, nullable=False)
    link = Column(String, nullable=True)
    notes = Column(String, nullable=True)
    contact_name = Column(String, nullable=True)
    contact_email = Column(String, nullable=True)
    contact_linkedin = Column(String, nullable=True)
    job_description = Column(String, nullable=True)
    current_round = Column(Integer, nullable=True)

class InterviewRound(Base):
    __tablename__ = "interview_rounds"

    id = Column(Integer, primary_key=True, index=True)
    application_id = Column(Integer, ForeignKey("job_applications.id"), nullable=False)
    round_name = Column(String, nullable=False)
    date = Column(Date, nullable=True)
    time = Column(String, nullable=True)
    format = Column(String, nullable=True)
    interviewer = Column(String, nullable=True)
    prep_notes = Column(String, nullable=True)
    reflection = Column(String, nullable=True)
    reminder_sent = Column(Boolean, nullable=False, default=False)

class Resume(Base):
    __tablename__ = "resume"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    content = Column(String, nullable=False, default="")
    file_data = Column(LargeBinary, nullable=True)
    font_name = Column(String, nullable=True)
    font_size = Column(Float, nullable=True)
    latex_source = Column(String, nullable=True)

class JobListing(Base):
    __tablename__ = "job_listings"

    id = Column(Integer, primary_key=True, index=True)
    company = Column(String, nullable=False)
    role = Column(String, nullable=False)
    location = Column(String, nullable=True)
    link = Column(String, nullable=True)
    posted_date = Column(Date, nullable=True)
    notes = Column(String, nullable=True)

class UserProfile(Base):
    __tablename__ = "user_profile"

    id = Column(Integer, primary_key=True, index=True)
    first_name = Column(String, nullable=False)
    middle_name = Column(String, nullable=True)
    last_name = Column(String, nullable=False)
    date_of_birth = Column(Date, nullable=True)
    phone_number = Column(String, nullable=True)
    email = Column(String, nullable=True)
    timezone = Column(String, nullable=True)
