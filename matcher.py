import json
import re
import sys
from pathlib import Path

DATA_FILE = Path("data/experience_bank.json")

PRIORITY_SKILLS = {
    "finance": 5, "fiscal": 5, "budget": 5, "analysis": 5, "analytical": 5,
    "data": 5, "dataset": 5, "dashboard": 5, "metrics": 5, "reporting": 5,
    "excel": 5, "sql": 5, "python": 5, "research": 4, "documentation": 4,
    "evaluation": 4, "evaluate": 4, "program": 4, "effectiveness": 4,
    "organization": 2, "communication": 2, "teamwork": 2, "deadline": 2,
    "time management": 2, "customer service": 1
}

CATEGORY_BOOST = {
    "internship": 4,
    "project": 4,
    "award_project": 4,
    "machine_learning_project": 4,
    "education_work": 3,
    "customer_service": 0
}


def load_experience_bank() -> dict:
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_job_data(job_dir: Path) -> dict:
    file = job_dir / "job_data.json"
    if not file.exists():
        raise FileNotFoundError(f"Missing job_data.json in {job_dir}")
    return json.loads(file.read_text(encoding="utf-8"))


def load_job_text(job_dir: Path) -> str:
    raw_file = job_dir / "raw_text.txt"
    if not raw_file.exists():
        raise FileNotFoundError(f"Missing raw_text.txt in {job_dir}")
    return raw_file.read_text(encoding="utf-8")


def tokenize(text: str) -> list[str]:
    text = text.lower()
    return re.findall(r"\b[a-zA-Z][a-zA-Z0-9+#.-]*\b", text)


def get_match_tags(matched_skills: list[str]) -> list[str]:
    tag_map = {
        "python": "programming",
        "sql": "data querying",
        "excel": "spreadsheet analysis",
        "dashboard": "dashboards",
        "metrics": "analytics",
        "documentation": "documentation",
        "research": "research",
        "reporting": "reporting",
        "data": "data prep",
        "evaluation": "evaluation",
        "program": "program analysis",
        "finance": "finance",
        "fiscal": "finance"
    }

    tags = []
    for skill in matched_skills:
        if skill in tag_map:
            tags.append(tag_map[skill])

    return sorted(list(set(tags)))


def score_experience(job_text: str, exp: dict) -> tuple[int, list[str]]:
    job_text_lower = job_text.lower()
    score = 0
    matched_skills = []

    for skill in exp.get("skills", []):
        skill_lower = skill.lower()
        if skill_lower in job_text_lower:
            score += PRIORITY_SKILLS.get(skill_lower, 1)
            matched_skills.append(skill_lower)

    for bullet in exp.get("bullets", []):
        bullet_words = tokenize(bullet)
        for word in bullet_words:
            if len(word) > 4 and word in job_text_lower:
                score += 1

    category = exp.get("category", "").lower()
    score += CATEGORY_BOOST.get(category, 0)

    return score, sorted(list(set(matched_skills)))


def save_outputs(job_dir: Path, ranked_items: list[dict]) -> None:
    matched_json_path = job_dir / "matched_items.json"
    matched_json_path.write_text(json.dumps(ranked_items, indent=2), encoding="utf-8")

    lines = ["TAILORED RESUME BULLET SUGGESTIONS", ""]
    for item in ranked_items:
        lines.append(
            f"ITEM: {item['item_title']} | {item['organization']} | MATCH SCORE: {item['match_score']}"
        )
        lines.append(f"TAGS: {', '.join(item['tags']) if item['tags'] else 'None'}")
        lines.append(f"MATCHED SKILLS: {', '.join(item['matched_skills']) if item['matched_skills'] else 'None'}")
        for bullet in item["bullets"]:
            lines.append(f"- {bullet}")
        lines.append("")

    (job_dir / "tailored_resume_bullets.txt").write_text("\n".join(lines), encoding="utf-8")


def update_status(job_dir: Path, status: str) -> None:
    job_data = load_job_data(job_dir)
    job_data["status"] = status
    (job_dir / "job_data.json").write_text(json.dumps(job_data, indent=2), encoding="utf-8")


def process_job_folder(job_dir: Path) -> None:
    bank = load_experience_bank()
    job_text = load_job_text(job_dir)

    all_items = bank.get("experience", []) + bank.get("projects", [])
    scored_items = []

    for item in all_items:
        score, matched_skills = score_experience(job_text, item)
        if score <= 0:
            continue

        title = item.get("role", item.get("name", "Unknown"))
        organization = item.get("organization", "Project")
        tags = get_match_tags(matched_skills)

        scored_items.append({
            "item_title": title,
            "organization": organization,
            "category": item.get("category", ""),
            "match_score": score,
            "matched_skills": matched_skills,
            "tags": tags,
            "bullets": item.get("bullets", [])
        })

    scored_items.sort(key=lambda x: x["match_score"], reverse=True)
    top_matches = scored_items[:3]

    save_outputs(job_dir, top_matches)
    update_status(job_dir, "matched")

    print(f"Saved matched items to: {job_dir / 'matched_items.json'}")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python matcher.py <job_folder_path>")
        sys.exit(1)

    job_dir = Path(sys.argv[1])
    if not job_dir.exists():
        print(f"Job folder does not exist: {job_dir}")
        sys.exit(1)

    process_job_folder(job_dir)


if __name__ == "__main__":
    main()