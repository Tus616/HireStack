import argparse
import asyncio
from pathlib import Path
from typing import Any, Dict

from backend.config import settings
from backend.services.database import DatabaseService


def public_id(doc: Dict[str, Any]) -> str:
    return str(doc.get("_id") or doc.get("id") or "")


def settings_storage_root() -> Path:
    root = Path(settings.CANDIDATE_SETTINGS_STORAGE_DIR)
    if not root.is_absolute():
        root = Path(__file__).resolve().parent.parent / root
    return root


def application_resume_path(owner_uid: str, storage_key: str) -> Path:
    return settings_storage_root() / owner_uid / "application_resumes" / Path(storage_key).name


def classify_application(app: Dict[str, Any]) -> Dict[str, Any]:
    resume = app.get("application_resume") or {}
    owner_uid = app.get("candidate_owner_uid")
    storage_key = resume.get("storage_key")
    extracted_text = resume.get("extracted_plain_text") or resume.get("extracted_text_preview")
    status = resume.get("extraction_status") or resume.get("parsed_status")
    pdf_exists = False
    if owner_uid and storage_key:
        pdf_exists = application_resume_path(owner_uid, storage_key).is_file()
    if pdf_exists and not extracted_text:
        action = "RERUN_EXTRACTION"
    elif pdf_exists and extracted_text:
        action = "OK"
    elif extracted_text and not pdf_exists:
        action = "TEXT_ONLY_PDF_UNAVAILABLE"
    elif resume and not pdf_exists:
        action = "PDF_METADATA_FILE_MISSING"
    else:
        action = "UNAVAILABLE_RESUBMIT_REQUIRED"
    return {
        "application_id": public_id(app),
        "job_id": app.get("job_id"),
        "candidate_owner_uid_present": bool(owner_uid),
        "pdf_metadata_present": bool(resume),
        "pdf_file_exists": pdf_exists,
        "extracted_text_present": bool(extracted_text),
        "extraction_status": status,
        "recommended_action": action,
    }


async def dry_run() -> Dict[str, Any]:
    service = DatabaseService()
    await service.connect()
    service.require_ready()
    counts: Dict[str, int] = {}
    samples = []
    try:
        async for app in service.db.recruitment_applications.find({}):
            result = classify_application(app)
            action = result["recommended_action"]
            counts[action] = counts.get(action, 0) + 1
            if action != "OK" and len(samples) < 50:
                samples.append(result)
        return {"mode": "DRY_RUN", "counts": counts, "samples": samples}
    finally:
        if service.client:
            service.client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dry-run legacy application resume repair classification.")
    parser.add_argument("--apply", action="store_true", help="Reserved for future explicit repair; currently refused.")
    args = parser.parse_args()
    if args.apply:
        raise SystemExit("--apply is intentionally disabled. This utility is read-only and dry-run only.")
    print(asyncio.run(dry_run()))


if __name__ == "__main__":
    main()
