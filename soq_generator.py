import json
import re
import sys
from pathlib import Path


def load_json(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def update_status(job_dir: Path, status: str) -> None:
    job_data_path = job_dir / "job_data.json"
    job_data = load_json(job_data_path)
    job_data["status"] = status
    job_data_path.write_text(json.dumps(job_data, indent=2), encoding="utf-8")


def keyword_overlap_score(question: str, item: dict) -> int:
    question_lower = question.lower()
    score = 0

    keyword_weights = {
        "team": 3,
        "collaborative": 3,
        "coworkers": 3,
        "stakeholders": 3,
        "leadership": 3,
        "management": 3,
        "research": 4,
        "analyze": 4,
        "analysis": 4,
        "data": 4,
        "program": 3,
        "evaluation": 4,
        "decision-making": 3,
        "process": 2,
        "improvement": 2,
        "financial": 4,
        "database": 4,
        "cost recovery": 5,
        "technical": 3,
        "customer service": 3,
        "organization": 2,
        "clerical": 2,
        "training": 2
    }

    text_to_search = " ".join([
        item.get("item_title", ""),
        item.get("organization", ""),
        " ".join(item.get("tags", [])),
        " ".join(item.get("matched_skills", [])),
        " ".join(item.get("bullets", [])),
        " ".join(item.get("rewritten_bullets", []))
    ]).lower()

    for keyword, weight in keyword_weights.items():
        if keyword in question_lower and keyword in text_to_search:
            score += weight

    return score


def choose_best_items_for_question(question: str, items: list[dict], top_n: int = 2) -> list[dict]:
    scored = []

    for item in items:
        score = keyword_overlap_score(question, item)
        scored.append((score, item))

    scored.sort(key=lambda x: x[0], reverse=True)

    best_items = [item for score, item in scored[:top_n] if score > 0]

    if not best_items:
        best_items = [item for _, item in scored[:top_n]]

    return best_items


def build_answer(question: str, items: list[dict]) -> str:
    question_lower = question.lower()
    selected_items = choose_best_items_for_question(question, items, top_n=2)

    intro_map = [
        (["team", "collaborative", "coworkers", "stakeholders"], "I have developed collaborative experience through both academic and professional settings."),
        (["research", "analysis", "data", "evaluation"], "I have built strong experience conducting research, analyzing data, and supporting decision-making through my academic projects and internship work."),
        (["financial", "database", "cost recovery", "fiscal", "budget"], "While my direct experience with formal financial systems is still developing, I have worked extensively with structured data, analysis, and documentation that required accuracy, organization, and careful interpretation."),
        (["customer service"], "I have developed customer service and communication skills through fast-paced, team-based work environments."),
        (["technical"], "I have built technical experience through coursework, tutoring, and project-based analytical work."),
        (["clerical", "organization"], "I have experience handling detailed tasks that require organization, consistency, and attention to detail.")
    ]

    intro = "My background has prepared me well for this area through a combination of internship, academic project, and hands-on work experience."

    for keywords, text in intro_map:
        if any(k in question_lower for k in keywords):
            intro = text
            break

    body_parts = []
    used_titles = set()

    for item in selected_items:
        title = item.get("item_title", "Unknown Role")
        org = item.get("organization", "Unknown Organization")
        rewritten = item.get("rewritten_bullets", [])
        original = item.get("bullets", [])

        bullet_source = rewritten if rewritten else original
        top_bullets = bullet_source[:2]

        if title in used_titles:
            continue
        used_titles.add(title)

        bullet_text = " ".join(top_bullets)

        sentence = f"In my role/project as {title} with {org}, {bullet_text.lower()}"
        if not sentence.endswith("."):
            sentence += "."
        body_parts.append(sentence)

    closing = "Overall, these experiences strengthened my ability to communicate clearly, stay organized, and contribute thoughtful analytical support in a professional setting."

    if any(k in question_lower for k in ["research", "analysis", "data", "evaluation"]):
        closing = "Overall, these experiences strengthened my ability to gather information, analyze findings, and support informed recommendations and program-oriented decision-making."

    elif any(k in question_lower for k in ["team", "collaborative", "stakeholders"]):
        closing = "Overall, these experiences strengthened my ability to work effectively with others, communicate across groups, and contribute to shared goals."

    elif any(k in question_lower for k in ["financial", "database", "cost recovery", "fiscal", "budget"]):
        closing = "Overall, these experiences strengthened my ability to work carefully with structured information, maintain accuracy, and support analytical tasks that require strong attention to detail."

    answer = f"{intro} {' '.join(body_parts)} {closing}"
    answer = re.sub(r"\s+", " ", answer).strip()

    return answer


def save_soq_draft(job_dir: Path, job_data: dict, soq_questions: list[str], items: list[dict]) -> None:
    lines = []
    lines.append("STATEMENT OF QUALIFICATIONS")
    lines.append("")
    lines.append(f"Job Title: {job_data.get('title', 'Unknown Title')}")
    lines.append(f"Department: {job_data.get('department', 'Unknown Department')}")
    lines.append(f"Job ID: {job_data.get('job_id', 'Unknown Job ID')}")
    lines.append("")

    for i, question in enumerate(soq_questions, start=1):
        lines.append(f"{question}")
        lines.append("")
        answer = build_answer(question, items)
        lines.append("Draft Answer:")
        lines.append(answer)
        lines.append("")
        lines.append("-" * 80)
        lines.append("")

    output_path = job_dir / "soq_draft.txt"
    output_path.write_text("\n".join(lines), encoding="utf-8")


def process_job_folder(job_dir: Path) -> None:
    job_data = load_json(job_dir / "job_data.json")

    rewritten_items_path = job_dir / "rewritten_items.json"
    matched_items_path = job_dir / "matched_items.json"

    if rewritten_items_path.exists():
        items = load_json(rewritten_items_path)
    elif matched_items_path.exists():
        items = load_json(matched_items_path)
    else:
        raise FileNotFoundError(f"Missing rewritten_items.json or matched_items.json in {job_dir}")

    soq_questions = job_data.get("soq_questions", [])

    if not soq_questions:
        print(f"No SOQ questions found for {job_dir.name}. Skipping SOQ draft.")
        return

    save_soq_draft(job_dir, job_data, soq_questions, items)
    update_status(job_dir, "soq_drafted")
    print(f"Saved SOQ draft to: {job_dir / 'soq_draft.txt'}")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python soq_generator.py <job_folder_path>")
        sys.exit(1)

    job_dir = Path(sys.argv[1])
    if not job_dir.exists():
        print(f"Job folder does not exist: {job_dir}")
        sys.exit(1)

    process_job_folder(job_dir)


if __name__ == "__main__":
    main()