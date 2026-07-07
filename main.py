from fastapi import FastAPI, Request, Depends, Form, Response, File, UploadFile
from typing import Optional, List
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import or_
from datetime import date
from fastapi.responses import RedirectResponse, JSONResponse
import csv
import io
from models import JobApplication, JobListing, InterviewRound, Resume, UserProfile
from ai import fetch_job_description, analyze_resume_fit, apply_suggestion, InsufficientCreditsError
from resume_parser import extract_text, extract_font_info
from calendar_export import generate_ics
from tzlocal import get_localzone_name


def get_local_tz_name():
    """Detect the server's IANA timezone name (used when the profile hasn't set one)."""
    try:
        return get_localzone_name() or "UTC"
    except Exception:
        return "UTC"
from pdf_export import generate_resume_pdf
from latex_export import compile_latex, LatexCompileError



from database import Base, engine, get_db
import routes
from scraper import sync_job_listings

Base.metadata.create_all(bind=engine)

app = FastAPI()
app.include_router(routes.router)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

@app.get("/")
def home(request: Request, db: Session = Depends(get_db)):
    total = db.query(JobApplication).count()
    applied = db.query(JobApplication).filter(JobApplication.status == "Applied").count()
    interview = db.query(JobApplication).filter(JobApplication.status == "Interview").count()
    accepted = db.query(JobApplication).filter(JobApplication.status == "Accepted").count()
    rejected = db.query(JobApplication).filter(JobApplication.status == "Rejected").count()
    return templates.TemplateResponse(request, "home.html", {
        "active": "home",
        "today": date.today(),
        "total": total,
        "applied": applied,
        "interview": interview,
        "accepted": accepted,
        "rejected": rejected,
    })


@app.get("/applications")
def applications_page(request: Request, db: Session = Depends(get_db)):
    applications = db.query(JobApplication).filter(JobApplication.status == "Applied").all()
    return templates.TemplateResponse(request, "index.html", {"applications": applications, "active": "applications", "today": date.today()})


@app.get("/jobs")
def jobs_page(request: Request, q: str = "", db: Session = Depends(get_db)):
    applied_links = {a.link for a in db.query(JobApplication).all()}

    query = db.query(JobListing)
    if applied_links:
        query = query.filter(~JobListing.link.in_(applied_links))
    if q:
        search = f"%{q}%"
        query = query.filter(
            or_(
                JobListing.company.ilike(search),
                JobListing.role.ilike(search),
                JobListing.location.ilike(search),
            )
        )
    jobs = query.all()
    return templates.TemplateResponse(request, "jobs.html", {"jobs": jobs, "active": "jobs", "query": q})


@app.post("/jobs/refresh")
def refresh_jobs(db: Session = Depends(get_db)):
    sync_job_listings(db)
    return RedirectResponse(url="/jobs", status_code=303)


@app.get("/interviews")
def interviews_page(request: Request, db: Session = Depends(get_db)):
    interviews = db.query(JobApplication).filter(JobApplication.status.in_(["Interview", "Accepted", "Rejected"])).all()
    return templates.TemplateResponse(request, "interviews.html", {"interviews": interviews, "active": "interviews"})

@app.post("/applications/{app_id}/status")
def update_status(app_id: int, request: Request, status: str = Form(...), db: Session = Depends(get_db)):
    application = db.query(JobApplication).filter(JobApplication.id == app_id).first()
    application.status = status
    db.commit()
    referer = request.headers.get("referer", "/applications")
    return RedirectResponse(url=referer, status_code=303)

@app.post("/applications/{app_id}/current-round")
def update_current_round(app_id: int, request: Request, current_round: Optional[int] = Form(None), db: Session = Depends(get_db)):
    application = db.query(JobApplication).filter(JobApplication.id == app_id).first()
    application.current_round = current_round
    db.commit()
    referer = request.headers.get("referer", "/interviews")
    return RedirectResponse(url=referer, status_code=303)

@app.post("/applications/from-listing/{job_id}")
def apply_from_listing(job_id: int, db: Session = Depends(get_db)):
    job = db.query(JobListing).filter(JobListing.id == job_id).first()

    existing = db.query(JobApplication).filter(JobApplication.link == job.link).first()
    if existing:
        return RedirectResponse(url="/applications", status_code=303)

    new_application = JobApplication(
        company=job.company,
        role=job.role,
        status="Applied",
        date_applied=date.today(),
        link=job.link,
    )
    db.add(new_application)
    db.commit()

    return RedirectResponse(url="/applications", status_code=303)

@app.post("/applications/{app_id}/delete")
def delete_application(app_id: int, request: Request, db: Session = Depends(get_db)):
    application = db.query(JobApplication).filter(JobApplication.id == app_id).first()
    db.delete(application)
    db.commit()
    referer = request.headers.get("referer", "/applications")
    return RedirectResponse(url=referer, status_code=303)

@app.get("/applications/{app_id}/edit")
def edit_application_form(app_id: int, request: Request, db: Session = Depends(get_db)):
    application = db.query(JobApplication).filter(JobApplication.id == app_id).first()
    return templates.TemplateResponse(request, "edit_application.html", {"application": application, "active": "applications"})


@app.post("/applications/{app_id}/edit")
def edit_application(
    app_id: int,
    company: str = Form(...),
    role: str = Form(...),
    date_applied: date = Form(...),
    link: str = Form(None),
    notes: str = Form(None),
    contact_name: str = Form(None),
    contact_email: str = Form(None),
    contact_linkedin: str = Form(None),
    db: Session = Depends(get_db),
):
    application = db.query(JobApplication).filter(JobApplication.id == app_id).first()
    application.company = company
    application.role = role
    application.date_applied = date_applied
    application.link = link
    application.notes = notes
    application.contact_name = contact_name
    application.contact_email = contact_email
    application.contact_linkedin = contact_linkedin
    db.commit()
    return RedirectResponse(url="/applications", status_code=303)


@app.post("/applications/add")
def add_application(
    company: str = Form(...),
    role: str = Form(...),
    date_applied: date = Form(...),
    link: str = Form(None),
    notes: str = Form(None),
    contact_name: str = Form(None),
    contact_email: str = Form(None),
    contact_linkedin: str = Form(None),
    db: Session = Depends(get_db),
):
    new_application = JobApplication(
        company=company,
        role=role,
        status="Applied",
        date_applied=date_applied,
        link=link,
        notes=notes,
        contact_name=contact_name,
        contact_email=contact_email,
        contact_linkedin=contact_linkedin,
    )
    db.add(new_application)
    db.commit()
    return RedirectResponse(url="/applications", status_code=303)

@app.get("/applications/export")
def export_applications(db: Session = Depends(get_db)):
    applications = db.query(JobApplication).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Company", "Role", "Status", "Date Applied", "Link", "Notes"])
    for app in applications:
        writer.writerow([app.company, app.role, app.status, app.date_applied, app.link, app.notes])

    return Response(content=output.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=applications.csv"})


@app.get("/applications/{app_id}/rounds")
def rounds_page(app_id: int, request: Request, error: Optional[str] = None, db: Session = Depends(get_db)):
    application = db.query(JobApplication).filter(JobApplication.id == app_id).first()
    rounds = db.query(InterviewRound).filter(InterviewRound.application_id == app_id).all()
    return templates.TemplateResponse(request, "rounds.html", {"application": application, "rounds": rounds, "error": error, "active": "interviews"})


@app.post("/applications/{app_id}/rounds/add")
def add_round(
    app_id: int,
    round_name: str = Form(...),
    date: date = Form(None),
    time: str = Form(None),
    format: str = Form(None),
    interviewer: str = Form(None),
    prep_notes: str = Form(None),
    db: Session = Depends(get_db),
):
    new_round = InterviewRound(
        application_id=app_id,
        round_name=round_name,
        date=date,
        time=time,
        format=format,
        interviewer=interviewer,
        prep_notes=prep_notes,
    )
    db.add(new_round)
    db.commit()
    return RedirectResponse(url=f"/applications/{app_id}/rounds", status_code=303)


@app.get("/rounds/{round_id}/edit")
def edit_round_form(round_id: int, request: Request, db: Session = Depends(get_db)):
    round = db.query(InterviewRound).filter(InterviewRound.id == round_id).first()
    return templates.TemplateResponse(request, "edit_round.html", {"round": round, "active": "interviews"})


@app.post("/rounds/{round_id}/edit")
def edit_round(
    round_id: int,
    round_name: str = Form(...),
    date: date = Form(None),
    time: str = Form(None),
    format: str = Form(None),
    interviewer: str = Form(None),
    prep_notes: str = Form(None),
    reflection: str = Form(None),
    db: Session = Depends(get_db),
):
    round = db.query(InterviewRound).filter(InterviewRound.id == round_id).first()
    round.round_name = round_name
    round.date = date
    round.time = time
    round.format = format
    round.interviewer = interviewer
    round.prep_notes = prep_notes
    round.reflection = reflection
    db.commit()
    return RedirectResponse(url=f"/applications/{round.application_id}/rounds", status_code=303)


@app.post("/rounds/{round_id}/delete")
def delete_round(round_id: int, db: Session = Depends(get_db)):
    round = db.query(InterviewRound).filter(InterviewRound.id == round_id).first()
    application_id = round.application_id
    db.delete(round)
    db.commit()
    return RedirectResponse(url=f"/applications/{application_id}/rounds", status_code=303)


@app.get("/rounds/{round_id}/calendar")
def download_calendar(round_id: int, db: Session = Depends(get_db)):
    round = db.query(InterviewRound).filter(InterviewRound.id == round_id).first()
    if not round:
        return RedirectResponse(url="/interviews", status_code=303)
    if not round.date:
        return RedirectResponse(
            url=f"/applications/{round.application_id}/rounds?error=Set+a+date+for+this+round+before+adding+it+to+your+calendar.",
            status_code=303,
        )

    application = db.query(JobApplication).filter(JobApplication.id == round.application_id).first()

    profile = db.query(UserProfile).first()
    tz_name = (profile.timezone if profile and profile.timezone else None) or get_local_tz_name()

    ics_content = generate_ics(application, round, tz_name)
    filename = f"{round.round_name.replace(' ', '_')}.ics"
    return Response(
        content=ics_content,
        media_type="text/calendar",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.get("/resume")
def resume_page(request: Request, db: Session = Depends(get_db)):
    resumes = db.query(Resume).all()
    return templates.TemplateResponse(request, "resume.html", {"resumes": resumes, "active": "resume"})


@app.post("/resume")
async def save_resume(resume_files: List[UploadFile] = File(None), db: Session = Depends(get_db)):
    for resume_file in resume_files or []:
        if not resume_file or not resume_file.filename:
            continue

        file_bytes = await resume_file.read()

        if resume_file.filename.lower().endswith(".tex"):
            latex_source = file_bytes.decode("utf-8", errors="replace")
            try:
                pdf_bytes = compile_latex(latex_source)
            except LatexCompileError:
                pdf_bytes = None
            resume = Resume(
                name=resume_file.filename,
                content=latex_source,
                file_data=pdf_bytes,
                latex_source=latex_source,
            )
            db.add(resume)
            continue

        content = extract_text(file_bytes, resume_file.filename)
        font_name, font_size = extract_font_info(file_bytes, resume_file.filename)

        resume = Resume(
            name=resume_file.filename,
            content=content,
            file_data=file_bytes,
            font_name=font_name,
            font_size=font_size,
        )
        db.add(resume)

    db.commit()
    return RedirectResponse(url="/resume", status_code=303)


@app.post("/resume/{resume_id}/delete")
def delete_resume(resume_id: int, db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    db.delete(resume)
    db.commit()
    return RedirectResponse(url="/resume", status_code=303)


@app.get("/resume/{resume_id}/file")
def download_original_resume(resume_id: int, db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume or not resume.file_data:
        return RedirectResponse(url="/resume", status_code=303)

    media_type = "application/pdf" if resume.file_data.startswith(b"%PDF") else \
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    return Response(
        content=resume.file_data,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{resume.name}"'},
    )


@app.get("/applications/{app_id}/tailor")
def tailor_resume_form(app_id: int, request: Request, db: Session = Depends(get_db)):
    application = db.query(JobApplication).filter(JobApplication.id == app_id).first()
    resumes = db.query(Resume).all()

    job_description = application.job_description
    fetch_warning = None

    # Discard anything too short to be a real JD (scrape garbage like "Form Submission")
    if job_description and len(job_description.strip()) < 200:
        job_description = ""

    if not job_description and application.link:
        scraped = fetch_job_description(application.link)
        if scraped and len(scraped.strip()) >= 200:
            job_description = scraped
        else:
            fetch_warning = "Could not auto-fetch the job description from the link. Please paste it below manually."

    return templates.TemplateResponse(request, "tailor.html", {
        "page_title": f"Tailor Resume — {application.company} ({application.role})",
        "form_action": f"/applications/{app_id}/tailor",
        "job_description": job_description or "",
        "resumes": resumes,
        "selected_resume_id": resumes[0].id if resumes else None,
        "result": None,
        "fetch_warning": fetch_warning,
        "active": "applications",
    })


@app.post("/applications/{app_id}/tailor")
def tailor_resume(
    app_id: int,
    request: Request,
    job_description: Optional[str] = Form(None),
    resume_id: Optional[int] = Form(None),
    db: Session = Depends(get_db),
):
    application = db.query(JobApplication).filter(JobApplication.id == app_id).first()
    resumes = db.query(Resume).all()

    if not job_description or not job_description.strip():
        return templates.TemplateResponse(request, "tailor.html", {
            "page_title": f"Tailor Resume — {application.company} ({application.role})",
            "form_action": f"/applications/{app_id}/tailor",
            "job_description": "",
            "resumes": resumes,
            "selected_resume_id": resume_id,
            "result": None,
            "error": "Please paste the job description before analyzing.",
            "active": "applications",
        })

    application.job_description = job_description
    db.commit()

    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    resume_text = resume.content if resume else ""

    try:
        result = analyze_resume_fit(resume_text, job_description)
    except InsufficientCreditsError:
        return templates.TemplateResponse(request, "tailor.html", {
            "page_title": f"Tailor Resume — {application.company} ({application.role})",
            "form_action": f"/applications/{app_id}/tailor",
            "job_description": job_description,
            "resumes": resumes,
            "selected_resume_id": resume_id,
            "result": None,
            "error": "Gemini API quota exceeded. Please try again later.",
            "active": "applications",
        })
    except ValueError as e:
        return templates.TemplateResponse(request, "tailor.html", {
            "page_title": f"Tailor Resume — {application.company} ({application.role})",
            "form_action": f"/applications/{app_id}/tailor",
            "job_description": job_description,
            "resumes": resumes,
            "selected_resume_id": resume_id,
            "result": None,
            "error": str(e),
            "active": "applications",
        })

    is_latex = bool(resume and resume.latex_source)
    editor_content = resume.latex_source if is_latex else resume_text

    return templates.TemplateResponse(request, "tailor.html", {
        "page_title": f"Tailor Resume — {application.company} ({application.role})",
        "form_action": f"/applications/{app_id}/tailor",
        "job_description": job_description,
        "resumes": resumes,
        "selected_resume_id": resume_id,
        "resume_content": editor_content,
        "is_latex": is_latex,
        "result": result,
        "active": "applications",
    })


@app.get("/jobs/{job_id}/tailor")
def tailor_job_form(job_id: int, request: Request, db: Session = Depends(get_db)):
    job = db.query(JobListing).filter(JobListing.id == job_id).first()
    if not job:
        return RedirectResponse(url="/jobs", status_code=303)

    resumes = db.query(Resume).all()

    job_description = ""
    fetch_warning = None
    if job.link:
        scraped = fetch_job_description(job.link)
        if scraped and len(scraped.strip()) >= 200:
            job_description = scraped
        else:
            fetch_warning = "Could not auto-fetch the job description from the link. Please paste it below manually."

    return templates.TemplateResponse(request, "tailor.html", {
        "page_title": f"Tailor Resume — {job.company} ({job.role})",
        "form_action": f"/jobs/{job_id}/tailor",
        "job_description": job_description,
        "resumes": resumes,
        "selected_resume_id": resumes[0].id if resumes else None,
        "result": None,
        "fetch_warning": fetch_warning,
        "active": "jobs",
    })


@app.post("/jobs/{job_id}/tailor")
def tailor_job(
    job_id: int,
    request: Request,
    job_description: Optional[str] = Form(None),
    resume_id: Optional[int] = Form(None),
    db: Session = Depends(get_db),
):
    job = db.query(JobListing).filter(JobListing.id == job_id).first()
    if not job:
        return RedirectResponse(url="/jobs", status_code=303)

    resumes = db.query(Resume).all()

    if not job_description or not job_description.strip():
        return templates.TemplateResponse(request, "tailor.html", {
            "page_title": f"Tailor Resume — {job.company} ({job.role})",
            "form_action": f"/jobs/{job_id}/tailor",
            "job_description": "",
            "resumes": resumes,
            "selected_resume_id": resume_id,
            "result": None,
            "error": "Please paste the job description before analyzing.",
            "active": "jobs",
        })

    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    resume_text = resume.content if resume else ""

    try:
        result = analyze_resume_fit(resume_text, job_description)
    except InsufficientCreditsError:
        return templates.TemplateResponse(request, "tailor.html", {
            "page_title": f"Tailor Resume — {job.company} ({job.role})",
            "form_action": f"/jobs/{job_id}/tailor",
            "job_description": job_description,
            "resumes": resumes,
            "selected_resume_id": resume_id,
            "result": None,
            "error": "Gemini API quota exceeded. Please try again later.",
            "active": "jobs",
        })
    except ValueError as e:
        return templates.TemplateResponse(request, "tailor.html", {
            "page_title": f"Tailor Resume — {job.company} ({job.role})",
            "form_action": f"/jobs/{job_id}/tailor",
            "job_description": job_description,
            "resumes": resumes,
            "selected_resume_id": resume_id,
            "result": None,
            "error": str(e),
            "active": "jobs",
        })

    is_latex = bool(resume and resume.latex_source)
    editor_content = resume.latex_source if is_latex else resume_text

    return templates.TemplateResponse(request, "tailor.html", {
        "page_title": f"Tailor Resume — {job.company} ({job.role})",
        "form_action": f"/jobs/{job_id}/tailor",
        "job_description": job_description,
        "resumes": resumes,
        "selected_resume_id": resume_id,
        "resume_content": editor_content,
        "is_latex": is_latex,
        "result": result,
        "active": "jobs",
    })


@app.post("/apply-suggestion")
async def apply_suggestion_route(request: Request):
    data = await request.json()
    try:
        updated = apply_suggestion(
            resume_text=data.get("resume_text", ""),
            issue=data.get("issue", ""),
            fix=data.get("fix", ""),
            is_latex=data.get("is_latex", False),
        )
    except InsufficientCreditsError:
        return JSONResponse(
            {"error": "AI API quota exceeded. Please try again later."},
            status_code=402,
        )
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return JSONResponse({"updated_resume": updated})


@app.post("/resume/{resume_id}/update")
async def save_as_new_resume(resume_id: int, request: Request, db: Session = Depends(get_db)):
    data = await request.json()
    original = db.query(Resume).filter(Resume.id == resume_id).first()
    if not original:
        return JSONResponse({"error": "Resume not found"}, status_code=404)

    content = data.get("content", "")
    base_name = original.name.rsplit(".", 1)[0]

    if data.get("is_latex"):
        try:
            pdf_bytes = compile_latex(content)
        except LatexCompileError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        new_resume = Resume(
            name=f"{base_name}_edited.tex",
            content=content,
            file_data=pdf_bytes,
            latex_source=content,
        )
    else:
        pdf_bytes = generate_resume_pdf(content, original.font_name, original.font_size)
        new_resume = Resume(
            name=f"{base_name}_edited.pdf",
            content=content,
            file_data=pdf_bytes,
            font_name=original.font_name,
            font_size=original.font_size,
        )

    db.add(new_resume)
    db.commit()
    return JSONResponse({"success": True, "resume_id": new_resume.id, "name": new_resume.name})


@app.post("/resume/{resume_id}/export-pdf")
async def export_resume_pdf(resume_id: int, request: Request, db: Session = Depends(get_db)):
    data = await request.json()
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        return JSONResponse({"error": "Resume not found"}, status_code=404)

    text = data.get("content", resume.content)
    pdf_bytes = generate_resume_pdf(text, resume.font_name, resume.font_size)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{resume.name.rsplit(".", 1)[0]}_tailored.pdf"'},
    )


@app.post("/latex/compile")
async def compile_latex_route(request: Request):
    """Stateless: compile LaTeX source to a PDF and return it (no DB write)."""
    data = await request.json()
    source = data.get("source", "")
    try:
        pdf_bytes = compile_latex(source)
    except LatexCompileError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="tailored_resume.pdf"'},
    )


@app.get("/profile")
def profile_page(request: Request, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).first()
    if not profile:
        return RedirectResponse(url="/profile/edit", status_code=303)
    return templates.TemplateResponse(request, "profile_view.html", {"profile": profile, "active": "profile"})


@app.get("/profile/edit")
def edit_profile_form(request: Request, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).first()
    from zoneinfo import available_timezones
    timezones = sorted(available_timezones())
    selected_tz = (profile.timezone if profile and profile.timezone else None) or get_local_tz_name()
    return templates.TemplateResponse(request, "profile.html", {
        "profile": profile,
        "timezones": timezones,
        "selected_tz": selected_tz,
        "active": "profile",
    })


@app.post("/profile/edit")
def save_profile(
    first_name: str = Form(...),
    middle_name: str = Form(None),
    last_name: str = Form(...),
    date_of_birth: date = Form(None),
    phone_number: str = Form(None),
    email: str = Form(None),
    timezone: str = Form(None),
    db: Session = Depends(get_db),
):
    profile = db.query(UserProfile).first()
    if not profile:
        profile = UserProfile()
        db.add(profile)

    profile.first_name = first_name
    profile.middle_name = middle_name
    profile.last_name = last_name
    profile.date_of_birth = date_of_birth
    profile.phone_number = phone_number
    profile.email = email
    profile.timezone = timezone
    db.commit()
    return RedirectResponse(url="/profile", status_code=303)





