from pathlib import Path

from document_generator import generate_soq_docx
from main import process_job_link
from matcher import process_job_folder as match_job_folder
from tailor_resume import process_job_folder as rewrite_job_folder
from soq_generator import process_job_folder as generate_soq_for_job

LINKS_FILE = Path("data/job_links.txt")


def load_links() -> list[str]:
    if not LINKS_FILE.exists():
        raise FileNotFoundError(f"Missing {LINKS_FILE}")

    links = []
    for line in LINKS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and line.startswith("http"):
            links.append(line)

    return links


def main() -> None:
    links = load_links()

    if not links:
        print("No valid links found in data/job_links.txt")
        return

    print(f"Found {len(links)} job link(s).\n")

    for i, link in enumerate(links, start=1):
        print(f"[{i}/{len(links)}] Processing: {link}")

        try:
            job_dir = process_job_link(link)
            print(f"  Scraped -> {job_dir}")

            match_job_folder(job_dir)
            print("  Matched experience")

            rewrite_job_folder(job_dir)
            print("  Rewrote bullets\n")

            generate_soq_for_job(job_dir)
            print("  Generated SOQ draft\n")

            if (job_dir / "soq_draft.txt").exists():
                generate_soq_docx(job_dir)
                print("  Generated SOQ Word document\n")

        except Exception as e:
            print(f"  Error: {e}\n")


if __name__ == "__main__":
    main()
