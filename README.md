# State Job Assistant

Semi-automated workflow for California state job applications. The project can scrape CalCareers postings, extract job metadata, match experience-bank items to the posting, draft SOQ responses, generate Word documents, and create prompt packets for manual ChatGPT review.

## What It Does

- Scrapes CalCareers job links from `data/job_links.txt`.
- Extracts job metadata, keywords, required documents, SOQ questions, and SOQ formatting rules.
- Matches your experience bank to each job.
- Generates baseline resume bullets and SOQ drafts.
- Creates `.docx` SOQ documents using detected formatting such as font, size, margins, and numbered responses.
- Creates `ai_tailoring_prompt.md` files you can paste into ChatGPT.
- Renders ChatGPT JSON responses into `tailored_resume_ai.docx` and `soq_ai_draft.docx`.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cp data/experience_bank.example.json data/experience_bank.json
cp data/job_links.example.txt data/job_links.txt
```

Edit `.env`:

```bash
RESUME_PATH=/path/to/your/current_resume.docx
APPLICANT_NAME=Your Name
APPLICANT_CONTACT=City, State | email@example.com | phone | portfolio
```

The OpenAI API fields are optional. You can use the free/manual ChatGPT workflow without setting `OPENAI_API_KEY`.

## Main Workflow

1. Add CalCareers links to `data/job_links.txt`.
2. Run the batch pipeline:

   ```bash
   python batch_runner.py
   ```

3. Review each generated job folder in `outputs/`.
4. For a job you want to apply to, open `ai_tailoring_prompt.md` and paste it into ChatGPT.
5. Save ChatGPT's JSON response as `ai_tailoring.json` in the same job folder.
6. Render the final local Word docs:

   ```bash
   python ai_tailor.py outputs/<job_folder> --render-only
   ```

## Useful Commands

Refresh SOQ extraction and regenerate SOQ docs from saved raw text:

```bash
python refresh_soq.py
```

Generate prompt packets without using the paid API:

```bash
python ai_tailor.py outputs/<job_folder> --dry-run
```

Create local test docs from the current rule-based outputs:

```bash
python ai_tailor.py outputs/<job_folder> --seed-current
```

Regenerate baseline SOQ Word docs:

```bash
python document_generator.py
```

Optional paid API path:

```bash
python ai_tailor.py outputs/<job_folder>
```

That command requires `OPENAI_API_KEY` and may cost money.

## Output Files

- `job_data.json` - scraped job metadata, keywords, SOQ questions, and SOQ format.
- `summary.txt` - readable summary of the job posting.
- `matched_items.json` - experience-bank entries matched to the job.
- `rewritten_items.json` - rule-based tailored resume bullets.
- `soq_draft.txt` / `soq_draft.docx` - baseline SOQ draft.
- `ai_tailoring_prompt.md` - prompt packet to paste into ChatGPT.
- `ai_tailoring.json` - ChatGPT JSON response.
- `tailored_resume_ai.docx` - rendered tailored resume.
- `soq_ai_draft.txt` / `soq_ai_draft.docx` - rendered AI-assisted SOQ.
- `ai_review_notes.md` - notes and missing info from ChatGPT.

## Privacy

The repository ignores real applicant data and generated outputs by default:

- `.env`
- `data/experience_bank.json`
- `data/job_links.txt`
- `outputs/`
- `venv/`

Only example/template files are intended to be committed.

## Notes

- `--dry-run`, `--seed-current`, scraping, matching, and local `.docx` generation are free.
- Running `ai_tailor.py` without `--dry-run` or `--render-only` uses the OpenAI API and may cost money.
- Always manually review generated resume and SOQ docs before submitting.
