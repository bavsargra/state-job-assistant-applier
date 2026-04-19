import json
import re
import sys
from pathlib import Path


def load_job_data(job_dir: Path) -> dict:
    file = job_dir / "job_data.json"
    if not file.exists():
        raise FileNotFoundError(f"Missing job_data.json in {job_dir}")
    return json.loads(file.read_text(encoding="utf-8"))


def load_matched_items(job_dir: Path) -> list[dict]:
    file = job_dir / "matched_items.json"
    if not file.exists():
        raise FileNotFoundError(f"Missing matched_items.json in {job_dir}")
    return json.loads(file.read_text(encoding="utf-8"))


def rewrite_bullet(bullet: str, job_keywords: list[str]) -> str:
    new_bullet = bullet.strip()
    keyword_set = {k.lower() for k in job_keywords}

    replacements = {
        "built": "Developed",
        "created": "Developed",
        "worked with": "Utilized",
        "cleaned": "Cleaned",
        "analyzed": "Analyzed",
        "supported": "Supported",
        "helped": "Assisted"
    }

    for old, new in replacements.items():
        new_bullet = re.sub(rf"\b{old}\b", new, new_bullet, flags=re.IGNORECASE)

    lower_bullet = new_bullet.lower()

    if (
        "evaluation" in keyword_set
        and "evaluation" not in lower_bullet
        and "data" in lower_bullet
    ):
        if new_bullet.endswith("."):
            new_bullet = new_bullet[:-1]
        new_bullet += " to support evaluation."

    elif (
        "reporting" in keyword_set
        and "reporting" not in lower_bullet
        and ("data" in lower_bullet or "analysis" in lower_bullet)
    ):
        if new_bullet.endswith("."):
            new_bullet = new_bullet[:-1]
        new_bullet += " and reporting."

    new_bullet = new_bullet.strip()
    if new_bullet:
        new_bullet = new_bullet[0].upper() + new_bullet[1:]

    return new_bullet


def save_outputs(job_dir: Path, rewritten_items: list[dict]) -> None:
    (job_dir / "rewritten_items.json").write_text(
        json.dumps(rewritten_items, indent=2),
        encoding="utf-8"
    )

    lines = ["TAILORED RESUME BULLETS - REWRITTEN VERSION", ""]
    for item in rewritten_items:
        lines.append(
            f"ITEM: {item['item_title']} | {item['organization']} | MATCH SCORE: {item['match_score']}"
        )
        lines.append(f"TAGS: {', '.join(item['tags']) if item['tags'] else 'None'}")
        for bullet in item["rewritten_bullets"]:
            lines.append(f"- {bullet}")
        lines.append("")

    (job_dir / "tailored_resume_rewritten.txt").write_text("\n".join(lines), encoding="utf-8")


def update_status(job_dir: Path, status: str) -> None:
    job_data = load_job_data(job_dir)
    job_data["status"] = status
    (job_dir / "job_data.json").write_text(json.dumps(job_data, indent=2), encoding="utf-8")


def process_job_folder(job_dir: Path) -> None:
    job_data = load_job_data(job_dir)
    matched_items = load_matched_items(job_dir)
    keywords = job_data.get("keywords", [])

    rewritten_items = []
    for item in matched_items:
        rewritten_bullets = [rewrite_bullet(b, keywords) for b in item.get("bullets", [])]

        rewritten_items.append({
            "item_title": item["item_title"],
            "organization": item["organization"],
            "match_score": item["match_score"],
            "tags": item.get("tags", []),
            "matched_skills": item.get("matched_skills", []),
            "original_bullets": item.get("bullets", []),
            "rewritten_bullets": rewritten_bullets
        })

    save_outputs(job_dir, rewritten_items)
    update_status(job_dir, "rewritten")

    print(f"Saved rewritten bullets to: {job_dir / 'tailored_resume_rewritten.txt'}")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python tailor_resume.py <job_folder_path>")
        sys.exit(1)

    job_dir = Path(sys.argv[1])
    if not job_dir.exists():
        print(f"Job folder does not exist: {job_dir}")
        sys.exit(1)

    process_job_folder(job_dir)


if __name__ == "__main__":
    main()