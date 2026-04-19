import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from dotenv import load_dotenv

from document_generator import extract_answers_from_txt


load_dotenv()

DEFAULT_RESUME = Path(os.getenv("RESUME_PATH", "resume.docx")).expanduser()
DEFAULT_MODEL = "gpt-5.4-mini"
DEFAULT_APPLICANT_NAME = os.getenv("APPLICANT_NAME", "Applicant Name")
DEFAULT_APPLICANT_CONTACT = os.getenv(
    "APPLICANT_CONTACT",
    "City, State | email@example.com | phone | portfolio",
)


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def read_text_if_exists(path: Path, limit: int = 12000) -> str:
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    return text[:limit]


def read_docx_text(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"Missing resume file: {path}")

    document = Document(path)
    lines = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            lines.append(text)

    return "\n".join(lines)


def parse_resume_date_ranges(resume_text: str) -> dict[str, str]:
    date_ranges = {}
    date_pattern = re.compile(
        r"^(?P<name>.+?)\s+(?P<date>(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|"
        r"January|February|March|April|May|June|July|August|September|October|November|December)"
        r"[^\\n]+\\d{4})$",
        flags=re.IGNORECASE,
    )

    for line in resume_text.splitlines():
        cleaned = line.strip()
        match = date_pattern.match(cleaned)
        if not match:
            continue

        name = match.group("name").strip()
        date_ranges[name.lower()] = match.group("date").strip()

        if ":" in name:
            organization, role = [part.strip() for part in name.split(":", 1)]
            date_ranges[organization.lower()] = match.group("date").strip()
            date_ranges[role.lower()] = match.group("date").strip()

    return date_ranges


def build_ai_prompt(job_dir: Path, resume_path: Path) -> str:
    job_data = load_json(job_dir / "job_data.json")
    resume_text = read_docx_text(resume_path)
    rewritten_items = load_json(job_dir / "rewritten_items.json") if (job_dir / "rewritten_items.json").exists() else []
    matched_items = load_json(job_dir / "matched_items.json") if (job_dir / "matched_items.json").exists() else []
    experience_bank = load_json(Path("data/experience_bank.json")) if Path("data/experience_bank.json").exists() else []
    summary_text = read_text_if_exists(job_dir / "summary.txt")
    raw_text = read_text_if_exists(job_dir / "raw_text.txt", limit=18000)

    prompt_payload = {
        "job_data": job_data,
        "job_summary": summary_text,
        "job_raw_text_excerpt": raw_text,
        "current_resume_text": resume_text,
        "matched_items": matched_items,
        "rewritten_items": rewritten_items,
        "experience_bank": experience_bank,
    }

    return f"""You are helping tailor a California state job application.

Goal:
- Improve the resume and Statement of Qualifications for this specific job.
- Keep everything truthful and based only on the provided resume, experience bank, matched items, rewritten items, and job posting.
- Do not invent employers, dates, degrees, certifications, software, metrics, or responsibilities.
- If a stronger answer needs information that is missing, add it to missing_info instead of making it up.
- Favor clear state-government language: analytical support, documentation, customer service, program support, fiscal/data accuracy, coordination, compliance, deadlines, stakeholders.
- Keep wording professional, direct, and easy for a recruiter to scan.

Return ONLY valid JSON with this exact shape:
{{
  "resume": {{
    "target_title": "string",
    "profile": "2-3 sentence profile tailored to the job",
    "skills": ["skill", "skill"],
    "experience": [
      {{
        "organization": "exact organization from resume",
        "role": "exact role from resume",
        "date_range": "exact date range from resume",
        "bullets": ["tailored bullet", "tailored bullet"]
      }}
    ],
    "projects": [
      {{
        "name": "exact project name from resume",
        "date_range": "exact date range from resume if present",
        "bullets": ["tailored bullet", "tailored bullet"]
      }}
    ]
  }},
  "soq": {{
    "format_summary": "short summary of required SOQ format",
    "answers": [
      {{
        "question": "exact SOQ prompt",
        "answer": "polished answer"
      }}
    ]
  }},
  "review_notes": ["important edit/review note"],
  "missing_info": ["specific question for the applicant if needed"]
}}

Content to use:
{json.dumps(prompt_payload, indent=2)}
"""


def compact_sentence(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def call_openai(prompt: str, model: str) -> dict:
    from openai import OpenAI

    client = OpenAI()
    response = client.responses.create(
        model=model,
        instructions=(
            "You are a precise job application editor. Return valid JSON only. "
            "Never fabricate credentials, dates, tools, or experience."
        ),
        input=prompt,
    )
    return extract_json(response.output_text)


def build_seed_tailoring(job_dir: Path, resume_path: Path) -> dict:
    job_data = load_json(job_dir / "job_data.json")
    resume_text = read_docx_text(resume_path)
    date_ranges = parse_resume_date_ranges(resume_text)
    rewritten_items = load_json(job_dir / "rewritten_items.json") if (job_dir / "rewritten_items.json").exists() else []
    question_answers = extract_answers_from_txt(job_dir / "soq_draft.txt") if (job_dir / "soq_draft.txt").exists() else []

    keywords = job_data.get("keywords", [])
    skill_pool = [
        "Python",
        "SQL",
        "Excel",
        "Tableau",
        "Data analysis",
        "Documentation",
        "Research",
        "Customer service",
        "Organization",
        "Communication",
    ]
    keyword_skills = [keyword.title() for keyword in keywords if keyword not in {"team", "program"}]
    skills = list(dict.fromkeys(skill_pool + keyword_skills))[:14]

    experience = []
    projects = []

    for item in rewritten_items:
        role = item.get("item_title", "")
        organization = item.get("organization", "")
        bullets = [compact_sentence(bullet) for bullet in item.get("rewritten_bullets", []) if bullet.strip()]
        entry = {
            "organization": organization,
            "role": role,
            "date_range": date_ranges.get(role.lower()) or date_ranges.get(organization.lower()) or "",
            "bullets": bullets[:3],
        }

        if organization.lower() == "project" or "project" in role.lower() or "datafest" in role.lower():
            projects.append({
                "name": role,
                "date_range": entry["date_range"],
                "bullets": bullets[:3],
            })
        else:
            experience.append(entry)

    answers = [
        {
            "question": question,
            "answer": answer,
        }
        for question, answer in question_answers
    ]

    profile = (
        f"Business Analytics graduate with experience in data analysis, documentation, "
        f"customer service, and project support. Prepared to support {job_data.get('title', 'this role')} "
        f"through organized research, accurate information handling, and clear communication."
    )

    return {
        "resume": {
            "target_title": job_data.get("title", ""),
            "profile": profile,
            "skills": skills,
            "experience": experience,
            "projects": projects,
        },
        "soq": {
            "format_summary": job_data.get("soq_format", {}).get("summary", "None detected"),
            "answers": answers,
        },
        "review_notes": [
            "Seeded locally from current rule-based outputs. Paste ai_tailoring_prompt.md into ChatGPT and replace ai_tailoring.json for a stronger human-reviewed version.",
            "Review every statement for accuracy before submitting.",
        ],
        "missing_info": [],
    }


def set_default_doc_style(document: Document, font_name: str = "Arial", font_size: int = 11) -> None:
    section = document.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.7)
    section.right_margin = Inches(0.7)

    for style_name in ["Normal", "Title", "Heading 1", "Heading 2"]:
        style = document.styles[style_name]
        style.font.name = font_name
        style.font.size = Pt(font_size)

    normal = document.styles["Normal"].paragraph_format
    normal.space_before = Pt(0)
    normal.space_after = Pt(3)
    normal.line_spacing = 1


def add_text(document: Document, text: str, bold: bool = False, center: bool = False):
    paragraph = document.add_paragraph()
    if center:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run(text)
    run.bold = bold
    return paragraph


def add_bullet(document: Document, text: str) -> None:
    document.add_paragraph(text, style="List Bullet")


def write_tailored_resume_docx(job_dir: Path, data: dict) -> Path:
    resume = data.get("resume", {})
    document = Document()
    set_default_doc_style(document)

    add_text(document, DEFAULT_APPLICANT_NAME, bold=True, center=True)
    add_text(document, DEFAULT_APPLICANT_CONTACT, center=True)
    add_text(document, "")

    if resume.get("profile"):
        add_text(document, "PROFILE", bold=True)
        add_text(document, resume["profile"])

    if resume.get("skills"):
        add_text(document, "SKILLS", bold=True)
        add_text(document, " | ".join(resume["skills"]))

    if resume.get("experience"):
        add_text(document, "PROFESSIONAL EXPERIENCE", bold=True)
        for item in resume["experience"]:
            heading = f"{item.get('organization', '')}: {item.get('role', '')}"
            if item.get("date_range"):
                heading += f"    {item['date_range']}"
            add_text(document, heading, bold=True)
            for bullet in item.get("bullets", []):
                add_bullet(document, bullet)

    if resume.get("projects"):
        add_text(document, "PROJECTS / ACHIEVEMENTS", bold=True)
        for item in resume["projects"]:
            heading = item.get("name", "")
            if item.get("date_range"):
                heading += f"    {item['date_range']}"
            add_text(document, heading, bold=True)
            for bullet in item.get("bullets", []):
                add_bullet(document, bullet)

    output_path = job_dir / "tailored_resume_ai.docx"
    document.save(output_path)
    return output_path


def get_soq_font(job_data: dict) -> tuple[str, int]:
    soq_format = job_data.get("soq_format", {})
    font_name = soq_format.get("font") or "Arial"
    font_size = 12
    match = re.search(r"\d+", soq_format.get("font_size") or "")
    if match:
        font_size = int(match.group(0))
    return font_name, font_size


def write_ai_soq_files(job_dir: Path, data: dict) -> tuple[Path, Path]:
    job_data = load_json(job_dir / "job_data.json")
    soq_format = job_data.get("soq_format", {})
    answers = data.get("soq", {}).get("answers", [])

    text_lines = [
        "STATEMENT OF QUALIFICATIONS - AI REVIEW DRAFT",
        "",
        f"Job Title: {job_data.get('title', 'Unknown')}",
        f"Department: {job_data.get('department', 'Unknown')}",
        f"Job ID: {job_data.get('job_id', 'Unknown')}",
        f"Format: {soq_format.get('summary', 'None detected')}",
        "",
    ]

    for index, item in enumerate(answers, start=1):
        text_lines.append(item.get("question", f"Question {index}"))
        text_lines.append("")
        text_lines.append(item.get("answer", ""))
        text_lines.append("")
        text_lines.append("-" * 80)
        text_lines.append("")

    text_path = job_dir / "soq_ai_draft.txt"
    text_path.write_text("\n".join(text_lines), encoding="utf-8")

    font_name, font_size = get_soq_font(job_data)
    document = Document()
    set_default_doc_style(document, font_name=font_name, font_size=font_size)
    if soq_format.get("margins") == "1-inch margins":
        section = document.sections[0]
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)

    add_text(document, "Statement of Qualifications", bold=True, center=True)
    add_text(document, "")

    if "name" in soq_format.get("required_header", []):
        add_text(document, f"Name: {DEFAULT_APPLICANT_NAME}")
    if "job control number" in soq_format.get("required_header", []):
        add_text(document, f"Job Control Number: {job_data.get('job_id', 'Unknown')}")
    if "position number" in soq_format.get("required_header", []):
        add_text(document, "Position Number: [enter position number]")
    if soq_format.get("required_header"):
        add_text(document, "")

    must_include_question = soq_format.get("must_include_full_question_text", False)
    must_number = soq_format.get("must_number_responses", False)
    for index, item in enumerate(answers, start=1):
        question = item.get("question", f"Question {index}")
        if must_include_question:
            label = question
        elif must_number:
            label = f"{index}."
        else:
            label = f"Question {index}"
        add_text(document, label, bold=True)
        add_text(document, item.get("answer", ""))
        add_text(document, "")

    docx_path = job_dir / "soq_ai_draft.docx"
    document.save(docx_path)
    return text_path, docx_path


def write_review_notes(job_dir: Path, data: dict) -> Path:
    lines = ["# AI Tailoring Review", ""]
    lines.append("## Review Notes")
    for note in data.get("review_notes", []):
        lines.append(f"- {note}")
    lines.append("")
    lines.append("## Missing Info")
    for item in data.get("missing_info", []):
        lines.append(f"- {item}")

    output_path = job_dir / "ai_review_notes.md"
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def render_ai_outputs(job_dir: Path, data: dict) -> None:
    resume_docx = write_tailored_resume_docx(job_dir, data)
    soq_txt, soq_docx = write_ai_soq_files(job_dir, data)
    notes_path = write_review_notes(job_dir, data)

    print(f"Saved tailored resume: {resume_docx}")
    print(f"Saved AI SOQ text: {soq_txt}")
    print(f"Saved AI SOQ Word doc: {soq_docx}")
    print(f"Saved review notes: {notes_path}")


def run_ai_tailor(job_dir: Path, resume_path: Path, model: str, dry_run: bool) -> None:
    prompt = build_ai_prompt(job_dir, resume_path)
    prompt_path = job_dir / "ai_tailoring_prompt.md"
    prompt_path.write_text(prompt, encoding="utf-8")
    print(f"Saved AI prompt packet: {prompt_path}")

    if dry_run:
        print("Dry run only. No API call made.")
        return

    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is not set. Add it to your environment or .env, then rerun this command.")
        return

    data = call_openai(prompt, model)
    (job_dir / "ai_tailoring.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    print(f"Saved AI tailoring JSON: {job_dir / 'ai_tailoring.json'}")
    render_ai_outputs(job_dir, data)


def run_render_only(job_dir: Path, ai_json_path: Optional[Path]) -> None:
    if ai_json_path is None:
        ai_json_path = job_dir / "ai_tailoring.json"

    if not ai_json_path.exists():
        raise FileNotFoundError(
            f"Missing AI JSON file: {ai_json_path}. Save the ChatGPT response there first."
        )

    raw_text = ai_json_path.read_text(encoding="utf-8")
    data = extract_json(raw_text)
    normalized_path = job_dir / "ai_tailoring.json"
    normalized_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Loaded AI tailoring JSON: {ai_json_path}")
    print(f"Normalized AI tailoring JSON: {normalized_path}")
    render_ai_outputs(job_dir, data)


def run_seed_current(job_dir: Path, resume_path: Path) -> None:
    data = build_seed_tailoring(job_dir, resume_path)
    output_path = job_dir / "ai_tailoring.json"
    output_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Seeded AI tailoring JSON from current outputs: {output_path}")
    render_ai_outputs(job_dir, data)


def parse_args(argv: list[str]) -> tuple[Path, Path, str, bool, bool, bool, Optional[Path]]:
    if len(argv) < 2:
        print(
            "Usage: python ai_tailor.py <job_folder> [resume_docx] "
            "[--model MODEL] [--dry-run] [--render-only] [--seed-current] [--json PATH]"
        )
        sys.exit(1)

    job_dir = Path(argv[1]).expanduser()
    resume_path = DEFAULT_RESUME
    model = os.getenv("OPENAI_MODEL", DEFAULT_MODEL)
    dry_run = False
    render_only = False
    seed_current = False
    ai_json_path = None

    i = 2
    while i < len(argv):
        arg = argv[i]
        if arg == "--dry-run":
            dry_run = True
            i += 1
        elif arg == "--render-only":
            render_only = True
            i += 1
        elif arg == "--seed-current":
            seed_current = True
            i += 1
        elif arg == "--json":
            if i + 1 >= len(argv):
                raise ValueError("--json requires a file path")
            ai_json_path = Path(argv[i + 1]).expanduser()
            i += 2
        elif arg == "--model":
            if i + 1 >= len(argv):
                raise ValueError("--model requires a model name")
            model = argv[i + 1]
            i += 2
        else:
            resume_path = Path(arg).expanduser()
            i += 1

    return job_dir, resume_path, model, dry_run, render_only, seed_current, ai_json_path


def main() -> None:
    job_dir, resume_path, model, dry_run, render_only, seed_current, ai_json_path = parse_args(sys.argv)
    if seed_current:
        run_seed_current(job_dir, resume_path)
        return

    if render_only:
        run_render_only(job_dir, ai_json_path)
        return

    run_ai_tailor(job_dir, resume_path, model, dry_run)


if __name__ == "__main__":
    main()
