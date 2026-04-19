import json
import sys
from pathlib import Path

from document_generator import generate_soq_docx
from main import OUTPUT_DIR, extract_soq_format_requirements, extract_soq_questions
from soq_generator import process_job_folder


def refresh_job_folder(job_dir: Path) -> tuple[int, str]:
    raw_text_path = job_dir / "raw_text.txt"
    job_data_path = job_dir / "job_data.json"

    if not raw_text_path.exists():
        return 0, "skipped: missing raw_text.txt"

    if not job_data_path.exists():
        return 0, "skipped: missing job_data.json"

    raw_text = raw_text_path.read_text(encoding="utf-8")
    soq_questions, soq_block = extract_soq_questions(raw_text)
    soq_format = extract_soq_format_requirements(soq_block)

    job_data = json.loads(job_data_path.read_text(encoding="utf-8"))
    job_data["soq_questions"] = soq_questions
    job_data["soq_format"] = soq_format
    job_data["status"] = "scraped"
    job_data_path.write_text(json.dumps(job_data, indent=2), encoding="utf-8")

    debug_text = soq_block if soq_block else "NO SOQ BLOCK FOUND OR NO NUMBERED ITEMS EXTRACTED"
    (job_dir / "soq_debug_block.txt").write_text(debug_text, encoding="utf-8")

    if not soq_questions:
        return 0, "no SOQ questions found"

    try:
        process_job_folder(job_dir)
        generate_soq_docx(job_dir)
    except FileNotFoundError as exc:
        return len(soq_questions), f"questions refreshed, draft skipped: {exc}"

    return len(soq_questions), "SOQ and Word document refreshed"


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
        count, status = refresh_job_folder(job_dir)
        print(f"{job_dir.name}: {count} SOQ prompt(s) - {status}")


if __name__ == "__main__":
    main()
