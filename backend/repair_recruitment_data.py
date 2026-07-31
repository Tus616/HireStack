import argparse
import asyncio
from datetime import datetime, timezone
from typing import Any, Dict

from backend.services.database import DatabaseService


PLACEHOLDER_NAMES = {"resume playground candidate", "unknown candidate", "test candidate"}
PLACEHOLDER_EMAILS = {"candidate@example.com"}


def text(value: Any) -> str:
    return str(value or "").strip()


def is_placeholder_application(app: Dict[str, Any]) -> bool:
    snapshot = app.get("candidate_snapshot") or {}
    name = text(snapshot.get("name") or app.get("candidate_name_snapshot")).lower()
    email = text(snapshot.get("email") or app.get("candidate_email_snapshot")).lower()
    return name in PLACEHOLDER_NAMES or email in PLACEHOLDER_EMAILS or app.get("source") == "playground"


def public_id(doc: Dict[str, Any]) -> str:
    return str(doc.get("_id") or doc.get("id") or "")


def profile_snapshot(user: Dict[str, Any]) -> Dict[str, Any]:
    settings = user.get("candidate_settings") or {}
    profile = settings.get("profile") or {}
    account = settings.get("account") or {}
    email = text(account.get("email") or user.get("email")).lower()
    name = (
        text(profile.get("full_name"))
        or text(profile.get("display_name"))
        or text(user.get("display_name"))
        or (email.split("@", 1)[0].replace(".", " ").replace("_", " ").title() if email else "")
    )
    return {
        "name": name,
        "email": email,
        "phone": profile.get("phone_number"),
        "location": profile.get("location"),
        "headline": profile.get("professional_headline"),
        "skills": profile.get("skills") or [],
    }


async def repair(apply: bool) -> Dict[str, int]:
    service = DatabaseService()
    await service.connect()
    service.require_ready()
    db = service.db
    counts = {"examined": 0, "repairable": 0, "archivable": 0, "repaired": 0, "archived": 0}
    now = datetime.now(timezone.utc)
    try:
        cursor = db.recruitment_applications.find({})
        async for app in cursor:
            counts["examined"] += 1
            if not is_placeholder_application(app):
                continue
            owner_uid = app.get("candidate_owner_uid")
            user = await db.app_users.find_one({"firebase_uid": owner_uid}) if owner_uid else None
            if user:
                counts["repairable"] += 1
                snapshot = profile_snapshot(user)
                if apply:
                    await db.recruitment_applications.update_one(
                        {"_id": app["_id"]},
                        {
                            "$set": {
                                "candidate_snapshot": snapshot,
                                "candidate_name_snapshot": snapshot.get("name"),
                                "candidate_email_snapshot": snapshot.get("email"),
                                "candidate_phone_snapshot": snapshot.get("phone"),
                                "candidate_location_snapshot": snapshot.get("location"),
                                "candidate_headline_snapshot": snapshot.get("headline"),
                                "identity_repaired_at": now,
                                "identity_repair_note": "Repaired from authenticated candidate profile/account.",
                            }
                        },
                    )
                    counts["repaired"] += 1
                continue
            counts["archivable"] += 1
            if apply:
                application_id = public_id(app)
                await db.recruitment_applications.update_one(
                    {"_id": app["_id"]},
                    {"$set": {"archived_synthetic": True, "archived_at": now, "archive_reason": "Strong placeholder/playground identity evidence and no candidate owner."}},
                )
                for collection_name in ("recruitment_interviews", "recruitment_messages", "recruitment_offers"):
                    await getattr(db, collection_name).update_many(
                        {"application_id": application_id},
                        {"$set": {"archived_synthetic": True, "archived_at": now, "archive_reason": "Parent application archived as synthetic placeholder."}},
                    )
                counts["archived"] += 1
        return counts
    finally:
        if service.client:
            service.client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dry-run or apply safe repair for placeholder recruitment applications.")
    parser.add_argument("--apply", action="store_true", help="Apply repairs/archive operations. Omit for dry-run.")
    args = parser.parse_args()
    counts = asyncio.run(repair(args.apply))
    mode = "APPLY" if args.apply else "DRY_RUN"
    print({"mode": mode, **counts})


if __name__ == "__main__":
    main()
