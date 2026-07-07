import json
import os

from cerebras.cloud.sdk import Cerebras, APIStatusError
import requests

client = Cerebras(api_key=os.getenv("CEREBRAS_API_KEY"))

MODEL = "gpt-oss-120b"


class InsufficientCreditsError(Exception):
    """Raised when the Cerebras account has hit a quota/billing limit."""


def fetch_job_description(url):
    """Fetch visible text from a job posting URL via Jina AI Reader."""
    try:
        response = requests.get(
            f"https://r.jina.ai/{url}",
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()
        return response.text.strip()
    except requests.RequestException:
        return ""


def analyze_resume_fit(resume_text, job_description):
    """Ask the model how well the resume fits the job description."""
    prompt = f"""You are an expert resume coach helping a candidate prepare a job application.

RESUME:
{resume_text}

JOB DESCRIPTION:
{job_description}

Analyze how well this resume fits the job description. Respond ONLY with a valid JSON object (no markdown, no commentary), in this exact structure:
{{
  "score": <integer 0-100, overall fit score>,
  "matched_keywords": [<important skills/keywords from the job description that ARE present in the resume>],
  "missing_keywords": [<important skills/keywords from the job description that are MISSING from the resume>],
  "suggestions": [
    {{"issue": "<what's missing or weak>", "fix": "<specific, actionable suggestion>"}}
  ]
}}"""

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=4096,
            response_format={"type": "json_object"},
        )
    except APIStatusError as e:
        if e.status_code in (429, 402):
            raise InsufficientCreditsError() from e
        raise

    text = (response.choices[0].message.content or "").strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.rsplit("```", 1)[0].strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        finish_reason = response.choices[0].finish_reason
        if finish_reason == "length":
            raise ValueError(
                "The job description was too long for the model to fully analyze. "
                "Try a shorter job description."
            ) from e
        raise


def apply_suggestion(resume_text, issue, fix, is_latex=False):
    """Apply a single suggestion to the resume and return the updated full text."""
    latex_note = ""
    if is_latex:
        latex_note = (
            "\nThe resume is written in LaTeX source code. Preserve all LaTeX commands, "
            "environments, and formatting exactly — only change the actual content text. "
            "The result must still be valid, compilable LaTeX."
        )

    prompt = f"""You are a resume editor. Apply exactly this one change to the resume below.{latex_note}

CURRENT RESUME:
{resume_text}

CHANGE TO APPLY:
Issue: {issue}
Fix: {fix}

Return ONLY the updated resume text with this one change applied. Do not add commentary, do not change anything else, do not add any markers or formatting."""

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=16384,
        )
    except APIStatusError as e:
        if e.status_code in (429, 402):
            raise InsufficientCreditsError() from e
        raise

    if response.choices[0].finish_reason == "length":
        raise ValueError(
            "The resume is too long to edit in one pass — the AI response was cut off. "
            "Try shortening the resume or applying the change manually."
        )

    return (response.choices[0].message.content or "").strip()
