import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pymongo import ReturnDocument

from backend.models import AuthenticatedPrincipal, Candidate, Job, Ranking
from backend.services.database import DatabaseService, DatabaseUnavailableError


APPLICATION_STAGES = [
    "APPLIED",
    "AI_SCREENING",
    "SHORTLISTED",
    "INTERVIEW_SCHEDULED",
    "INTERVIEWED",
    "OFFERED",
    "SELECTED",
    "REJECTED",
    "WITHDRAWN",
]

TERMINAL_STAGES = {"SELECTED", "REJECTED", "WITHDRAWN"}
VALID_JOB_STATUS_TRANSITIONS = {
    "DRAFT": {"PUBLISHED", "ARCHIVED"},
    "PUBLISHED": {"PAUSED", "CLOSED"},
    "OPEN": {"PAUSED", "CLOSED"},
    "ACTIVE": {"PAUSED", "CLOSED"},
    "PAUSED": {"PUBLISHED", "CLOSED"},
    "CLOSED": {"PUBLISHED", "ARCHIVED"},
    "ARCHIVED": set(),
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def oid(value: str) -> Any:
    return ObjectId(value) if ObjectId.is_valid(value) else value


def public_id(doc: Dict[str, Any]) -> str:
    return str(doc.get("_id") or doc.get("id") or "")


def dt(value: Any) -> Optional[str]:
    if isinstance(value, datetime):
        return value.isoformat()
    return value


PLACEHOLDER_CANDIDATE_NAMES = {"resume playground candidate", "unknown candidate", "test candidate"}
PLACEHOLDER_CANDIDATE_EMAILS = {"candidate@example.com"}


class HRRecruitmentService:
    def __init__(self, db_service: DatabaseService):
        self.db_service = db_service

    @property
    def db(self):
        self.db_service.require_ready()
        return self.db_service.db

    def _hr_uid(self, principal: AuthenticatedPrincipal) -> str:
        if isinstance(principal, dict):
            return principal.get("uid") or principal.get("firebase_uid") or principal.get("sub") or "test-hr"
        return principal.uid

    async def _job_doc(self, hr_uid: str, job_id: str) -> Dict[str, Any]:
        doc = await self.db.jobs.find_one({"_id": oid(job_id), "owner_hr_uid": hr_uid})
        if not doc:
            raise LookupError("Job not found.")
        return doc

    async def _application_doc(self, hr_uid: str, job_id: str, application_id: str) -> Dict[str, Any]:
        doc = await self.db.recruitment_applications.find_one({
            "_id": oid(application_id),
            "job_id": job_id,
            "owner_hr_uid": hr_uid,
        })
        if not doc:
            raise LookupError("Application not found.")
        return doc

    async def _next_public_job_id(self) -> str:
        now = now_utc()
        counter = await self.db.hr_public_id_counters.find_one_and_update(
            {"_id": f"job:{now.year}"},
            {"$inc": {"seq": 1}, "$setOnInsert": {"created_at": now}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return f"RR-JOB-{now.year}-{int(counter.get('seq', 1)):06d}"

    async def _ensure_public_job_id(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        if doc.get("public_job_id"):
            doc["public_job_id"] = str(doc["public_job_id"]).upper()
            return doc
        public_job_id = await self._next_public_job_id()
        result = await self.db.jobs.update_one(
            {"_id": doc["_id"], "$or": [{"public_job_id": {"$exists": False}}, {"public_job_id": None}, {"public_job_id": ""}]},
            {"$set": {"public_job_id": public_job_id, "updated_at": doc.get("updated_at") or now_utc()}},
        )
        if getattr(result, "modified_count", 0) == 0:
            existing = await self.db.jobs.find_one({"_id": doc["_id"]})
            if existing and existing.get("public_job_id"):
                doc["public_job_id"] = str(existing["public_job_id"]).upper()
                return doc
        doc["public_job_id"] = public_job_id
        return doc

    def _clean_candidate_snapshot(self, snapshot: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        data = dict(snapshot or {})
        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip()
        if name.lower() in PLACEHOLDER_CANDIDATE_NAMES:
            data["name"] = "" if email.lower() in PLACEHOLDER_CANDIDATE_EMAILS else email
        if email.lower() in PLACEHOLDER_CANDIDATE_EMAILS:
            data["email"] = None
        data.pop("profile_picture_reference", None)
        return data

    async def _snapshot_from_candidate_owner(self, owner_uid: Optional[str]) -> Dict[str, Any]:
        if not owner_uid:
            return {}
        user = await self.db.app_users.find_one({"firebase_uid": owner_uid})
        if not user:
            return {}
        settings = user.get("candidate_settings") or {}
        profile = settings.get("profile") or {}
        account = settings.get("account") or {}
        email = (account.get("email") or user.get("email") or "").strip()
        name = (
            (profile.get("full_name") or "").strip()
            or (profile.get("display_name") or "").strip()
            or (user.get("display_name") or "").strip()
            or (email.split("@", 1)[0].replace(".", " ").replace("_", " ").title() if email else "")
        )
        if not name and not email:
            return {}
        return {
            "name": name,
            "email": email or None,
            "phone": profile.get("phone_number"),
            "location": profile.get("location"),
            "headline": profile.get("professional_headline"),
            "current_role_status": profile.get("current_role_status"),
            "education": [item for item in [profile.get("college_university"), profile.get("degree")] if item],
            "skills": profile.get("skills") or [],
        }

    def _snapshot_needs_repair(self, snapshot: Dict[str, Any]) -> bool:
        name = str(snapshot.get("name") or "").strip().lower()
        email = str(snapshot.get("email") or "").strip().lower()
        return name in PLACEHOLDER_CANDIDATE_NAMES or email in PLACEHOLDER_CANDIDATE_EMAILS or not name or not email

    def _is_synthetic_application(self, app: Dict[str, Any]) -> bool:
        snapshot = app.get("candidate_snapshot") or {}
        name = str(snapshot.get("name") or app.get("candidate_name_snapshot") or "").strip().lower()
        email = str(snapshot.get("email") or app.get("candidate_email_snapshot") or "").strip().lower()
        has_owner = bool(app.get("candidate_owner_uid") or app.get("candidate_profile_reference"))
        return bool(app.get("archived_synthetic")) or (not has_owner and (name in PLACEHOLDER_CANDIDATE_NAMES or email in PLACEHOLDER_CANDIDATE_EMAILS or app.get("source") == "playground"))

    def _candidate_owner_uid(self, principal: AuthenticatedPrincipal) -> str:
        if isinstance(principal, dict):
            return principal.get("uid") or principal.get("firebase_uid") or principal.get("sub") or ""
        return principal.uid

    def _candidate_profile_snapshot(
        self,
        principal: AuthenticatedPrincipal,
        candidate_settings: Optional[Any],
        candidate_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        profile = getattr(candidate_settings, "profile", None)
        account = getattr(candidate_settings, "account", None)
        email = str(getattr(account, "email", None) or getattr(principal, "email", None) or "").strip()
        display_name = (getattr(profile, "full_name", None) or getattr(profile, "display_name", None) or getattr(principal, "display_name", None) or "").strip()
        if not display_name and email:
            display_name = email.split("@", 1)[0].replace(".", " ").replace("_", " ").title()
        payload = candidate_payload or {}
        skills = list(getattr(profile, "skills", None) or payload.get("skills") or [])
        picture = getattr(candidate_settings, "profile_picture", None)
        return {
            "name": display_name,
            "email": email,
            "phone": getattr(profile, "phone_number", None),
            "location": getattr(profile, "location", None),
            "headline": getattr(profile, "professional_headline", None),
            "current_role_status": getattr(profile, "current_role_status", None),
            "education": [
                item
                for item in [
                    getattr(profile, "college_university", None),
                    getattr(profile, "degree", None),
                ]
                if item
            ],
            "skills": skills,
            "experience_years": payload.get("experience_years", 0),
            "profile_picture_reference": getattr(picture, "storage_key", None) if picture else None,
        }

    def _safe_resume(self, resume: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not isinstance(resume, dict):
            return None
        return {
            "original_filename": resume.get("original_filename"),
            "content_type": resume.get("content_type"),
            "size_bytes": resume.get("size_bytes"),
            "uploaded_at": dt(resume.get("uploaded_at")),
            "submitted_at": dt(resume.get("submitted_at")),
            "parsed_status": resume.get("parsed_status") or resume.get("extraction_status"),
            "extraction_status": resume.get("extraction_status") or resume.get("parsed_status"),
            "extraction_warnings": resume.get("extraction_warnings") or [],
            "parser_version": resume.get("parser_version"),
            "extracted_chars": resume.get("extracted_chars"),
            "extracted_text_preview": resume.get("extracted_text_preview") or (resume.get("extracted_plain_text") or "")[:2000],
            "extracted_structured_sections": resume.get("extracted_structured_sections") or {},
            "checksum_sha256": resume.get("checksum_sha256"),
        }

    def _safe_notification(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": item.get("notification_id") or public_id(item),
            "type": item.get("type"),
            "category": item.get("category"),
            "title": item.get("title"),
            "body": item.get("body"),
            "route": item.get("route"),
            "read_at": dt(item.get("read_at")),
            "archived_at": dt(item.get("archived_at")),
            "created_at": dt(item.get("created_at")),
            "metadata": item.get("metadata") or {},
            "related_resource_type": item.get("related_resource_type"),
            "related_resource_id": item.get("related_resource_id"),
        }

    def _public_candidate_application(self, app: Dict[str, Any], job: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        job_summary = app.get("job_snapshot") or app.get("job_summary") or {}
        if job:
            job_summary = {
                "id": public_id(job),
                "public_job_id": job.get("public_job_id"),
                "title": job.get("title"),
                "company": job.get("company") or job.get("owner_company"),
                "location": job.get("location"),
            }
        return {
            "id": public_id(app),
            "job": job_summary,
            "stage": app.get("stage", "APPLIED"),
            "submitted_at": dt(app.get("submitted_at") or app.get("applied_at") or app.get("created_at")),
            "updated_at": dt(app.get("updated_at")),
            "last_activity_at": dt(app.get("last_activity_at") or app.get("updated_at")),
            "candidate_snapshot": self._clean_candidate_snapshot(app.get("candidate_snapshot")),
            "application_resume": self._safe_resume(app.get("application_resume")),
            "ranking": self._safe_ranking(app),
            "interview_status": app.get("interview_status") or "NOT_SCHEDULED",
            "offer_status": app.get("offer_status"),
        }

    async def _create_candidate_notification(
        self,
        owner_uid: Optional[str],
        category: str,
        notification_type: str,
        title: str,
        body: str,
        route: str,
        event_key: str,
        metadata: Optional[Dict[str, Any]] = None,
        related_resource_type: str = "application",
        related_resource_id: str = "",
    ) -> None:
        if not owner_uid:
            return
        now = now_utc()
        doc = {
            "notification_id": f"ntf_{ObjectId()}",
            "owner_uid": owner_uid,
            "category": category,
            "type": notification_type,
            "title": title[:180],
            "body": body[:800],
            "route": route,
            "event_key": event_key,
            "related_resource_type": related_resource_type,
            "related_resource_id": related_resource_id,
            "metadata": metadata or {},
            "created_at": now,
            "read_at": None,
            "archived_at": None,
        }
        await self.db.candidate_notifications.update_one(
            {"owner_uid": owner_uid, "event_key": event_key},
            {"$setOnInsert": doc},
            upsert=True,
        )

    async def _create_hr_notification(
        self,
        owner_hr_uid: Optional[str],
        category: str,
        notification_type: str,
        title: str,
        body: str,
        route: str,
        event_key: str,
        metadata: Optional[Dict[str, Any]] = None,
        related_resource_type: str = "application",
        related_resource_id: str = "",
    ) -> None:
        if not owner_hr_uid:
            return
        now = now_utc()
        doc = {
            "notification_id": f"hr_ntf_{ObjectId()}",
            "owner_hr_uid": owner_hr_uid,
            "category": category,
            "type": notification_type,
            "title": title[:180],
            "body": body[:800],
            "route": route,
            "event_key": event_key,
            "related_resource_type": related_resource_type,
            "related_resource_id": related_resource_id,
            "metadata": metadata or {},
            "created_at": now,
            "read_at": None,
            "archived_at": None,
        }
        await self.db.hr_notifications.update_one(
            {"owner_hr_uid": owner_hr_uid, "event_key": event_key},
            {"$setOnInsert": doc},
            upsert=True,
        )

    async def _candidate_application_doc(self, owner_uid: str, application_id: str) -> Dict[str, Any]:
        doc = await self.db.recruitment_applications.find_one({"_id": oid(application_id), "candidate_owner_uid": owner_uid})
        if not doc:
            raise LookupError("Application not found.")
        return doc

    def _safe_job(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": public_id(doc),
            "public_job_id": doc.get("public_job_id"),
            "title": doc.get("title", ""),
            "department": doc.get("department"),
            "job_description": doc.get("job_description", ""),
            "required_skills": doc.get("required_skills") or [],
            "preferred_skills": doc.get("preferred_skills") or [],
            "experience_required_years": doc.get("experience_required_years", 0),
            "max_experience_years": doc.get("max_experience_years"),
            "education_requirements": doc.get("education_requirements"),
            "location": doc.get("location"),
            "work_mode": doc.get("work_mode"),
            "employment_type": doc.get("employment_type"),
            "salary_min": doc.get("salary_min"),
            "salary_max": doc.get("salary_max"),
            "currency": doc.get("currency"),
            "openings_count": doc.get("openings_count"),
            "application_deadline": dt(doc.get("application_deadline")),
            "hiring_manager": doc.get("hiring_manager"),
            "company": doc.get("company") or doc.get("owner_company"),
            "status": doc.get("status", "DRAFT"),
            "created_at": dt(doc.get("created_at")),
            "updated_at": dt(doc.get("updated_at")),
            "published_at": dt(doc.get("published_at")),
            "archived_at": dt(doc.get("archived_at")),
        }

    def _safe_candidate(self, doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if not doc:
            return {
                "id": "",
                "name": "Unknown candidate",
                "email": None,
                "phone": None,
                "skills": [],
                "experience_years": 0,
                "education": [],
                "work_history": [],
            }
        return {
            "id": public_id(doc),
            "name": doc.get("name", "Candidate"),
            "email": doc.get("email"),
            "phone": doc.get("phone"),
            "github_url": doc.get("github_url"),
            "portfolio_url": doc.get("portfolio_url"),
            "linkedin_url": doc.get("linkedin_url"),
            "skills": doc.get("skills") or [],
            "experience_years": doc.get("experience_years", 0),
            "education": doc.get("education") or [],
            "work_history": doc.get("work_history") or [],
            "resume_summary": (doc.get("resume_text") or "")[:1200],
        }

    def _safe_ranking(self, doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        ranking = doc.get("ranking") if doc else None
        if not ranking and doc:
            ranking = doc
        return {
            "final_score": (ranking or {}).get("final_score"),
            "rank_tier": (ranking or {}).get("rank_tier"),
            "confidence": (ranking or {}).get("confidence"),
            "reason": (ranking or {}).get("reason"),
        }

    async def create_application_from_evaluation(
        self,
        job_id: str,
        candidate_id: str,
        ranking: Optional[Ranking],
        result_state: Dict[str, Any],
        resume_filename: str = "",
        principal: Optional[AuthenticatedPrincipal] = None,
        candidate_settings: Optional[Any] = None,
        application_resume: Optional[Dict[str, Any]] = None,
    ) -> str:
        job = await self.db.jobs.find_one({"_id": oid(job_id)})
        if not job:
            raise LookupError("Job not found.")
        owner_hr_uid = job.get("owner_hr_uid")
        if not owner_hr_uid:
            return ""
        now = now_utc()
        ranking_payload = ranking.model_dump() if hasattr(ranking, "model_dump") else (ranking or {})
        candidate = result_state.get("candidate")
        candidate_payload = candidate.model_dump() if hasattr(candidate, "model_dump") else {}
        candidate_owner_uid = self._candidate_owner_uid(principal) if principal else ""
        candidate_snapshot = self._candidate_profile_snapshot(principal, candidate_settings, candidate_payload) if principal else {
            "name": candidate_payload.get("name"),
            "email": candidate_payload.get("email"),
            "experience_years": candidate_payload.get("experience_years"),
            "skills": candidate_payload.get("skills") or [],
        }
        job_snapshot = {
            "id": public_id(job),
            "public_job_id": job.get("public_job_id"),
            "title": job.get("title"),
            "company": job.get("company") or job.get("owner_company"),
            "location": job.get("location"),
        }
        app_doc = {
            "owner_hr_uid": owner_hr_uid,
            "job_id": job_id,
            "candidate_id": candidate_id,
            "candidate_owner_uid": candidate_owner_uid or None,
            "candidate_profile_reference": "app_users" if candidate_owner_uid else None,
            "stage": "AI_SCREENING",
            "candidate_name_snapshot": candidate_snapshot.get("name"),
            "candidate_email_snapshot": candidate_snapshot.get("email"),
            "candidate_phone_snapshot": candidate_snapshot.get("phone"),
            "candidate_location_snapshot": candidate_snapshot.get("location"),
            "candidate_headline_snapshot": candidate_snapshot.get("headline"),
            "candidate_profile_picture_reference": candidate_snapshot.get("profile_picture_reference"),
            "candidate_snapshot": candidate_snapshot,
            "job_snapshot": job_snapshot,
            "ranking": ranking_payload,
            "technical_evaluation": self._model_dump(result_state.get("technical_evaluation")),
            "verification_evaluation": self._model_dump(result_state.get("verification_evaluation")),
            "job_match_evaluation": self._model_dump(result_state.get("job_match_evaluation")),
            "resume_filename": resume_filename,
            "application_resume": application_resume or {},
            "submitted_at": now,
            "updated_at": now,
            "last_activity_at": now,
        }
        identity_filter = {"job_id": job_id, "candidate_owner_uid": candidate_owner_uid} if candidate_owner_uid else {"job_id": job_id, "candidate_id": candidate_id}
        result = await self.db.recruitment_applications.update_one(
            identity_filter,
            {"$set": app_doc, "$setOnInsert": {"created_at": now, "applied_at": now, "stage_history": []}},
            upsert=True,
        )
        existing = await self.db.recruitment_applications.find_one(identity_filter)
        application_id = str(existing["_id"])
        if result.upserted_id:
            await self._append_activity(owner_hr_uid, job_id, application_id, "APPLICATION_CREATED", "Application received and AI screening completed.")
            await self._append_stage_history(application_id, owner_hr_uid, None, "AI_SCREENING", "Initial AI screening completed.")
            await self._create_hr_notification(
                owner_hr_uid,
                "applications",
                "new_application",
                "New candidate application",
                f"{candidate_snapshot.get('name') or candidate_snapshot.get('email') or 'A candidate'} applied for {job_snapshot.get('title') or 'a role'}.",
                f"/hr/jobs/{job_id}/candidates/{application_id}",
                f"hr_application_created:{application_id}",
                {"application_id": application_id, "job_id": job_id, "public_job_id": job_snapshot.get("public_job_id")},
                "application",
                application_id,
            )
            await self._create_candidate_notification(
                candidate_owner_uid,
                "applications",
                "application_submitted",
                "Application submitted successfully",
                f"Your application for {job_snapshot.get('title') or 'this role'} was submitted.",
                f"/candidate/applications/{application_id}",
                f"application_submitted:{application_id}",
                {"application_id": application_id, "job_id": job_id, "public_job_id": job_snapshot.get("public_job_id")},
                "application",
                application_id,
            )
        return application_id

    @staticmethod
    def _model_dump(value: Any) -> Optional[Dict[str, Any]]:
        if hasattr(value, "model_dump"):
            return value.model_dump()
        return value if isinstance(value, dict) else None

    async def _append_stage_history(self, application_id: str, hr_uid: str, from_stage: Optional[str], to_stage: str, note: str = "") -> str:
        doc = {
            "application_id": application_id,
            "from_stage": from_stage,
            "to_stage": to_stage,
            "note": note,
            "changed_by_role": "hr",
            "changed_by": hr_uid,
            "changed_at": now_utc(),
        }
        result = await self.db.recruitment_stage_history.insert_one(doc)
        return str(result.inserted_id)

    async def _append_activity(self, hr_uid: str, job_id: str, application_id: str, activity_type: str, summary: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        await self.db.recruitment_activity_log.insert_one({
            "owner_hr_uid": hr_uid,
            "job_id": job_id,
            "application_id": application_id,
            "activity_type": activity_type,
            "summary": summary,
            "metadata": metadata or {},
            "created_at": now_utc(),
        })

    async def list_jobs(self, principal: AuthenticatedPrincipal, filters: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        query: Dict[str, Any] = {"owner_hr_uid": hr_uid}
        if filters.get("status"):
            query["status"] = filters["status"]
        else:
            query["status"] = {"$ne": "ARCHIVED"}
        if filters.get("search"):
            pattern = re.escape(filters["search"])
            query["$or"] = [
                {"title": {"$regex": pattern, "$options": "i"}},
                {"department": {"$regex": pattern, "$options": "i"}},
                {"location": {"$regex": pattern, "$options": "i"}},
            ]
        cursor = self.db.jobs.find(query).sort("updated_at", -1)
        jobs = []
        async for doc in cursor:
            doc = await self._ensure_public_job_id(doc)
            safe = self._safe_job(doc)
            metrics = await self.job_metrics(hr_uid, safe["id"])
            safe["metrics"] = metrics
            jobs.append(safe)
        return {"jobs": jobs, "count": len(jobs)}

    async def create_job(self, principal: AuthenticatedPrincipal, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        now = now_utc()
        status = (payload.get("status") or "DRAFT").upper()
        doc = self._job_payload(payload)
        doc.update({
            "public_job_id": await self._next_public_job_id(),
            "owner_hr_uid": hr_uid,
            "owner_company": payload.get("company"),
            "status": status,
            "created_at": now,
            "updated_at": now,
            "published_at": now if status in {"OPEN", "ACTIVE", "PUBLISHED"} else None,
            "status_history": [{"status": status, "changed_at": now, "changed_by": hr_uid, "note": "Job created."}],
        })
        result = await self.db.jobs.insert_one(doc)
        doc["_id"] = result.inserted_id
        return self._safe_job(doc)

    def _default_settings(self, principal: AuthenticatedPrincipal) -> Dict[str, Any]:
        email = principal.get("email") if isinstance(principal, dict) else principal.email
        display_name = principal.get("display_name") if isinstance(principal, dict) else principal.display_name
        photo_url = principal.get("photo_url") if isinstance(principal, dict) else principal.photo_url
        provider = principal.get("provider") if isinstance(principal, dict) else principal.provider
        role = principal.get("role", "hr") if isinstance(principal, dict) else principal.role
        email_verified = principal.get("email_verified", False) if isinstance(principal, dict) else principal.email_verified
        return {
            "profile": {
                "full_name": display_name or "",
                "display_name": display_name or "",
                "photo_url": photo_url or "",
                "profile_picture": None,
                "phone": "",
                "designation": "",
            },
            "organization": {
                "company_name": "",
                "company_website": "",
                "company_size": "",
                "industry": "",
                "headquarters": "",
                "company_description": "",
                "company_logo_url": "",
            },
            "preferences": {
                "default_interview_duration": 45,
                "default_interview_type": "Technical Interview",
                "default_work_mode": "Remote",
                "default_employment_type": "Full-time",
                "default_timezone": "Asia/Calcutta",
                "email_notifications": True,
                "in_app_notifications": True,
                "pipeline_default_view": "board",
            },
            "appearance": {
                "theme": "system",
                "sidebar_default": "expanded",
                "density": "comfortable",
            },
            "account": {
                "email": str(email) if email else None,
                "role": role,
                "email_verified": bool(email_verified),
                "auth_provider": provider,
            },
        }

    def _public_settings(self, principal: AuthenticatedPrincipal, doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        settings = self._default_settings(principal)
        if doc:
            for key in ("profile", "organization", "preferences", "appearance"):
                if isinstance(doc.get(key), dict):
                    settings[key].update(doc[key])
            if isinstance(doc.get("profile_picture"), dict):
                settings["profile"]["profile_picture"] = {
                    key: dt(value) for key, value in doc["profile_picture"].items() if key != "storage_key"
                }
            settings["updated_at"] = dt(doc.get("updated_at"))
        return settings

    async def get_settings(self, principal: AuthenticatedPrincipal) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        doc = await self.db.hr_settings.find_one({"owner_hr_uid": hr_uid})
        return self._public_settings(principal, doc)

    async def update_settings(self, principal: AuthenticatedPrincipal, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        now = now_utc()
        allowed = {"profile", "organization", "preferences", "appearance"}
        update = {key: payload.get(key) for key in allowed if isinstance(payload.get(key), dict)}
        update["updated_at"] = now
        await self.db.hr_settings.update_one(
            {"owner_hr_uid": hr_uid},
            {"$set": update, "$setOnInsert": {"owner_hr_uid": hr_uid, "created_at": now}},
            upsert=True,
        )
        profile = update.get("profile") or {}
        app_user_update = {"updated_at": now}
        if profile.get("display_name") or profile.get("full_name"):
            app_user_update["display_name"] = profile.get("display_name") or profile.get("full_name")
        if profile.get("photo_url"):
            app_user_update["photo_url"] = profile.get("photo_url")
        if len(app_user_update) > 1:
            await self.db.app_users.update_one({"firebase_uid": hr_uid}, {"$set": app_user_update})
        doc = await self.db.hr_settings.find_one({"owner_hr_uid": hr_uid})
        return self._public_settings(principal, doc)

    def _job_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "title": payload.get("title", "").strip(),
            "department": payload.get("department"),
            "job_description": payload.get("job_description") or payload.get("description") or "",
            "required_skills": payload.get("required_skills") or [],
            "preferred_skills": payload.get("preferred_skills") or [],
            "experience_required_years": float(payload.get("experience_required_years") or payload.get("minimum_experience") or 0),
            "max_experience_years": payload.get("max_experience_years"),
            "education_requirements": payload.get("education_requirements"),
            "location": payload.get("location"),
            "work_mode": payload.get("work_mode"),
            "employment_type": payload.get("employment_type"),
            "salary_min": payload.get("salary_min"),
            "salary_max": payload.get("salary_max"),
            "currency": payload.get("currency"),
            "openings_count": payload.get("openings_count"),
            "application_deadline": payload.get("application_deadline"),
            "hiring_manager": payload.get("hiring_manager"),
            "company": payload.get("company"),
        }

    async def get_job(self, principal: AuthenticatedPrincipal, job_id: str) -> Dict[str, Any]:
        doc = await self._ensure_public_job_id(await self._job_doc(self._hr_uid(principal), job_id))
        safe = self._safe_job(doc)
        safe["metrics"] = await self.job_metrics(self._hr_uid(principal), safe["id"])
        return safe

    async def update_job(self, principal: AuthenticatedPrincipal, job_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        current = await self._ensure_public_job_id(await self._job_doc(hr_uid, job_id))
        update = self._job_payload(payload)
        update.pop("public_job_id", None)
        if payload.get("status"):
            update["status"] = payload["status"].upper()
        if current.get("public_job_id"):
            update["public_job_id"] = current["public_job_id"]
        update["updated_at"] = now_utc()
        await self.db.jobs.update_one({"_id": oid(job_id), "owner_hr_uid": hr_uid}, {"$set": update})
        return await self.get_job(principal, job_id)

    async def set_job_status(self, principal: AuthenticatedPrincipal, job_id: str, status: str) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        job = await self._job_doc(hr_uid, job_id)
        status = status.upper()
        current = (job.get("status") or "DRAFT").upper()
        allowed = VALID_JOB_STATUS_TRANSITIONS.get(current, set())
        if status == current:
            raise ValueError(f"Job is already {status}.")
        if status not in allowed:
            raise ValueError(f"Cannot move job from {current} to {status}.")
        now = now_utc()
        await self.db.jobs.update_one(
            {"_id": oid(job_id), "owner_hr_uid": hr_uid},
            {"$set": {"status": status, "updated_at": now, "published_at": now if status == "PUBLISHED" else None},
             "$push": {"status_history": {"status": status, "changed_at": now, "changed_by": hr_uid}}},
        )
        return await self.get_job(principal, job_id)

    async def duplicate_job(self, principal: AuthenticatedPrincipal, job_id: str) -> Dict[str, Any]:
        original = await self._job_doc(self._hr_uid(principal), job_id)
        original.pop("_id", None)
        original["public_job_id"] = await self._next_public_job_id()
        original["title"] = f"{original.get('title', 'Job')} (Copy)"
        original["status"] = "DRAFT"
        original["created_at"] = now_utc()
        original["updated_at"] = now_utc()
        original["published_at"] = None
        result = await self.db.jobs.insert_one(original)
        original["_id"] = result.inserted_id
        return self._safe_job(original)

    async def delete_or_archive_job(self, principal: AuthenticatedPrincipal, job_id: str) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        job = await self._job_doc(hr_uid, job_id)
        applications = await self.db.recruitment_applications.find({"owner_hr_uid": hr_uid, "job_id": job_id}).to_list(length=10000)
        application_ids = [public_id(app) for app in applications]
        await self.db.recruitment_stage_history.delete_many({"application_id": {"$in": application_ids}})
        await self.db.recruitment_activity_log.delete_many({"owner_hr_uid": hr_uid, "job_id": job_id})
        await self.db.recruitment_notes.delete_many({"owner_hr_uid": hr_uid, "job_id": job_id})
        await self.db.recruitment_interviews.delete_many({"owner_hr_uid": hr_uid, "job_id": job_id})
        await self.db.recruitment_messages.delete_many({"owner_hr_uid": hr_uid, "job_id": job_id})
        offers = await self.db.recruitment_offers.find({"owner_hr_uid": hr_uid, "job_id": job_id}).to_list(length=10000)
        await self.db.recruitment_offer_versions.delete_many({"offer_id": {"$in": [public_id(offer) for offer in offers]}})
        await self.db.recruitment_offers.delete_many({"owner_hr_uid": hr_uid, "job_id": job_id})
        await self.db.recruitment_applications.delete_many({"owner_hr_uid": hr_uid, "job_id": job_id})
        result = await self.db.jobs.delete_one({"_id": job["_id"], "owner_hr_uid": hr_uid})
        if result.deleted_count != 1:
            raise LookupError("Job not found.")
        return {"success": True, "mode": "deleted", "applications_removed": len(application_ids)}

    async def job_metrics(self, hr_uid: str, job_id: str) -> Dict[str, Any]:
        apps = await self.db.recruitment_applications.find({"owner_hr_uid": hr_uid, "job_id": job_id}).to_list(length=5000)
        apps = [app for app in apps if not self._is_synthetic_application(app)]
        scores = [float((app.get("ranking") or {}).get("final_score")) for app in apps if (app.get("ranking") or {}).get("final_score") is not None]
        return {
            "total_applicants": len(apps),
            "shortlisted": sum(1 for app in apps if app.get("stage") == "SHORTLISTED"),
            "interviews": sum(1 for app in apps if app.get("stage") in {"INTERVIEW_SCHEDULED", "INTERVIEWED"}),
            "offers": sum(1 for app in apps if app.get("stage") == "OFFERED"),
            "selected": sum(1 for app in apps if app.get("stage") == "SELECTED"),
            "average_match_score": round(sum(scores) / len(scores), 1) if scores else None,
        }

    async def list_applications(self, principal: AuthenticatedPrincipal, job_id: str, filters: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        await self._job_doc(hr_uid, job_id)
        query: Dict[str, Any] = {"owner_hr_uid": hr_uid, "job_id": job_id}
        if filters.get("stage"):
            query["stage"] = filters["stage"]
        if filters.get("tier"):
            query["ranking.rank_tier"] = {"$regex": re.escape(filters["tier"]), "$options": "i"}
        if filters.get("min_score") is not None or filters.get("max_score") is not None:
            score_query = {}
            if filters.get("min_score") is not None:
                score_query["$gte"] = float(filters["min_score"])
            if filters.get("max_score") is not None:
                score_query["$lte"] = float(filters["max_score"])
            query["ranking.final_score"] = score_query
        apps = await self.db.recruitment_applications.find(query).sort(filters.get("sort") or "updated_at", -1).to_list(length=1000)
        apps = [app for app in apps if not self._is_synthetic_application(app)]
        items = []
        search = (filters.get("search") or "").lower()
        for app in apps:
            item = await self.application_summary(app)
            if search and search not in (item["candidate"].get("name") or "").lower() and search not in (item["candidate"].get("email") or "").lower():
                continue
            skills = filters.get("skills") or []
            if skills and not set(s.lower() for s in skills).issubset(set(s.lower() for s in item["candidate"].get("skills", []))):
                continue
            items.append(item)
        return {"applications": items, "count": len(items)}

    async def application_summary(self, app: Dict[str, Any]) -> Dict[str, Any]:
        candidate = await self.db.candidates.find_one({"_id": oid(app.get("candidate_id", ""))})
        snapshot = self._clean_candidate_snapshot(app.get("candidate_snapshot"))
        if self._snapshot_needs_repair(snapshot):
            owner_snapshot = await self._snapshot_from_candidate_owner(app.get("candidate_owner_uid"))
            if owner_snapshot:
                snapshot = owner_snapshot
        return {
            "id": public_id(app),
            "job_id": app.get("job_id"),
            "stage": app.get("stage", "APPLIED"),
            "candidate": snapshot if snapshot.get("name") or snapshot.get("email") else self._safe_candidate(candidate),
            "current_candidate": self._safe_candidate(candidate),
            "ranking": self._safe_ranking(app),
            "applied_at": dt(app.get("applied_at") or app.get("created_at")),
            "submitted_at": dt(app.get("submitted_at") or app.get("applied_at") or app.get("created_at")),
            "updated_at": dt(app.get("updated_at")),
            "last_activity_at": dt(app.get("last_activity_at") or app.get("updated_at")),
            "tags": app.get("tags") or [],
            "starred": bool(app.get("starred")),
            "interview_status": app.get("interview_status") or "NOT_SCHEDULED",
            "offer_status": app.get("offer_status"),
            "application_resume": self._safe_resume(app.get("application_resume")),
            "top_matched_skills": self._matched_skills(app)[:5],
        }

    def _matched_skills(self, app: Dict[str, Any]) -> List[str]:
        match = app.get("job_match_evaluation") or {}
        return [item.get("skill") for item in match.get("required_skills_match", []) if item.get("matched") and item.get("skill")]

    async def pipeline(self, principal: AuthenticatedPrincipal, job_id: Optional[str] = None) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        query: Dict[str, Any] = {"owner_hr_uid": hr_uid}
        if job_id:
            await self._job_doc(hr_uid, job_id)
            query["job_id"] = job_id
        else:
            active_jobs = await self.db.jobs.find({"owner_hr_uid": hr_uid, "status": {"$ne": "ARCHIVED"}}).to_list(length=5000)
            query["job_id"] = {"$in": [public_id(job) for job in active_jobs]}
        apps = await self.db.recruitment_applications.find(query).sort("updated_at", -1).to_list(length=2000)
        apps = [app for app in apps if not self._is_synthetic_application(app)]
        grouped = {stage: [] for stage in APPLICATION_STAGES}
        for app in apps:
            grouped.setdefault(app.get("stage", "APPLIED"), []).append(await self.application_summary(app))
        return {"stages": APPLICATION_STAGES, "columns": grouped}

    async def change_stage(self, principal: AuthenticatedPrincipal, job_id: str, application_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        app = await self._application_doc(hr_uid, job_id, application_id)
        to_stage = (payload.get("stage") or "").upper()
        if to_stage not in APPLICATION_STAGES:
            raise ValueError("Invalid application stage.")
        from_stage = app.get("stage", "APPLIED")
        if from_stage in TERMINAL_STAGES and to_stage != from_stage:
            raise PermissionError("Terminal applications cannot be moved without reopening support.")
        now = now_utc()
        await self.db.recruitment_applications.update_one(
            {"_id": app["_id"], "owner_hr_uid": hr_uid},
            {"$set": {"stage": to_stage, "stage_note": payload.get("note", ""), "updated_at": now, "last_activity_at": now}},
        )
        history_id = await self._append_stage_history(application_id, hr_uid, from_stage, to_stage, payload.get("note", ""))
        await self._append_activity(hr_uid, job_id, application_id, "STAGE_CHANGED", f"Stage changed from {from_stage} to {to_stage}.", {"note": payload.get("note", "")})
        updated = await self._application_doc(hr_uid, job_id, application_id)
        job = await self._ensure_public_job_id(await self._job_doc(hr_uid, job_id))
        await self._create_candidate_notification(
            updated.get("candidate_owner_uid"),
            "applications",
            "stage_changed",
            f"Application moved to {to_stage.replace('_', ' ').title()}",
            f"Your application for {job.get('title') or 'this role'} moved from {from_stage.replace('_', ' ').title()} to {to_stage.replace('_', ' ').title()}.",
            f"/candidate/applications/{application_id}",
            f"application:{application_id}:stage:{to_stage}:{history_id}",
            {"application_id": application_id, "job_id": job_id, "public_job_id": job.get("public_job_id"), "stage": to_stage},
            "application",
            application_id,
        )
        return await self.application_summary(updated)

    async def candidate_profile(self, principal: AuthenticatedPrincipal, job_id: str, application_id: str) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        job = await self._job_doc(hr_uid, job_id)
        app = await self._application_doc(hr_uid, job_id, application_id)
        candidate = await self.db.candidates.find_one({"_id": oid(app.get("candidate_id", ""))})
        history = await self.db.recruitment_stage_history.find({"application_id": application_id}).sort("changed_at", -1).to_list(length=100)
        activity = await self.db.recruitment_activity_log.find({"application_id": application_id, "owner_hr_uid": hr_uid}).sort("created_at", -1).to_list(length=100)
        notes = await self.db.recruitment_notes.find({"application_id": application_id, "owner_hr_uid": hr_uid}).sort("created_at", -1).to_list(length=100)
        interviews = await self.db.recruitment_interviews.find({"application_id": application_id, "owner_hr_uid": hr_uid, "is_deleted": {"$ne": True}}).sort("scheduled_start", -1).to_list(length=100)
        offers = await self.db.recruitment_offers.find({"application_id": application_id, "owner_hr_uid": hr_uid, "is_deleted": {"$ne": True}}).sort("updated_at", -1).to_list(length=20)
        return {
            "job": self._safe_job(job),
            "application": await self.application_summary(app),
            "candidate": (await self.application_summary(app)).get("candidate") or self._safe_candidate(candidate),
            "current_candidate": self._safe_candidate(candidate),
            "match_explanation": self.match_explanation(app, candidate, job),
            "stage_history": [self._public_history(item) for item in history],
            "activity": [self._public_activity(item) for item in activity],
            "notes": [self._public_note(item) for item in notes],
            "interviews": [self._public_interview(item) for item in interviews],
            "offers": [self._public_offer(item) for item in offers],
            "privacy": {
                "hidden": ["firebase_uid", "private mentor chats", "playground results", "raw project source", "provider tokens", "storage paths"],
            },
        }

    def _public_history(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return {"id": public_id(item), "from_stage": item.get("from_stage"), "to_stage": item.get("to_stage"), "note": item.get("note"), "changed_at": dt(item.get("changed_at"))}

    def _public_activity(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return {"id": public_id(item), "type": item.get("activity_type"), "summary": item.get("summary"), "created_at": dt(item.get("created_at"))}

    def _public_note(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return {"id": public_id(item), "note": item.get("note"), "tags": item.get("tags") or [], "created_at": dt(item.get("created_at")), "updated_at": dt(item.get("updated_at"))}

    def _public_interview(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return {k: dt(v) for k, v in item.items() if k not in {"_id", "owner_hr_uid", "internal_notes"}}

    def _public_offer(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return {k: dt(v) for k, v in item.items() if k not in {"_id", "owner_hr_uid", "hr_notes"}}

    def match_explanation(self, app: Dict[str, Any], candidate: Optional[Dict[str, Any]], job: Dict[str, Any]) -> Dict[str, Any]:
        candidate_skills = set(s.lower() for s in ((candidate or {}).get("skills") or app.get("candidate_snapshot", {}).get("skills") or []))
        required = job.get("required_skills") or []
        preferred = job.get("preferred_skills") or []
        required_hits = [s for s in required if s.lower() in candidate_skills]
        preferred_hits = [s for s in preferred if s.lower() in candidate_skills]
        score = (app.get("ranking") or {}).get("final_score")
        def label(value: Optional[float]) -> str:
            if value is None:
                return "Insufficient Evidence"
            if value >= 85:
                return "Strong Match"
            if value >= 65:
                return "Good Match"
            if value >= 40:
                return "Partial Match"
            return "Weak Match"
        dimensions = [
            self._dimension("required_skills", len(required_hits), len(required), required_hits, [s for s in required if s not in required_hits]),
            self._dimension("preferred_skills", len(preferred_hits), len(preferred), preferred_hits, [s for s in preferred if s not in preferred_hits]),
            {"key": "experience", "label": label(100 if (candidate or {}).get("experience_years", 0) >= job.get("experience_required_years", 0) else 45), "score": 100 if (candidate or {}).get("experience_years", 0) >= job.get("experience_required_years", 0) else 45, "explanation": "Compared candidate years of experience with job minimum.", "evidence": [f"{(candidate or {}).get('experience_years', 0)} years found"], "missing": []},
            {"key": "education", "label": "Insufficient Evidence" if not (candidate or {}).get("education") else "Partial Match", "score": None if not (candidate or {}).get("education") else 60, "explanation": "Education is shown only when present in parsed resume data.", "evidence": (candidate or {}).get("education") or [], "missing": [] if (candidate or {}).get("education") else ["education evidence"]},
            {"key": "project_relevance", "label": "Insufficient Evidence", "score": None, "explanation": "Project relevance requires candidate-approved project summaries or resume project evidence.", "evidence": [], "missing": ["approved project evidence"]},
            {"key": "resume_completeness", "label": "Good Match" if (candidate or {}).get("resume_text") else "Insufficient Evidence", "score": 75 if (candidate or {}).get("resume_text") else None, "explanation": "Based on whether parser produced usable resume text and sections.", "evidence": ["resume text extracted"] if (candidate or {}).get("resume_text") else [], "missing": [] if (candidate or {}).get("resume_text") else ["resume text"]},
        ]
        return {
            "overall_score": score,
            "overall_label": label(score),
            "dimensions": dimensions,
            "missing_critical_requirements": [s for s in required if s not in required_hits],
            "confidence": (app.get("ranking") or {}).get("confidence"),
            "warnings": ["AI-assisted evaluation supports recruiter review and should not be used as the sole hiring decision."],
            "fairness_guardrails": ["No protected-attribute, personality, emotion, honesty, or attractiveness scoring is used."],
        }

    def _dimension(self, key: str, hits: int, total: int, evidence: List[str], missing: List[str]) -> Dict[str, Any]:
        if total == 0:
            return {"key": key, "label": "Insufficient Evidence", "score": None, "explanation": "No requirements were configured.", "evidence": [], "missing": []}
        score = round(hits / total * 100, 1)
        label = "Strong Match" if score >= 85 else "Good Match" if score >= 65 else "Partial Match" if score >= 40 else "Weak Match"
        return {"key": key, "label": label, "score": score, "explanation": f"Matched {hits} of {total} configured skills.", "evidence": evidence, "missing": missing}

    async def add_note(self, principal: AuthenticatedPrincipal, job_id: str, application_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        await self._application_doc(hr_uid, job_id, application_id)
        now = now_utc()
        doc = {"owner_hr_uid": hr_uid, "job_id": job_id, "application_id": application_id, "note": payload.get("note", ""), "tags": payload.get("tags") or [], "created_at": now, "updated_at": now}
        result = await self.db.recruitment_notes.insert_one(doc)
        doc["_id"] = result.inserted_id
        await self._append_activity(hr_uid, job_id, application_id, "NOTE_ADDED", "Private HR note added.")
        return self._public_note(doc)

    async def update_tags(self, principal: AuthenticatedPrincipal, job_id: str, application_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        await self._application_doc(hr_uid, job_id, application_id)
        tags = payload.get("tags") or []
        await self.db.recruitment_applications.update_one({"_id": oid(application_id), "owner_hr_uid": hr_uid}, {"$set": {"tags": tags, "updated_at": now_utc()}})
        return {"tags": tags}

    async def star(self, principal: AuthenticatedPrincipal, job_id: str, application_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        await self._application_doc(hr_uid, job_id, application_id)
        starred = bool(payload.get("starred", True))
        await self.db.recruitment_applications.update_one({"_id": oid(application_id), "owner_hr_uid": hr_uid}, {"$set": {"starred": starred, "updated_at": now_utc()}})
        return {"starred": starred}

    async def compare(self, principal: AuthenticatedPrincipal, job_id: str, application_ids: List[str], note: str = "") -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        await self._job_doc(hr_uid, job_id)
        if len(application_ids) < 2 or len(application_ids) > 4:
            raise ValueError("Select 2 to 4 candidates for comparison.")
        rows = []
        for application_id in application_ids:
            app = await self._application_doc(hr_uid, job_id, application_id)
            profile = await self.candidate_profile(principal, job_id, application_id)
            rows.append({"application": profile["application"], "candidate": profile["candidate"], "match_explanation": profile["match_explanation"]})
        doc = {"owner_hr_uid": hr_uid, "job_id": job_id, "application_ids": application_ids, "note": note, "created_at": now_utc()}
        await self.db.recruitment_comparisons.insert_one(doc)
        return {"candidates": rows, "note": note, "disclaimer": "Comparison supports recruiter review and does not select an automatic winner."}

    async def list_interviews(self, principal: AuthenticatedPrincipal, filters: Dict[str, Any]) -> Dict[str, Any]:
        query = {"owner_hr_uid": self._hr_uid(principal), "is_deleted": {"$ne": True}}
        for key in ("job_id", "application_id", "status", "interview_type"):
            if filters.get(key):
                query[key] = filters[key]
        items = await self.db.recruitment_interviews.find(query).sort("scheduled_start", 1).to_list(length=1000)
        return {"interviews": [self._public_interview(item) | {"id": public_id(item)} for item in items], "count": len(items)}

    async def create_interview(self, principal: AuthenticatedPrincipal, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        job = await self._ensure_public_job_id(await self._job_doc(hr_uid, payload.get("job_id", "")))
        app = await self._application_doc(hr_uid, payload.get("job_id", ""), payload.get("application_id", ""))
        summary = await self.application_summary(app)
        now = now_utc()
        doc = {
            **payload,
            "owner_hr_uid": hr_uid,
            "job_summary": {"id": public_id(job), "public_job_id": job.get("public_job_id"), "title": job.get("title")},
            "candidate_summary": summary.get("candidate"),
            "status": payload.get("status") or "SCHEDULED",
            "created_at": now,
            "updated_at": now,
        }
        result = await self.db.recruitment_interviews.insert_one(doc)
        doc["_id"] = result.inserted_id
        await self.db.recruitment_applications.update_one({"_id": oid(payload["application_id"]), "owner_hr_uid": hr_uid}, {"$set": {"interview_status": doc["status"], "updated_at": now}})
        await self._append_activity(hr_uid, payload["job_id"], payload["application_id"], "INTERVIEW_SCHEDULED", f"{doc.get('interview_type', 'Interview')} scheduled.")
        await self._create_candidate_notification(
            app.get("candidate_owner_uid"),
            "interviews",
            "interview_scheduled",
            "Interview scheduled",
            f"An interview for {job.get('title') or 'this role'} has been scheduled.",
            f"/candidate/applications/{payload['application_id']}",
            f"interview_scheduled:{public_id(doc)}",
            {"application_id": payload["application_id"], "job_id": payload["job_id"], "public_job_id": job.get("public_job_id"), "interview_id": public_id(doc)},
            "interview",
            public_id(doc),
        )
        return self._public_interview(doc) | {"id": public_id(doc)}

    async def update_interview(self, principal: AuthenticatedPrincipal, interview_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        existing = await self.db.recruitment_interviews.find_one({"_id": oid(interview_id), "owner_hr_uid": hr_uid})
        if not existing:
            raise LookupError("Interview not found.")
        payload["updated_at"] = now_utc()
        await self.db.recruitment_interviews.update_one({"_id": existing["_id"]}, {"$set": payload})
        updated = await self.db.recruitment_interviews.find_one({"_id": existing["_id"]})
        app = await self.db.recruitment_applications.find_one({"_id": oid(existing.get("application_id", "")), "owner_hr_uid": hr_uid})
        event_type = "interview_cancelled" if (payload.get("status") or "").upper() == "CANCELLED" else "interview_updated"
        if app:
            await self._create_candidate_notification(
                app.get("candidate_owner_uid"),
                "interviews",
                event_type,
                "Interview updated",
                "Your interview details have been updated.",
                f"/candidate/applications/{existing.get('application_id')}",
                f"{event_type}:{interview_id}:{int(now_utc().timestamp())}",
                {"application_id": existing.get("application_id"), "job_id": existing.get("job_id"), "interview_id": interview_id},
                "interview",
                interview_id,
            )
            await self._create_hr_notification(
                hr_uid,
                "interviews",
                event_type,
                "Interview status updated",
                f"Interview for {(existing.get('candidate_summary') or {}).get('name') or 'candidate'} was updated.",
                f"/hr/interviews?jobId={existing.get('job_id')}&applicationId={existing.get('application_id')}",
                f"hr_{event_type}:{interview_id}:{int(now_utc().timestamp())}",
                {"application_id": existing.get("application_id"), "job_id": existing.get("job_id"), "interview_id": interview_id},
                "interview",
                interview_id,
            )
        return self._public_interview(updated) | {"id": public_id(updated)}

    async def delete_interview(self, principal: AuthenticatedPrincipal, interview_id: str) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        existing = await self.db.recruitment_interviews.find_one({"_id": oid(interview_id), "owner_hr_uid": hr_uid})
        if not existing:
            raise LookupError("Interview not found.")
        result = await self.db.recruitment_interviews.delete_one({"_id": existing["_id"], "owner_hr_uid": hr_uid})
        if result.deleted_count != 1:
            raise LookupError("Interview not found.")
        await self.db.recruitment_interview_feedback.delete_many({"interview_id": interview_id})
        return {"success": True, "mode": "deleted"}

    async def add_feedback(self, principal: AuthenticatedPrincipal, interview_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        interview = await self.db.recruitment_interviews.find_one({"_id": oid(interview_id), "owner_hr_uid": hr_uid})
        if not interview:
            raise LookupError("Interview not found.")
        now = now_utc()
        doc = {**payload, "owner_hr_uid": hr_uid, "interview_id": interview_id, "created_at": now, "updated_at": now}
        result = await self.db.recruitment_interview_feedback.insert_one(doc)
        await self.db.recruitment_interviews.update_one({"_id": interview["_id"]}, {"$set": {"status": "COMPLETED", "updated_at": now}})
        await self._append_activity(hr_uid, interview["job_id"], interview["application_id"], "INTERVIEW_FEEDBACK_ADDED", "Structured interviewer feedback submitted.")
        return {"id": str(result.inserted_id), "created_at": dt(now)}

    async def send_message(self, principal: AuthenticatedPrincipal, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        job = await self._ensure_public_job_id(await self._job_doc(hr_uid, payload.get("job_id", "")))
        app = await self._application_doc(hr_uid, payload.get("job_id", ""), payload.get("application_id", ""))
        summary = await self.application_summary(app)
        now = now_utc()
        variables = {
            "candidate_name": summary.get("candidate", {}).get("name") or "",
            "candidate_email": summary.get("candidate", {}).get("email") or "",
            "job_title": job.get("title") or "",
            "job_id": job.get("public_job_id") or public_id(job),
            "public_job_id": job.get("public_job_id") or public_id(job),
            "company_name": job.get("company") or job.get("owner_company") or "",
            "interview_date": payload.get("interview_date") or "",
            "interview_time": payload.get("interview_time") or "",
            "meeting_link": payload.get("meeting_link") or "",
            "hr_name": (getattr(principal, "display_name", None) if not isinstance(principal, dict) else principal.get("display_name")) or "Recruiter",
        }

        def render(text: str) -> str:
            template = text or ""
            placeholders = re.findall(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", template)
            unresolved = sorted({key for key in placeholders if key not in variables or not str(variables.get(key) or "").strip()})
            if unresolved:
                raise ValueError(f"Unresolved template variables: {', '.join(unresolved)}")
            def replace(match: re.Match[str]) -> str:
                key = match.group(1).strip()
                return str(variables.get(key, ""))
            return re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", replace, template)

        subject = render(payload.get("subject") or "Message from recruiter")
        body = render(payload.get("body") or payload.get("message") or "")
        if not body.strip():
            raise ValueError("Message body is required.")
        doc = {
            **payload,
            "owner_hr_uid": hr_uid,
            "candidate_owner_uid": app.get("candidate_owner_uid"),
            "subject": subject,
            "body": body,
            "message": body,
            "job_summary": {"id": public_id(job), "public_job_id": job.get("public_job_id"), "title": job.get("title")},
            "candidate_summary": summary.get("candidate"),
            "delivery_status": "IN_APP_RECORDED",
            "created_at": now,
        }
        result = await self.db.recruitment_messages.insert_one(doc)
        message_id = str(result.inserted_id)
        await self._append_activity(hr_uid, payload["job_id"], payload["application_id"], "MESSAGE_SENT", subject or "Message sent.")
        await self._create_candidate_notification(
            app.get("candidate_owner_uid"),
            "messages",
            "message_received",
            "New message from recruiter",
            f"You have received a new message regarding {job.get('title') or 'this role'}.",
            "/candidate/messages",
            f"message:{message_id}",
            {"application_id": payload["application_id"], "job_id": payload["job_id"], "public_job_id": job.get("public_job_id"), "message_id": message_id},
            "message",
            message_id,
        )
        return {"id": str(result.inserted_id), "delivery_status": doc["delivery_status"], "created_at": dt(now)}

    async def list_messages(self, principal: AuthenticatedPrincipal, filters: Dict[str, Any]) -> Dict[str, Any]:
        query = {"owner_hr_uid": self._hr_uid(principal)}
        if not filters.get("include_archived"):
            query["archived"] = {"$ne": True}
        if filters.get("application_id"):
            query["application_id"] = filters["application_id"]
        items = await self.db.recruitment_messages.find(query).sort("created_at", -1).to_list(length=1000)
        return {"messages": [{k: dt(v) for k, v in item.items() if k not in {"_id", "owner_hr_uid"}} | {"id": public_id(item)} for item in items]}

    async def archive_message(self, principal: AuthenticatedPrincipal, message_id: str) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        result = await self.db.recruitment_messages.delete_one({"_id": oid(message_id), "owner_hr_uid": hr_uid})
        if result.deleted_count != 1:
            raise LookupError("Message not found.")
        return {"success": True, "mode": "deleted"}

    async def templates(self, principal: AuthenticatedPrincipal) -> Dict[str, Any]:
        items = await self.db.recruitment_message_templates.find({"owner_hr_uid": self._hr_uid(principal)}).sort("updated_at", -1).to_list(length=200)
        return {"templates": [{k: dt(v) for k, v in item.items() if k not in {"_id", "owner_hr_uid"}} | {"id": public_id(item)} for item in items]}

    async def save_template(self, principal: AuthenticatedPrincipal, payload: Dict[str, Any], template_id: Optional[str] = None) -> Dict[str, Any]:
        now = now_utc()
        doc = {**payload, "owner_hr_uid": self._hr_uid(principal), "updated_at": now}
        if template_id:
            await self.db.recruitment_message_templates.update_one({"_id": oid(template_id), "owner_hr_uid": self._hr_uid(principal)}, {"$set": doc})
            return {"id": template_id, **payload}
        doc["created_at"] = now
        result = await self.db.recruitment_message_templates.insert_one(doc)
        return {"id": str(result.inserted_id), **payload}

    async def delete_template(self, principal: AuthenticatedPrincipal, template_id: str) -> Dict[str, Any]:
        result = await self.db.recruitment_message_templates.delete_one({"_id": oid(template_id), "owner_hr_uid": self._hr_uid(principal)})
        if result.deleted_count == 0:
            raise LookupError("Template not found.")
        return {"success": True}

    async def analytics_overview(self, principal: AuthenticatedPrincipal, filters: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        jobs = await self.db.jobs.find({"owner_hr_uid": hr_uid, "status": {"$ne": "ARCHIVED"}}).to_list(length=5000)
        active_job_ids = [public_id(job) for job in jobs]
        apps = await self.db.recruitment_applications.find({"owner_hr_uid": hr_uid, "job_id": {"$in": active_job_ids}}).to_list(length=10000)
        apps = [app for app in apps if not self._is_synthetic_application(app)]
        interviews = await self.db.recruitment_interviews.find({"owner_hr_uid": hr_uid, "is_deleted": {"$ne": True}}).to_list(length=10000)
        offers = await self.db.recruitment_offers.find({"owner_hr_uid": hr_uid, "is_deleted": {"$ne": True}}).to_list(length=10000)
        messages = await self.db.recruitment_messages.find({"owner_hr_uid": hr_uid}).sort("created_at", -1).to_list(length=100)
        activity = await self.db.recruitment_activity_log.find({"owner_hr_uid": hr_uid}).sort("created_at", -1).to_list(length=20)
        scores = [float((app.get("ranking") or {}).get("final_score")) for app in apps if (app.get("ranking") or {}).get("final_score") is not None]
        stage_counts = {stage: sum(1 for app in apps if app.get("stage") == stage) for stage in APPLICATION_STAGES}
        today = now_utc().date()
        interviews_today = [
            item for item in interviews
            if hasattr(item.get("scheduled_start"), "date") and item.get("scheduled_start").date() == today
        ]
        return {
            "metrics": {
                "active_jobs": sum(1 for job in jobs if job.get("status") in {"OPEN", "ACTIVE", "PUBLISHED"}),
                "total_applicants": len(apps),
                "new_applicants": stage_counts.get("APPLIED", 0) + stage_counts.get("AI_SCREENING", 0),
                "shortlisted_candidates": stage_counts.get("SHORTLISTED", 0),
                "interviews_today": len(interviews_today),
                "interviews_scheduled": sum(1 for item in interviews if item.get("status") == "SCHEDULED"),
                "interviews_completed": sum(1 for item in interviews if item.get("status") == "COMPLETED"),
                "offers_sent": sum(1 for item in offers if item.get("status") == "SENT"),
                "offers_awaiting_action": sum(1 for item in offers if item.get("status") in {"SENT", "VIEWED", "APPROVED"}),
                "unread_candidate_responses": sum(1 for item in messages if not item.get("hr_read_at") and item.get("candidate_owner_uid")),
                "selected_candidates": stage_counts.get("SELECTED", 0),
                "average_match_score": round(sum(scores) / len(scores), 1) if scores else None,
            },
            "pipeline_stage_distribution": stage_counts,
            "applicants_by_job": [{"job_id": public_id(job), "title": job.get("title"), "count": sum(1 for app in apps if app.get("job_id") == public_id(job))} for job in jobs],
            "upcoming_interviews": [self._public_interview(item) | {"id": public_id(item)} for item in interviews[:6]],
            "recent_activity": [self._public_activity(item) for item in activity[:10]],
            "recent_applications": [await self.application_summary(app) for app in sorted(apps, key=lambda item: item.get("submitted_at") or item.get("created_at") or item.get("updated_at") or now_utc(), reverse=True)[:6]],
            "recent_messages": [{k: dt(v) for k, v in item.items() if k not in {"_id", "owner_hr_uid"}} | {"id": public_id(item)} for item in messages[:6]],
            "empty_state": "Analytics will appear after recruitment activity begins." if not apps else "",
        }

    async def list_offers(self, principal: AuthenticatedPrincipal, filters: Dict[str, Any]) -> Dict[str, Any]:
        query = {"owner_hr_uid": self._hr_uid(principal), "is_deleted": {"$ne": True}}
        if filters.get("status"):
            query["status"] = filters["status"]
        items = await self.db.recruitment_offers.find(query).sort("updated_at", -1).to_list(length=1000)
        return {"offers": [self._public_offer(item) | {"id": public_id(item)} for item in items]}

    async def create_offer(self, principal: AuthenticatedPrincipal, payload: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        job = await self._ensure_public_job_id(await self._job_doc(hr_uid, payload.get("job_id", "")))
        app = await self._application_doc(hr_uid, payload.get("job_id", ""), payload.get("application_id", ""))
        summary = await self.application_summary(app)
        now = now_utc()
        doc = {
            **payload,
            "owner_hr_uid": hr_uid,
            "candidate_owner_uid": app.get("candidate_owner_uid"),
            "job_summary": {"id": public_id(job), "public_job_id": job.get("public_job_id"), "title": job.get("title")},
            "candidate_summary": summary.get("candidate"),
            "status": payload.get("status") or "DRAFT",
            "created_at": now,
            "updated_at": now,
        }
        result = await self.db.recruitment_offers.insert_one(doc)
        offer_id = str(result.inserted_id)
        await self.db.recruitment_offer_versions.insert_one({"offer_id": offer_id, "version": 1, "status": doc["status"], "document_text": payload.get("document_text", ""), "created_at": now})
        await self._append_activity(hr_uid, payload["job_id"], payload["application_id"], "OFFER_CREATED", "Offer draft created.")
        doc["_id"] = result.inserted_id
        return self._public_offer(doc) | {"id": offer_id}

    async def delete_offer(self, principal: AuthenticatedPrincipal, offer_id: str) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        offer = await self.db.recruitment_offers.find_one({"_id": oid(offer_id), "owner_hr_uid": hr_uid})
        if not offer:
            raise LookupError("Offer not found.")
        result = await self.db.recruitment_offers.delete_one({"_id": offer["_id"], "owner_hr_uid": hr_uid})
        if result.deleted_count != 1:
            raise LookupError("Offer not found.")
        await self.db.recruitment_offer_versions.delete_many({"offer_id": offer_id})
        return {"success": True, "mode": "deleted"}

    async def update_offer_status(self, principal: AuthenticatedPrincipal, offer_id: str, status: str) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        offer = await self.db.recruitment_offers.find_one({"_id": oid(offer_id), "owner_hr_uid": hr_uid})
        if not offer:
            raise LookupError("Offer not found.")
        status = status.upper()
        current_status = (offer.get("status") or "DRAFT").upper()
        if status == current_status:
            return self._public_offer(offer) | {"id": public_id(offer)}
        allowed = {
            "APPROVED": {"DRAFT"},
            "SENT": {"DRAFT", "APPROVED"},
            "WITHDRAWN": {"SENT", "VIEWED", "APPROVED"},
        }
        if status in allowed and current_status not in allowed[status]:
            raise PermissionError(f"Offer cannot move from {current_status} to {status}.")
        now = now_utc()
        await self.db.recruitment_offers.update_one({"_id": offer["_id"]}, {"$set": {"status": status, "updated_at": now}})
        if status in {"SENT", "WITHDRAWN"}:
            await self.db.recruitment_applications.update_one(
                {"_id": oid(offer["application_id"]), "owner_hr_uid": hr_uid},
                {"$set": {"offer_status": status, "updated_at": now}},
            )
            await self._create_candidate_notification(
                offer.get("candidate_owner_uid"),
                "offers",
                "offer_sent" if status == "SENT" else "offer_withdrawn",
                "Offer sent" if status == "SENT" else "Offer withdrawn",
                f"An offer for {(offer.get('job_summary') or {}).get('title') or 'this role'} was {status.lower()}.",
                f"/candidate/offers/{offer_id}",
                f"offer_status:{offer_id}:{status}",
                {"application_id": offer.get("application_id"), "job_id": offer.get("job_id"), "public_job_id": (offer.get("job_summary") or {}).get("public_job_id"), "offer_id": offer_id},
                "offer",
                offer_id,
            )
        await self._append_activity(hr_uid, offer["job_id"], offer["application_id"], f"OFFER_{status}", f"Offer marked {status}.")
        updated = await self.db.recruitment_offers.find_one({"_id": offer["_id"]})
        return self._public_offer(updated) | {"id": public_id(updated)}

    async def application_resume_for_hr(self, principal: AuthenticatedPrincipal, job_id: str, application_id: str) -> Dict[str, Any]:
        app = await self._application_doc(self._hr_uid(principal), job_id, application_id)
        resume = app.get("application_resume") or {}
        if not resume.get("storage_key") or not app.get("candidate_owner_uid"):
            raise LookupError("Application resume not found.")
        return {**resume, "owner_uid": app.get("candidate_owner_uid")}

    async def update_application_resume_extraction(self, principal: AuthenticatedPrincipal, job_id: str, application_id: str, extraction: Dict[str, Any]) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        app = await self._application_doc(hr_uid, job_id, application_id)
        resume = dict(app.get("application_resume") or {})
        if not resume.get("storage_key"):
            raise LookupError("Application resume not found.")
        resume.update(extraction)
        now = now_utc()
        await self.db.recruitment_applications.update_one(
            {"_id": app["_id"], "owner_hr_uid": hr_uid, "job_id": job_id},
            {"$set": {"application_resume": resume, "updated_at": now, "last_activity_at": now}},
        )
        await self._append_activity(hr_uid, job_id, application_id, "RESUME_EXTRACTION_RETRIED", f"Resume extraction marked {resume.get('extraction_status') or resume.get('parsed_status')}.")
        return self._safe_resume(resume)

    async def application_resume_for_candidate(self, principal: AuthenticatedPrincipal, application_id: str) -> Dict[str, Any]:
        app = await self._candidate_application_doc(self._candidate_owner_uid(principal), application_id)
        resume = app.get("application_resume") or {}
        if not resume.get("storage_key"):
            raise LookupError("Application resume not found.")
        return {**resume, "owner_uid": app.get("candidate_owner_uid")}

    async def candidate_applications(self, principal: AuthenticatedPrincipal) -> Dict[str, Any]:
        owner_uid = self._candidate_owner_uid(principal)
        apps = await self.db.recruitment_applications.find({"candidate_owner_uid": owner_uid}).sort("updated_at", -1).to_list(length=1000)
        jobs = {}
        for app in apps:
            if app.get("job_id") and app.get("job_id") not in jobs:
                jobs[app["job_id"]] = await self.db.jobs.find_one({"_id": oid(app["job_id"])})
        return {"applications": [self._public_candidate_application(app, jobs.get(app.get("job_id"))) for app in apps], "count": len(apps)}

    async def candidate_application(self, principal: AuthenticatedPrincipal, application_id: str) -> Dict[str, Any]:
        owner_uid = self._candidate_owner_uid(principal)
        app = await self._candidate_application_doc(owner_uid, application_id)
        job = await self.db.jobs.find_one({"_id": oid(app.get("job_id", ""))})
        history = await self.db.recruitment_stage_history.find({"application_id": application_id}).sort("changed_at", 1).to_list(length=100)
        interviews = await self.db.recruitment_interviews.find({"application_id": application_id, "candidate_summary.email": app.get("candidate_email_snapshot"), "is_deleted": {"$ne": True}}).sort("scheduled_start", 1).to_list(length=50)
        messages = await self.db.recruitment_messages.find({"application_id": application_id, "candidate_owner_uid": owner_uid, "archived": {"$ne": True}}).sort("created_at", -1).to_list(length=20)
        offers = await self.db.recruitment_offers.find({"application_id": application_id, "candidate_owner_uid": owner_uid, "status": {"$in": ["SENT", "VIEWED", "ACCEPTED", "REJECTED", "WITHDRAWN"]}, "is_deleted": {"$ne": True}}).sort("updated_at", -1).to_list(length=20)
        return {
            "application": self._public_candidate_application(app, job),
            "timeline": [self._public_history(item) for item in history],
            "interviews": [self._public_interview(item) | {"id": public_id(item)} for item in interviews],
            "messages": [self._public_candidate_message(item) for item in messages],
            "offers": [self._public_candidate_offer(item) for item in offers],
        }

    async def withdraw_candidate_application(self, principal: AuthenticatedPrincipal, application_id: str) -> Dict[str, Any]:
        owner_uid = self._candidate_owner_uid(principal)
        app = await self._candidate_application_doc(owner_uid, application_id)
        if app.get("stage") in TERMINAL_STAGES:
            return self._public_candidate_application(app)
        now = now_utc()
        await self.db.recruitment_applications.update_one({"_id": app["_id"], "candidate_owner_uid": owner_uid}, {"$set": {"stage": "WITHDRAWN", "updated_at": now, "last_activity_at": now}})
        await self._append_stage_history(public_id(app), app.get("owner_hr_uid", ""), app.get("stage"), "WITHDRAWN", "Candidate withdrew application.")
        await self._append_activity(app.get("owner_hr_uid", ""), app.get("job_id", ""), public_id(app), "APPLICATION_WITHDRAWN", "Candidate withdrew the application.")
        await self._create_candidate_notification(owner_uid, "applications", "application_withdrawn", "Application withdrawn", "Your application was withdrawn.", f"/candidate/applications/{public_id(app)}", f"application_withdrawn:{public_id(app)}", {"application_id": public_id(app), "job_id": app.get("job_id")})
        updated = await self._candidate_application_doc(owner_uid, application_id)
        return self._public_candidate_application(updated)

    def _public_candidate_message(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": public_id(item),
            "application_id": item.get("application_id"),
            "job": item.get("job_summary") or {},
            "sender_name": item.get("sender_name") or "Recruiter",
            "subject": item.get("subject"),
            "body": item.get("body") or item.get("message"),
            "created_at": dt(item.get("created_at")),
            "read_at": dt(item.get("candidate_read_at")),
        }

    def _public_candidate_offer(self, item: Dict[str, Any]) -> Dict[str, Any]:
        document_text = item.get("document_text")
        if not document_text:
            terms = [item.get("salary_components"), item.get("custom_terms")]
            document_text = "\n\n".join(str(part) for part in terms if part)
        return {
            "id": public_id(item),
            "application_id": item.get("application_id"),
            "job": item.get("job_summary") or {},
            "status": item.get("status"),
            "designation": item.get("designation"),
            "department": item.get("department"),
            "location": item.get("location") or item.get("work_location"),
            "employment_type": item.get("employment_type"),
            "joining_date": dt(item.get("joining_date")),
            "expiry": dt(item.get("expiry") or item.get("expires_at") or item.get("offer_expiry_date")),
            "compensation": item.get("salary_components"),
            "terms": item.get("custom_terms"),
            "document_text": document_text,
            "created_at": dt(item.get("created_at")),
            "updated_at": dt(item.get("updated_at")),
        }

    async def candidate_messages(self, principal: AuthenticatedPrincipal) -> Dict[str, Any]:
        owner_uid = self._candidate_owner_uid(principal)
        items = await self.db.recruitment_messages.find({"candidate_owner_uid": owner_uid, "archived": {"$ne": True}}).sort("created_at", -1).to_list(length=1000)
        return {"messages": [self._public_candidate_message(item) for item in items], "count": len(items)}

    async def candidate_offers(self, principal: AuthenticatedPrincipal) -> Dict[str, Any]:
        owner_uid = self._candidate_owner_uid(principal)
        query = {"candidate_owner_uid": owner_uid, "status": {"$in": ["SENT", "VIEWED", "ACCEPTED", "REJECTED", "WITHDRAWN"]}, "is_deleted": {"$ne": True}}
        items = await self.db.recruitment_offers.find(query).sort("updated_at", -1).to_list(length=1000)
        return {"offers": [self._public_candidate_offer(item) for item in items], "count": len(items)}

    async def candidate_offer(self, principal: AuthenticatedPrincipal, offer_id: str) -> Dict[str, Any]:
        owner_uid = self._candidate_owner_uid(principal)
        item = await self.db.recruitment_offers.find_one({"_id": oid(offer_id), "candidate_owner_uid": owner_uid, "status": {"$in": ["SENT", "VIEWED", "ACCEPTED", "REJECTED", "WITHDRAWN"]}, "is_deleted": {"$ne": True}})
        if not item:
            raise LookupError("Offer not found.")
        return self._public_candidate_offer(item)

    async def candidate_offer_response(self, principal: AuthenticatedPrincipal, offer_id: str, response_status: str, reason: str = "") -> Dict[str, Any]:
        owner_uid = self._candidate_owner_uid(principal)
        offer = await self.db.recruitment_offers.find_one({"_id": oid(offer_id), "candidate_owner_uid": owner_uid, "is_deleted": {"$ne": True}})
        if not offer:
            raise LookupError("Offer not found.")
        current_status = (offer.get("status") or "").upper()
        if current_status == response_status:
            return self._public_candidate_offer(offer)
        if current_status not in {"SENT", "VIEWED"}:
            raise PermissionError("Offer is no longer actionable.")
        now = now_utc()
        await self.db.recruitment_offers.update_one({"_id": offer["_id"]}, {"$set": {"status": response_status, "candidate_response_reason": reason, "candidate_responded_at": now, "updated_at": now}})
        await self.db.recruitment_applications.update_one({"_id": oid(offer.get("application_id", "")), "candidate_owner_uid": owner_uid}, {"$set": {"offer_status": response_status, "updated_at": now}})
        await self._append_activity(offer.get("owner_hr_uid", ""), offer.get("job_id", ""), offer.get("application_id", ""), f"OFFER_{response_status}", f"Candidate {response_status.lower()} the offer.")
        await self._create_hr_notification(
            offer.get("owner_hr_uid"),
            "offers",
            f"offer_{response_status.lower()}",
            f"Candidate {response_status.lower()} an offer",
            f"{(offer.get('candidate_summary') or {}).get('name') or 'A candidate'} {response_status.lower()} the offer for {(offer.get('job_summary') or {}).get('title') or 'this role'}.",
            f"/hr/offers?status={response_status}",
            f"hr_offer_response:{offer_id}:{response_status}",
            {"application_id": offer.get("application_id"), "job_id": offer.get("job_id"), "offer_id": offer_id, "status": response_status},
            "offer",
            offer_id,
        )
        updated = await self.db.recruitment_offers.find_one({"_id": offer["_id"]})
        return self._public_candidate_offer(updated)

    async def hr_notifications(self, principal: AuthenticatedPrincipal, category: Optional[str] = None, unread: bool = False) -> Dict[str, Any]:
        query: Dict[str, Any] = {"owner_hr_uid": self._hr_uid(principal), "archived_at": None}
        if category and category != "all":
            query["category"] = category
        if unread:
            query["read_at"] = None
        items = await self.db.hr_notifications.find(query).sort("created_at", -1).to_list(length=100)
        return {"notifications": [self._safe_notification(item) for item in items], "count": len(items)}

    async def hr_unread_count(self, principal: AuthenticatedPrincipal) -> Dict[str, int]:
        count = await self.db.hr_notifications.count_documents({"owner_hr_uid": self._hr_uid(principal), "read_at": None, "archived_at": None})
        return {"unread_count": count}

    async def update_hr_notification(self, principal: AuthenticatedPrincipal, notification_id: str, action: str) -> Dict[str, Any]:
        hr_uid = self._hr_uid(principal)
        update = {"read_at": now_utc()} if action == "read" else {"read_at": None} if action == "unread" else {"archived_at": now_utc()}
        result = await self.db.hr_notifications.update_one({"owner_hr_uid": hr_uid, "notification_id": notification_id}, {"$set": update})
        if result.matched_count != 1:
            raise LookupError("Notification not found.")
        return {"success": True}

    async def mark_all_hr_notifications_read(self, principal: AuthenticatedPrincipal) -> Dict[str, Any]:
        result = await self.db.hr_notifications.update_many({"owner_hr_uid": self._hr_uid(principal), "read_at": None, "archived_at": None}, {"$set": {"read_at": now_utc()}})
        return {"success": True, "updated": getattr(result, "modified_count", 0)}

    async def candidate_dashboard(self, principal: AuthenticatedPrincipal) -> Dict[str, Any]:
        owner_uid = self._candidate_owner_uid(principal)
        apps = await self.db.recruitment_applications.find({"candidate_owner_uid": owner_uid}).sort("updated_at", -1).to_list(length=1000)
        messages = await self.db.recruitment_messages.find({"candidate_owner_uid": owner_uid, "archived": {"$ne": True}}).sort("created_at", -1).to_list(length=200)
        offers = await self.db.recruitment_offers.find({"candidate_owner_uid": owner_uid, "status": {"$in": ["SENT", "VIEWED", "ACCEPTED", "REJECTED", "WITHDRAWN"]}, "is_deleted": {"$ne": True}}).sort("updated_at", -1).to_list(length=200)
        interviews = await self.db.recruitment_interviews.find({"candidate_summary.email": {"$ne": None}, "is_deleted": {"$ne": True}}).sort("scheduled_start", 1).to_list(length=200)
        app_ids = {public_id(app) for app in apps}
        interviews = [item for item in interviews if item.get("application_id") in app_ids]
        unread_notifications = await self.db.candidate_notifications.count_documents({"owner_uid": owner_uid, "read_at": None, "archived_at": None})
        return {
            "metrics": {
                "active_applications": sum(1 for app in apps if app.get("stage") not in TERMINAL_STAGES),
                "awaiting_review": sum(1 for app in apps if app.get("stage") in {"APPLIED", "AI_SCREENING"}),
                "upcoming_interviews": sum(1 for item in interviews if (item.get("status") or "SCHEDULED") == "SCHEDULED"),
                "unread_notifications": unread_notifications,
                "unread_messages": sum(1 for item in messages if not item.get("candidate_read_at")),
                "offers_received": len(offers),
            },
            "recent_applications": [self._public_candidate_application(app) for app in apps[:5]],
            "recent_messages": [self._public_candidate_message(item) for item in messages[:5]],
            "recent_offers": [self._public_candidate_offer(item) for item in offers[:5]],
            "upcoming_interview": (self._public_interview(interviews[0]) | {"id": public_id(interviews[0])}) if interviews else None,
        }

    async def candidate_notifications(self, principal: AuthenticatedPrincipal, category: Optional[str] = None, unread: bool = False) -> Dict[str, Any]:
        query: Dict[str, Any] = {"owner_uid": self._candidate_owner_uid(principal), "archived_at": None}
        if category and category != "all":
            query["category"] = category
        if unread:
            query["read_at"] = None
        items = await self.db.candidate_notifications.find(query).sort("created_at", -1).to_list(length=500)
        return {"notifications": [self._safe_notification(item) for item in items], "count": len(items)}

    async def candidate_unread_count(self, principal: AuthenticatedPrincipal) -> Dict[str, int]:
        count = await self.db.candidate_notifications.count_documents({"owner_uid": self._candidate_owner_uid(principal), "read_at": None, "archived_at": None})
        return {"unread_count": count}

    async def update_candidate_notification(self, principal: AuthenticatedPrincipal, notification_id: str, action: str) -> Dict[str, Any]:
        owner_uid = self._candidate_owner_uid(principal)
        if action == "archive":
            result = await self.db.candidate_notifications.delete_one({"owner_uid": owner_uid, "notification_id": notification_id})
            if result.deleted_count != 1:
                raise LookupError("Notification not found.")
            return {"success": True, "mode": "deleted"}
        update = {"read_at": now_utc()} if action == "read" else {"read_at": None} if action == "unread" else {"archived_at": now_utc()}
        result = await self.db.candidate_notifications.update_one({"owner_uid": owner_uid, "notification_id": notification_id}, {"$set": update})
        if result.matched_count != 1:
            raise LookupError("Notification not found.")
        return {"success": True}

    async def mark_all_candidate_notifications_read(self, principal: AuthenticatedPrincipal) -> Dict[str, Any]:
        result = await self.db.candidate_notifications.update_many({"owner_uid": self._candidate_owner_uid(principal), "read_at": None, "archived_at": None}, {"$set": {"read_at": now_utc()}})
        return {"success": True, "updated": getattr(result, "modified_count", 0)}
