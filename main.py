import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"
}

SOQ_START_MARKERS = [
    "statement of qualifications",
    "statement of qualifications (soq)",
    "statement of qualifications requirements",
    "supplemental questionnaire",
    "supplemental questionnaire (sq)",
    "special requirements",
    "please clearly number your responses",
    "must address the following",
    "responses must",
    "on no more than",
    "include number of each question",
    "each answer will be evaluated separately",
    "please attach your soq",
    "the soq serves as documentation",
    "when completing the soq",
    "written response to the soq",
    "your soq should address"
]

SOQ_STOP_MARKERS = [
    "application instructions",
    "required application package documents",
    "additional application information",
    "important information",
    "desirable qualifications",
    "benefits",
    "contact information",
    "equal opportunity employer",
    "application methods:",
    "print job",
    "save job",
    "back to top"
]

SOQ_HARD_STOP_MARKERS = [
    "background investigation",
    "background investigation requirement",
    "additional department information",
    "merit system principles",
    "recruitment survey",
    "real id",
    "please attach your soq to your application",
    "applications received without the soq",
    "note: resumes, letters, and other materials",
    "employment application (std. 678) instructions",
    "the department may require",
    "probation"
]


def fetch_html(url: str) -> str:
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    return response.text


def clean_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")

    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_") or "job"


def extract_jc_number(text: str) -> str:
    match = re.search(r"JC-(\d+)", text)
    if not match:
        raise ValueError("Could not find JC number in posting.")
    return match.group(1)


def build_print_url(jc_number: str) -> str:
    return f"https://calcareers.ca.gov/CalHrPublic/Jobs/JobPostingPrint.aspx?jcid={jc_number}"


def extract_title_and_metadata(cleaned_text: str, source_url: str, print_url: str) -> dict:
    lines = cleaned_text.splitlines()

    title = "Unknown Job"
    department = "Unknown Department"
    classification = "Unknown Classification"
    final_filing_date = "Unknown"
    location = "Unknown"
    job_id = "unknown_job"

    for i, line in enumerate(lines):
        if line.strip() == "Job Posting:" and i + 1 < len(lines):
            title = lines[i + 1].strip()

        if "JC-" in line:
            match = re.search(r"(JC-\d+)", line)
            if match:
                job_id = match.group(1)

        if line.strip() == "Classification:" and i + 1 < len(lines):
            classification = lines[i + 1].strip()

        if line.strip() == "Final Filing Date:" and i + 1 < len(lines):
            final_filing_date = lines[i + 1].strip()

        if line.strip() == "Work Location:" and i + 1 < len(lines):
            location = lines[i + 1].strip()

    try:
        job_posting_index = lines.index("Job Posting:")
        if job_posting_index + 2 < len(lines):
            department = lines[job_posting_index + 2].strip()
    except ValueError:
        pass

    return {
        "job_id": job_id,
        "title": title,
        "department": department,
        "classification": classification,
        "final_filing_date": final_filing_date,
        "location": location,
        "source_url": source_url,
        "print_url": print_url
    }


def extract_keywords(text: str, limit: int = 20) -> list[str]:
    target_words = [
    "python", "sql", "excel", "tableau", "analytics", "analysis",
    "reporting", "dashboard", "communication", "research", "data",
    "documentation", "statistics", "customer service", "project management",
    "compliance", "organization", "presentation", "stakeholder",
    "finance", "fiscal", "budget", "evaluation", "program",
    "collaborative", "team", "leadership", "decision-making",
    "process improvement", "technical", "clerical", "training",
    "position analysis", "resource strategy", "licensing",
    "database", "full cost recovery"
    ]   

    found = []
    lower_text = text.lower()

    for word in target_words:
        if word in lower_text:
            found.append(word)

    return found[:limit]


def detect_required_documents(text: str) -> list[str]:
    patterns = [
        "statement of qualifications",
        "soq",
        "supplemental questionnaire",
        "cover letter",
        "resume",
        "transcript",
        "writing sample",
        "std 678",
        "state application",
        "degree",
        "authorization to release information"
    ]

    found = []
    lower_text = text.lower()

    for pattern in patterns:
        if pattern in lower_text:
            found.append(pattern)

    return sorted(list(set(found)))


def extract_soq_candidates(text: str) -> list[str]:
    normalized = re.sub(r"\r", "", text)
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n+", "\n", normalized)

    start_matches = []
    for marker in SOQ_START_MARKERS:
        for match in re.finditer(re.escape(marker), normalized, flags=re.IGNORECASE):
            start_matches.append(match.start())

    start_matches = sorted(set(start_matches))
    candidates = []

    for start_idx in start_matches:
        block = normalized[start_idx:]

        stop_match = None
        for marker in SOQ_STOP_MARKERS:
            match = re.search(rf"\n{re.escape(marker)}\b", block, flags=re.IGNORECASE)
            if match:
                if stop_match is None or match.start() < stop_match.start():
                    stop_match = match

        if stop_match:
            block = block[:stop_match.start()]

        block = block.strip()
        if block:
            candidates.append(block)

    return candidates


def normalize_soq_lines(lines: list[str]) -> list[str]:
    normalized = []
    i = 0

    while i < len(lines):
        line = lines[i].strip()

        # CalCareers sometimes splits "1." across separate text nodes.
        if (
            re.fullmatch(r"(?:[1-9]|1\d|20)", line)
            and i + 2 < len(lines)
            and lines[i + 1].strip() == "."
        ):
            next_text = lines[i + 2].strip()
            normalized.append(f"{line}. {next_text}".strip())
            i += 3
            continue

        normalized.append(line)
        i += 1

    return normalized


def clean_question_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.?;:])", r"\1", text)
    return text


def compact_text(text: str) -> str:
    text = clean_question_text(text.replace("\n", " "))
    text = re.sub(r"\bb\s+e\s+n\s+o\b", "be no", text, flags=re.IGNORECASE)
    text = re.sub(r"\bn\s+o\b", "no", text, flags=re.IGNORECASE)
    return text


def is_instruction_or_format_line(line: str) -> bool:
    lower_line = line.lower()
    instruction_terms = [
        "require name",
        "require job control",
        "maximum number of pages",
        "arial font",
        "single spaced",
        "1-inch margins",
        "must be typed",
        "must title",
        "please see",
        "instructions below",
        "applications received",
        "cover letters and resumes",
        "do not take the place",
        "serves as documentation",
        "not a resume",
        "will not be considered",
        "include your full name",
        "no more than",
        "title the page"
    ]
    return any(term in lower_line for term in instruction_terms)


def looks_like_prompt(line: str) -> bool:
    lower_line = line.lower()
    prompt_starts = (
        "describe ",
        "provide ",
        "explain ",
        "what ",
        "how ",
        "tell us ",
        "based on ",
        "please describe "
    )
    return (
        len(line) >= 35
        and not is_instruction_or_format_line(line)
        and (
            lower_line.startswith(prompt_starts)
            or "?" in line
            or "including specific examples" in lower_line
            or "provide a specific example" in lower_line
        )
    )


def extract_area_prompts(lines: list[str]) -> list[str]:
    prompts = []

    for i, line in enumerate(lines):
        lower_line = line.lower()
        if "describe your experience in each of the following areas" not in lower_line:
            continue

        prefix = clean_question_text(line)
        areas = []

        for next_line in lines[i + 1:]:
            next_lower = next_line.lower()

            if any(stop in next_lower for stop in SOQ_STOP_MARKERS + SOQ_HARD_STOP_MARKERS):
                break
            if looks_like_prompt(next_line):
                break
            if is_instruction_or_format_line(next_line):
                continue
            if len(next_line) > 90 or next_line.endswith("."):
                break

            areas.append(next_line)

        for index, area in enumerate(areas, start=1):
            if area.lower().startswith("if your experience"):
                prompts.append(f"{index}. {clean_question_text(area)}")
            else:
                prompts.append(f"{index}. {prefix} {area}.")

        break

    return prompts


def extract_unnumbered_prompts(lines: list[str]) -> list[str]:
    prompts = []

    for line in lines:
        lower_line = line.lower()

        if any(stop in lower_line for stop in SOQ_STOP_MARKERS + SOQ_HARD_STOP_MARKERS):
            break
        if looks_like_prompt(line):
            prompts.append(clean_question_text(line))

    # Keep order while removing duplicates that can appear in print pages.
    unique_prompts = []
    seen = set()
    for prompt in prompts:
        key = prompt.lower()
        if key not in seen:
            unique_prompts.append(prompt)
            seen.add(key)

    return unique_prompts


def extract_soq_questions_from_block(soq_block: str) -> list[str]:
    if not soq_block:
        return []

    lines = normalize_soq_lines([line.strip() for line in soq_block.splitlines() if line.strip()])
    questions = []
    current_question = None

    def looks_like_header(line: str) -> bool:
        return line.isupper() and len(line) > 10 and line.lower() not in {
            "statement of qualifications",
            "supplemental questionnaire"
        }

    # PASS 1: line-based numbered questions/categories
    for line in lines:
        lower_line = line.lower()

        if any(stop in lower_line for stop in SOQ_STOP_MARKERS):
            break

        if any(stop in lower_line for stop in SOQ_HARD_STOP_MARKERS) or looks_like_header(line):
            if current_question:
                questions.append(current_question.strip())
                current_question = None
            break

        # Accept 1-20 with or without a space after the period.
        match = re.match(r"^(?:[1-9]|1\d|20)\.\s*(.+)", line)
        if match:
            if current_question:
                questions.append(clean_question_text(current_question))

            number = line.split(".", 1)[0]
            text = match.group(1).strip()
            current_question = f"{number}. {text}"
        elif current_question:
            current_question += " " + line

    if current_question:
        questions.append(clean_question_text(current_question))

    # If line-based extraction found enough, use it
    if len(questions) >= 2:
        return questions

    # PASS 2: inline numbered extraction fallback
    flat_block = " ".join(lines)
    flat_block = re.sub(r"\s+", " ", flat_block).strip()

    # Cut off obvious junk if it leaks in
    for marker in SOQ_HARD_STOP_MARKERS + SOQ_STOP_MARKERS:
        idx = flat_block.lower().find(marker.lower())
        if idx != -1:
            flat_block = flat_block[:idx].strip()
            break

    inline_matches = re.findall(
        r"((?:[1-9]|1\d|20)\.\s*.*?)(?=\s(?:[1-9]|1\d|20)\.\s*|$)",
        flat_block
    )

    inline_questions = []
    for q in inline_matches:
        q = clean_question_text(q)

        # Skip accidental junk
        if len(q) < 6:
            continue

        inline_questions.append(q)

    if len(inline_questions) > len(questions):
        return inline_questions

    # PASS 3: area-list prompts such as "Describe your experience in each..."
    area_prompts = extract_area_prompts(lines)
    if len(area_prompts) > len(questions):
        return area_prompts

    # PASS 4: unnumbered SQ/SOQ prompts
    unnumbered_prompts = extract_unnumbered_prompts(lines)
    if len(unnumbered_prompts) > len(questions):
        return unnumbered_prompts

    # PASS 5: single-question fallback
    if not questions and not inline_questions:
        fallback_questions = []
        for line in lines:
            lower_line = line.lower()

            if any(stop in lower_line for stop in SOQ_HARD_STOP_MARKERS):
                break

            if "?" in line and len(line) > 20:
                fallback_questions.append(line.strip())

        if fallback_questions:
            fallback_questions.sort(key=len, reverse=True)
            return [fallback_questions[0]]

    return questions


def soq_candidate_score(block: str, questions: list[str]) -> tuple[int, int, int]:
    lower_block = block.lower()
    signal_terms = [
        "statement of qualifications",
        "supplemental questionnaire",
        "must address",
        "address the following",
        "numbered response",
        "directly answer",
        "following areas",
        "applications without",
        "will not be considered"
    ]
    signal_score = sum(1 for term in signal_terms if term in lower_block)
    return (len(questions), signal_score, -len(block))


def extract_soq_questions(text: str) -> tuple[list[str], str]:
    candidates = extract_soq_candidates(text)

    best_block = ""
    best_questions = []
    best_score = (-1, -1, 0)

    for block in candidates:
        questions = extract_soq_questions_from_block(block)
        score = soq_candidate_score(block, questions)
        if score > best_score:
            best_questions = questions
            best_block = block
            best_score = score

    return best_questions, best_block


def extract_soq_format_requirements(soq_block: str) -> dict:
    if not soq_block:
        return {
            "summary": "None detected",
            "page_limit": None,
            "font_size": None,
            "font": None,
            "spacing": None,
            "margins": None,
            "required_header": [],
            "must_number_responses": False,
            "must_include_full_question_text": False,
            "raw_instructions": ""
        }

    block = compact_text(soq_block)
    lower_block = block.lower()

    page_limit = None
    page_match = re.search(r"no more than\s+(?:one|two|three|\d+)\s+pages?", block, flags=re.IGNORECASE)
    if page_match:
        page_limit = page_match.group(0)
    else:
        page_match = re.search(r"maximum number of pages:\s*(\d+)", block, flags=re.IGNORECASE)
        if page_match:
            page_limit = f"{page_match.group(1)} pages"

    font_size = None
    font_size_match = re.search(r"(\d{1,2})[- ]?point", block, flags=re.IGNORECASE)
    if font_size_match:
        font_size = f"{font_size_match.group(1)}-point"

    font = None
    font_match = re.search(r"\b(Arial|Century Gothic|Times New Roman|Calibri)\b", block, flags=re.IGNORECASE)
    if font_match:
        font = font_match.group(1)

    spacing = None
    if re.search(r"single[- ]spaced|single spaced", lower_block):
        spacing = "single-spaced"
    elif re.search(r"double[- ]spaced|double spaced", lower_block):
        spacing = "double-spaced"

    margins = None
    margin_match = re.search(r"1[- ]inch margins?", block, flags=re.IGNORECASE)
    if margin_match:
        margins = "1-inch margins"

    required_header = []

    if "full name" in lower_block or "require name" in lower_block or "name on sq" in lower_block:
        required_header.append("name")

    if "job control number" in lower_block:
        required_header.append("job control number")

    if "position number" in lower_block:
        required_header.append("position number")

    if "document title" in lower_block:
        required_header.append("document title")

    if (
        "title the page" in lower_block
        or "document title" in lower_block
        or '"statement of qualifications" at the top' in lower_block
    ):
        required_header.append("Statement of Qualifications title")

    must_number_responses = any(
        term in lower_block
        for term in [
            "number each item",
            "number your responses",
            "numbered response",
            "include number of each question",
            "list the question"
        ]
    )

    must_include_full_question_text = any(
        term in lower_block
        for term in [
            "full text of each question",
            "list the question",
            "question, providing your answer below"
        ]
    )

    summary_parts = []
    for value in [page_limit, font_size, font, spacing, margins]:
        if value:
            summary_parts.append(value)

    if must_number_responses:
        summary_parts.append("number responses")

    if must_include_full_question_text:
        summary_parts.append("include full question text")

    if required_header:
        summary_parts.append("header: " + ", ".join(required_header))

    return {
        "summary": "; ".join(summary_parts) if summary_parts else "None detected",
        "page_limit": page_limit,
        "font_size": font_size,
        "font": font,
        "spacing": spacing,
        "margins": margins,
        "required_header": required_header,
        "must_number_responses": must_number_responses,
        "must_include_full_question_text": must_include_full_question_text,
        "raw_instructions": block[:1200]
    }


def summarize_text(text: str, max_lines: int = 50) -> str:
    lines = text.splitlines()

    priority_terms = [
        "job description",
        "duties",
        "desirable qualifications",
        "minimum qualifications",
        "required application package documents",
        "special requirements",
        "application instructions",
        "statement of qualifications",
        "who may apply",
        "working conditions"
    ]

    selected = []
    seen = set()

    for i, line in enumerate(lines):
        lower_line = line.lower()
        if any(term in lower_line for term in priority_terms):
            start = max(0, i)
            end = min(len(lines), i + 8)
            for j in range(start, end):
                if lines[j] not in seen:
                    selected.append(lines[j])
                    seen.add(lines[j])

    if not selected:
        selected = lines[:max_lines]

    return "\n".join(selected[:max_lines])


def save_job_output(source_url: str, print_url: str, cleaned_text: str) -> Path:
    metadata = extract_title_and_metadata(cleaned_text, source_url, print_url)

    folder_name = f"{slugify(metadata['job_id'])}_{slugify(metadata['title'])}"[:100]
    job_dir = OUTPUT_DIR / folder_name
    job_dir.mkdir(exist_ok=True)

    keywords = extract_keywords(cleaned_text)
    required_docs = detect_required_documents(cleaned_text)
    soq_questions, soq_block = extract_soq_questions(cleaned_text)
    soq_format = extract_soq_format_requirements(soq_block)
    summary = summarize_text(cleaned_text)

    job_data = {
        "job_id": metadata["job_id"],
        "title": metadata["title"],
        "department": metadata["department"],
        "classification": metadata["classification"],
        "final_filing_date": metadata["final_filing_date"],
        "location": metadata["location"],
        "source_url": source_url,
        "print_url": print_url,
        "keywords": keywords,
        "required_documents": required_docs,
        "soq_questions": soq_questions,
        "soq_format": soq_format,
        "status": "scraped"
    }

    (job_dir / "raw_text.txt").write_text(cleaned_text, encoding="utf-8")
    (job_dir / "soq_debug_block.txt").write_text(
        soq_block if soq_block else "NO SOQ BLOCK FOUND OR NO NUMBERED ITEMS EXTRACTED",
        encoding="utf-8"
    )
    (job_dir / "job_data.json").write_text(json.dumps(job_data, indent=2), encoding="utf-8")

    summary_text = f"""TITLE:
{metadata['title']}

JOB ID:
{metadata['job_id']}

DEPARTMENT:
{metadata['department']}

CLASSIFICATION:
{metadata['classification']}

LOCATION:
{metadata['location']}

FINAL FILING DATE:
{metadata['final_filing_date']}

SOURCE URL:
{source_url}

PRINT URL:
{print_url}

KEYWORDS:
{", ".join(keywords) if keywords else "None detected"}

REQUIRED DOCUMENTS:
{", ".join(required_docs) if required_docs else "None detected"}

SOQ QUESTIONS:
{chr(10).join(soq_questions) if soq_questions else "None detected"}

SOQ FORMAT:
{soq_format["summary"]}

SUMMARY:
{summary}
"""
    (job_dir / "summary.txt").write_text(summary_text, encoding="utf-8")

    return job_dir


def process_job_link(url: str) -> Path:
    original_html = fetch_html(url)
    original_text = clean_text(original_html)

    jc_number = extract_jc_number(original_text)
    print_url = build_print_url(jc_number)

    print_html = fetch_html(print_url)
    print_text = clean_text(print_html)

    return save_job_output(url, print_url, print_text)


def main() -> None:
    print("State Job Assistant")
    print("Paste job links one at a time. Type 'q' to quit.\n")

    while True:
        url = input("Enter a job posting URL: ").strip()

        if url.lower() == "q":
            print("Done.")
            break

        if not url.startswith("http"):
            print("Please enter a valid URL starting with http or https.")
            continue

        try:
            job_dir = process_job_link(url)
            print(f"Saved job data to: {job_dir}")
        except Exception as e:
            print(f"Error processing link: {e}")


if __name__ == "__main__":
    main()
