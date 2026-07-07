from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from database import get_db
from models import JobApplication, JobListing
from schemas import JobApplicationCreate, JobApplicationOut, JobListingOut
from scraper import sync_job_listings

router = APIRouter()

@router.get("/api/applications", response_model=list[JobApplicationOut])
def list_applications(db: Session = Depends(get_db)):
    return db.query(JobApplication).all()

@router.post("/api/applications", response_model=JobApplicationOut)
def create_application(application: JobApplicationCreate, db: Session = Depends(get_db)):
    new_application = JobApplication(**application.model_dump())
    db.add(new_application)
    db.commit()
    db.refresh(new_application)
    return new_application

@router.get("/api/jobs", response_model=list[JobListingOut])
def list_jobs(db: Session = Depends(get_db)):
    return db.query(JobListing).all()

@router.post("/api/jobs/refresh")
def refresh_jobs(db: Session = Depends(get_db)):
    count = sync_job_listings(db)
    return {"message": "Job listings refreshed", "count": count}
