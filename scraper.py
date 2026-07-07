import requests

from bs4 import BeautifulSoup
from datetime import date, timedelta
import re

from models import JobListing

README_URL = "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/refs/heads/dev/README.md"

def fetch_readme():
    response = requests.get(README_URL)
    response.raise_for_status()
    return response.text

def parse_age_to_date(age_text):
    match = re.match(r"(\d+)d", age_text.strip())
    if not match:
        return None
    days_ago = int(match.group(1))
    return date.today() - timedelta(days=days_ago)

def parse_listings(html_text):
    soup = BeautifulSoup(html_text, "lxml")
    listings = []
    seen = set()
    last_company = None

    for table in soup.find_all("table"):
        tbody = table.find("tbody")
        if not tbody:
            continue
        for row in tbody.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 5:
                continue

            company_text = cells[0].get_text(strip=True)
            if company_text == "↳":
                company = last_company
            else:
                company = company_text
                last_company = company

            role = cells[1].get_text(strip=True)
            location = cells[2].get_text(separator=", ", strip=True)

            apply_tag = cells[3].find("a")
            link = apply_tag["href"] if apply_tag else None

            if link is None:
                continue

            key = (company, role, location)
            if key in seen:
                continue
            seen.add(key)

            posted_date = parse_age_to_date(cells[4].get_text(strip=True))

            listings.append({
                "company": company,
                "role": role,
                "location": location,
                "link": link,
                "posted_date": posted_date,
            })

    return listings


def sync_job_listings(db):
    listings = parse_listings(fetch_readme())

    db.query(JobListing).delete()
    for item in listings:
        db.add(JobListing(**item))
    db.commit()

    return len(listings)
