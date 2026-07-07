"""
Standalone reminder checker. Run independently of the FastAPI app
(via Windows Task Scheduler) every few minutes.
"""
import os
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText

from database import SessionLocal
from models import InterviewRound, JobApplication, UserProfile

GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")


def send_email(to_address, subject, body):
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = GMAIL_ADDRESS
    msg["To"] = to_address

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
        server.send_message(msg)


def check_and_send_reminders():
    db = SessionLocal()
    try:
        profile = db.query(UserProfile).first()
        if not profile or not profile.email:
            print("No profile email configured, skipping reminders.")
            return

        now = datetime.now()
        window_start = now + timedelta(minutes=25)
        window_end = now + timedelta(minutes=35)

        rounds = db.query(InterviewRound).filter(InterviewRound.reminder_sent == False).all()

        for round in rounds:
            if not round.date or not round.time:
                continue
            try:
                parsed_time = datetime.strptime(round.time, "%H:%M").time()
            except ValueError:
                continue

            round_datetime = datetime.combine(round.date, parsed_time)

            if window_start <= round_datetime <= window_end:
                application = db.query(JobApplication).filter(
                    JobApplication.id == round.application_id
                ).first()

                subject = f"Reminder: {round.round_name} interview in 30 minutes"
                body = (
                    f"You have an upcoming interview round:\n\n"
                    f"Company: {application.company}\n"
                    f"Role: {application.role}\n"
                    f"Round: {round.round_name}\n"
                    f"Time: {round.time} on {round.date}\n"
                    f"Format: {round.format or 'Not specified'}\n"
                    f"Interviewer: {round.interviewer or 'Not specified'}\n\n"
                    f"Prep Notes: {round.prep_notes or 'None'}\n"
                )

                send_email(profile.email, subject, body)
                round.reminder_sent = True
                db.commit()
                print(f"Reminder sent for round {round.id}")
    finally:
        db.close()


if __name__ == "__main__":
    check_and_send_reminders()
