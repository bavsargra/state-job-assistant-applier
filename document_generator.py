import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from dotenv import load_dotenv

from main import OUTPUT_DIR


load_dotenv()

DEFAULT_FONT = "Arial"
DEFAULT_FONT_SIZE = 12
DEFAULT_APPLICANT_NAME = os.getenv("APPLICANT_NAME", "Applicant Name")


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def parse_font_size(font_size: Optional[str]) -> int:
    if not font_size:
        return DEFAULT_FONT_SIZE

    match = re.search(r"\d+", font_size)
    if not match:
        return DEFAULT_FONT_SIZE

    return int(match.group(0))


def apply_document_format(document: Document, soq_format: dict) -> tuple[str, int]:
    font_name = soq_format.get("font") or DEFAULT_FONT
    font_size = parse_font_size(soq_format.get("font_size"))

    section = document.sections[0]
    if soq_format.get("margins") == "1-inch margins":
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)

    styles = document.styles
    for style_name in ["Normal", "Title", "Heading 1", "Heading 2"]:
        style = styles[style_name]
        style.font.name = font_name
        style.font.size = Pt(font_size)

    normal = styles["Normal"].paragraph_format
    normal.space_before = Pt(0)
    normal.space_after = Pt(0)
    normal.line_spacing = 1

    return font_name, font_size


def add_paragraph(document: Document, text: str, bold: bool = False, align_center: bool = False):
    paragraph = document.add_paragraph()
    if align_center:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    run = paragraph.add_run(text)
    run.bold = bold
    return paragraph


def add_header_block(document: Document, job_data: dict) -> None:
    soq_format = job_data.get("soq_format", {})
    required_header = soq_format.get("required_header", [])

    if "Statement of Qualifications title" in required_header:
        add_paragraph(document, "Statement of Qualifications", bold=True, align_center=True)
        add_paragraph(document, "")

    if "name" in required_header:
        add_paragraph(document, f"Name: {DEFAULT_APPLICANT_NAME}")

    if "job control number" in required_header:
        add_paragraph(document, f"Job Control Number: {job_data.get('job_id', 'Unknown')}")

    if "position number" in required_header:
        add_paragraph(document, "Position Number: [enter position number]")

    if "document title" in required_header and "Statement of Qualifications title" not in required_header:
        add_paragraph(document, "Document Title: Statement of Qualifications")

    if required_header:
        add_paragraph(document, "")


def extract_answers_from_txt(soq_draft_path: Path) -> list[tuple[str, str]]:
    text = soq_draft_path.read_text(encoding="utf-8")
    sections = re.split(r"\n-{20,}\n", text)
    question_answers = []

    for section in sections:
        if "Draft Answer:" not in section:
            continue

        before, answer = section.split("Draft Answer:", 1)
        question_lines = [
            line.strip()
            for line in before.splitlines()
            if line.strip()
            and not line.startswith("STATEMENT OF QUALIFICATIONS")
            and not line.startswith("Job Title:")
            and not line.startswith("Department:")
            and not line.startswith("Job ID:")
        ]

        if not question_lines:
            continue

        question = question_lines[-1]
        answer = re.sub(r"\s+", " ", answer).strip()
        question_answers.append((question, answer))

    return question_answers


def add_question_answer(document: Document, index: int, question: str, answer: str, soq_format: dict) -> None:
    must_include_question = soq_format.get("must_include_full_question_text", False)
    must_number = soq_format.get("must_number_responses", False)

    if must_include_question:
        prompt = question
    elif must_number:
        prompt = f"{index}."
    else:
        prompt = f"Question {index}"

    add_paragraph(document, prompt, bold=True)
    add_paragraph(document, answer)
    add_paragraph(document, "")


def generate_soq_docx(job_dir: Path) -> Path:
    job_data = load_json(job_dir / "job_data.json")
    soq_draft_path = job_dir / "soq_draft.txt"

    if not soq_draft_path.exists():
        raise FileNotFoundError(f"Missing file: {soq_draft_path}")

    question_answers = extract_answers_from_txt(soq_draft_path)
    if not question_answers:
        raise ValueError(f"No SOQ draft answers found in {soq_draft_path}")

    document = Document()
    soq_format = job_data.get("soq_format", {})
    apply_document_format(document, soq_format)
    add_header_block(document, job_data)

    if not soq_format.get("required_header"):
        add_paragraph(document, "Statement of Qualifications", bold=True, align_center=True)
        add_paragraph(document, "")

    for index, (question, answer) in enumerate(question_answers, start=1):
        add_question_answer(document, index, question, answer, soq_format)

    output_path = job_dir / "soq_draft.docx"
    document.save(output_path)
    return output_path


def get_target_folders(args: list[str]) -> list[Path]:
    if args:
        return [Path(arg).expanduser() for arg in args]

    return sorted(path for path in OUTPUT_DIR.iterdir() if path.is_dir())


def main() -> None:
    target_folders = get_target_folders(sys.argv[1:])

    if not target_folders:
        print("No output folders found.")
        return

    for job_dir in target_folders:
        try:
            output_path = generate_soq_docx(job_dir)
        except (FileNotFoundError, ValueError) as exc:
            print(f"{job_dir.name}: skipped - {exc}")
            continue

        print(f"{job_dir.name}: saved {output_path}")


if __name__ == "__main__":
    main()
