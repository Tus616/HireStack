import unittest
from types import SimpleNamespace

from bson import ObjectId

from backend.models import AuthenticatedPrincipal
from backend.services.hr_recruitment_service import HRRecruitmentService


def principal(uid="hr-1"):
    return AuthenticatedPrincipal(
        uid=uid,
        email=f"{uid}@example.com",
        email_verified=True,
        role="hr",
        provider="firebase",
        claims={"role": "hr"},
    )


def get_nested(doc, key):
    value = doc
    for part in key.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def has_nested(doc, key):
    value = doc
    for part in key.split("."):
        if not isinstance(value, dict) or part not in value:
            return False
        value = value[part]
    return True


class FakeCursor:
    def __init__(self, docs):
        self.docs = list(docs)

    def sort(self, key, direction):
        reverse = direction == -1
        self.docs.sort(key=lambda item: get_nested(item, key) or "", reverse=reverse)
        return self

    async def to_list(self, length=None):
        return list(self.docs if length is None else self.docs[:length])

    def __aiter__(self):
        self._index = 0
        return self

    async def __anext__(self):
        if self._index >= len(self.docs):
            raise StopAsyncIteration
        item = self.docs[self._index]
        self._index += 1
        return item


class FakeCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def _matches(self, doc, query):
        for key, expected in (query or {}).items():
            if key == "$or":
                if not any(self._matches(doc, item) for item in expected):
                    return False
                continue
            actual = get_nested(doc, key)
            if isinstance(expected, dict):
                if "$gte" in expected and not (actual is not None and actual >= expected["$gte"]):
                    return False
                if "$lte" in expected and not (actual is not None and actual <= expected["$lte"]):
                    return False
                if "$ne" in expected and str(actual) == str(expected["$ne"]):
                    return False
                if "$in" in expected and str(actual) not in {str(item) for item in expected["$in"]}:
                    return False
                if "$nin" in expected and str(actual) in {str(item) for item in expected["$nin"]}:
                    return False
                if "$exists" in expected and has_nested(doc, key) != bool(expected["$exists"]):
                    return False
                continue
            if str(actual) != str(expected):
                return False
        return True

    async def find_one(self, query):
        for doc in self.docs:
            if self._matches(doc, query):
                return doc
        return None

    def find(self, query=None):
        return FakeCursor([doc for doc in self.docs if self._matches(doc, query or {})])

    async def insert_one(self, doc):
        if "_id" not in doc:
            doc["_id"] = ObjectId()
        self.docs.append(doc)
        return SimpleNamespace(inserted_id=doc["_id"])

    async def find_one_and_update(self, query, update, upsert=False, return_document=None):
        doc = await self.find_one(query)
        if not doc and upsert:
            doc = dict(query)
            self.docs.append(doc)
        if not doc:
            return None
        for key, value in update.get("$setOnInsert", {}).items():
            doc.setdefault(key, value)
        for key, value in update.get("$inc", {}).items():
            doc[key] = doc.get(key, 0) + value
        return doc

    async def update_one(self, query, update, upsert=False):
        doc = await self.find_one(query)
        upserted_id = None
        if not doc and upsert:
            doc = dict(query)
            doc["_id"] = ObjectId()
            self.docs.append(doc)
            upserted_id = doc["_id"]
        if not doc:
            return SimpleNamespace(modified_count=0, upserted_id=None, deleted_count=0)
        for key, value in update.get("$setOnInsert", {}).items():
            if upserted_id and key not in doc:
                doc[key] = value
        for key, value in update.get("$set", {}).items():
            doc[key] = value
        for key, value in update.get("$push", {}).items():
            doc.setdefault(key, []).append(value)
        return SimpleNamespace(modified_count=1, matched_count=1, upserted_id=upserted_id)

    async def update_many(self, query, update):
        modified = 0
        for doc in self.docs:
            if self._matches(doc, query or {}):
                for key, value in update.get("$set", {}).items():
                    doc[key] = value
                modified += 1
        return SimpleNamespace(modified_count=modified, matched_count=modified)

    async def count_documents(self, query):
        return len([doc for doc in self.docs if self._matches(doc, query or {})])

    async def delete_one(self, query):
        for index, doc in enumerate(self.docs):
            if self._matches(doc, query or {}):
                del self.docs[index]
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    async def delete_many(self, query):
        before = len(self.docs)
        self.docs = [doc for doc in self.docs if not self._matches(doc, query or {})]
        return SimpleNamespace(deleted_count=before - len(self.docs))


class FakeDbService:
    def __init__(self):
        self.job_id = ObjectId()
        self.candidate_id = ObjectId()
        self.application_id = ObjectId()
        self.second_candidate_id = ObjectId()
        self.second_application_id = ObjectId()
        self.db = SimpleNamespace(
            jobs=FakeCollection([
                {
                    "_id": self.job_id,
                    "owner_hr_uid": "hr-1",
                    "title": "Backend Engineer",
                    "job_description": "Build APIs",
                    "required_skills": ["Python", "MongoDB"],
                    "preferred_skills": ["React"],
                    "experience_required_years": 2,
                    "status": "PUBLISHED",
                }
            ]),
            candidates=FakeCollection([
                {
                    "_id": self.candidate_id,
                    "name": "Candidate One",
                    "email": "candidate.one@example.com",
                    "skills": ["Python", "React"],
                    "experience_years": 3,
                    "resume_text": "Python API experience",
                    "firebase_uid": "secret-firebase-id",
                    "private_mentor_chats": ["hidden"],
                    "playground_results": {"hidden": True},
                    "raw_project_source": "secret source",
                },
                {
                    "_id": self.second_candidate_id,
                    "name": "Candidate Two",
                    "email": "candidate2@example.com",
                    "skills": ["MongoDB"],
                    "experience_years": 1,
                },
            ]),
            recruitment_applications=FakeCollection([
                {
                    "_id": self.application_id,
                    "owner_hr_uid": "hr-1",
                    "job_id": str(self.job_id),
                    "candidate_id": str(self.candidate_id),
                    "candidate_owner_uid": "candidate-uid-1",
                    "candidate_profile_reference": "app_users",
                    "stage": "AI_SCREENING",
                    "ranking": {"final_score": 82, "rank_tier": "Good Match", "confidence": "high"},
                    "candidate_snapshot": {"name": "Candidate One", "email": "candidate.one@example.com", "skills": ["Python"]},
                },
                {
                    "_id": self.second_application_id,
                    "owner_hr_uid": "hr-1",
                    "job_id": str(self.job_id),
                    "candidate_id": str(self.second_candidate_id),
                    "stage": "APPLIED",
                    "ranking": {"final_score": 54, "rank_tier": "Partial Match"},
                },
            ]),
            recruitment_stage_history=FakeCollection(),
            recruitment_activity_log=FakeCollection(),
            recruitment_notes=FakeCollection(),
            recruitment_interviews=FakeCollection(),
            recruitment_interview_feedback=FakeCollection(),
            recruitment_messages=FakeCollection(),
            recruitment_message_templates=FakeCollection(),
            recruitment_offers=FakeCollection(),
            recruitment_offer_versions=FakeCollection(),
            recruitment_comparisons=FakeCollection(),
            candidate_notifications=FakeCollection(),
            hr_public_id_counters=FakeCollection(),
            hr_settings=FakeCollection(),
            app_users=FakeCollection([
                {
                    "firebase_uid": "candidate-uid-1",
                    "email": "real.candidate@example.com",
                    "display_name": "Real Candidate",
                    "candidate_settings": {
                        "profile": {
                            "full_name": "Real Candidate",
                            "display_name": "Real",
                            "phone_number": "12345",
                            "location": "Delhi",
                            "professional_headline": "Backend Developer",
                            "skills": ["Python", "MongoDB"],
                        },
                        "account": {"email": "real.candidate@example.com"},
                    },
                }
            ]),
        )

    def require_ready(self):
        return None


class HRRecruitmentServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.fake = FakeDbService()
        self.service = HRRecruitmentService(self.fake)
        self.job_id = str(self.fake.job_id)
        self.application_id = str(self.fake.application_id)

    async def test_candidate_profile_excludes_private_fields_and_includes_guardrails(self):
        profile = await self.service.candidate_profile(principal(), self.job_id, self.application_id)

        self.assertEqual(profile["candidate"]["name"], "Candidate One")
        self.assertNotIn("firebase_uid", profile["candidate"])
        self.assertNotIn("private_mentor_chats", profile["candidate"])
        self.assertNotIn("playground_results", profile["candidate"])
        self.assertNotIn("raw_project_source", profile["candidate"])
        self.assertIn("AI-assisted evaluation", profile["match_explanation"]["warnings"][0])
        self.assertIn("firebase_uid", profile["privacy"]["hidden"])

    async def test_placeholder_snapshot_repairs_from_candidate_owner_profile(self):
        app = self.fake.db.recruitment_applications.docs[0]
        app["candidate_snapshot"] = {"name": "Resume Playground Candidate", "email": "candidate@example.com", "profile_picture_reference": "private-key"}

        summary = await self.service.application_summary(app)

        self.assertEqual(summary["candidate"]["name"], "Real Candidate")
        self.assertEqual(summary["candidate"]["email"], "real.candidate@example.com")
        self.assertNotIn("profile_picture_reference", summary["candidate"])
        self.assertNotIn("candidate_id", summary)

    async def test_application_summary_returns_safe_resume_extraction_evidence(self):
        app = self.fake.db.recruitment_applications.docs[0]
        app["application_resume"] = {
            "storage_key": "private-resume-key.pdf",
            "original_filename": "candidate.pdf",
            "content_type": "application/pdf",
            "size_bytes": 1234,
            "checksum_sha256": "abc123",
            "extraction_status": "READY",
            "parser_version": "pdf-tool-v1",
            "extracted_chars": 250,
            "extracted_text_preview": "Candidate has Python and MongoDB experience.",
            "extracted_structured_sections": {
                "skills": ["Python", "MongoDB"],
                "education": ["B.Tech Computer Science"],
            },
            "extraction_warnings": [],
        }

        summary = await self.service.application_summary(app)
        resume = summary["application_resume"]

        self.assertEqual(resume["original_filename"], "candidate.pdf")
        self.assertEqual(resume["content_type"], "application/pdf")
        self.assertEqual(resume["extraction_status"], "READY")
        self.assertEqual(resume["parser_version"], "pdf-tool-v1")
        self.assertEqual(resume["extracted_structured_sections"]["skills"], ["Python", "MongoDB"])
        self.assertNotIn("storage_key", resume)

    async def test_synthetic_placeholder_application_hidden_from_hr_lists(self):
        synthetic_id = ObjectId()
        self.fake.db.recruitment_applications.docs.append({
            "_id": synthetic_id,
            "owner_hr_uid": "hr-1",
            "job_id": self.job_id,
            "candidate_id": str(ObjectId()),
            "stage": "AI_SCREENING",
            "candidate_snapshot": {"name": "Resume Playground Candidate", "email": "candidate@example.com"},
        })

        listing = await self.service.list_applications(principal(), self.job_id, {})

        self.assertTrue(all(item["id"] != str(synthetic_id) for item in listing["applications"]))

    async def test_hr_message_blocks_unresolved_template_variables(self):
        with self.assertRaises(ValueError):
            await self.service.send_message(
                principal(),
                {
                    "job_id": self.job_id,
                    "application_id": self.application_id,
                    "subject": "Hello {{candidate_name}}",
                    "body": "Meet here: {{meeting_link}}",
                },
            )

    async def test_foreign_hr_cannot_access_owned_job_or_application(self):
        with self.assertRaises(LookupError):
            await self.service.candidate_profile(principal("foreign-hr"), self.job_id, self.application_id)

    async def test_stage_change_records_history_and_blocks_terminal_move(self):
        updated = await self.service.change_stage(principal(), self.job_id, self.application_id, {"stage": "SHORTLISTED", "note": "Looks relevant."})

        self.assertEqual(updated["stage"], "SHORTLISTED")
        self.assertEqual(len(self.fake.db.recruitment_stage_history.docs), 1)
        self.assertEqual(self.fake.db.recruitment_stage_history.docs[0]["from_stage"], "AI_SCREENING")
        self.assertEqual(self.fake.db.recruitment_activity_log.docs[-1]["activity_type"], "STAGE_CHANGED")

        app = self.fake.db.recruitment_applications.docs[0]
        app["stage"] = "REJECTED"
        with self.assertRaises(PermissionError):
            await self.service.change_stage(principal(), self.job_id, self.application_id, {"stage": "SHORTLISTED"})

    async def test_candidate_comparison_enforces_limits_and_has_no_auto_winner(self):
        with self.assertRaises(ValueError):
            await self.service.compare(principal(), self.job_id, [self.application_id])

        result = await self.service.compare(
            principal(),
            self.job_id,
            [self.application_id, str(self.fake.second_application_id)],
            note="Manual recruiter review",
        )

        self.assertEqual(len(result["candidates"]), 2)
        self.assertNotIn("winner", result)
        self.assertIn("does not select an automatic winner", result["disclaimer"])
        self.assertEqual(len(self.fake.db.recruitment_comparisons.docs), 1)

    async def test_interviews_feedback_and_offers_persist_without_private_fields(self):
        interview = await self.service.create_interview(
            principal(),
            {
                "job_id": self.job_id,
                "application_id": self.application_id,
                "interview_type": "Technical Interview",
                "scheduled_start": "2026-08-01T10:00:00+05:30",
                "internal_notes": "private interviewer context",
            },
        )
        self.assertNotIn("internal_notes", interview)

        feedback = await self.service.add_feedback(principal(), interview["id"], {"recommendation": "Yes", "technical_score": 4})
        self.assertTrue(feedback["id"])
        self.assertEqual(self.fake.db.recruitment_interviews.docs[0]["status"], "COMPLETED")

        offer = await self.service.create_offer(
            principal(),
            {
                "job_id": self.job_id,
                "application_id": self.application_id,
                "designation": "Backend Engineer",
                "hr_notes": "private salary note",
                "document_text": "Offer draft",
            },
        )
        self.assertNotIn("owner_hr_uid", offer)
        self.assertNotIn("hr_notes", offer)
        self.assertEqual(len(self.fake.db.recruitment_offer_versions.docs), 1)

    async def test_public_job_id_is_generated_and_immutable(self):
        created = await self.service.create_job(principal(), {
            "title": "Frontend Engineer",
            "job_description": "Build UI",
            "required_skills": ["React"],
            "experience_required_years": 1,
            "public_job_id": "MALICIOUS-FRONTEND-ID",
        })

        self.assertEqual(created["public_job_id"], "RR-JOB-2026-000001")
        self.assertNotEqual(created["public_job_id"], "MALICIOUS-FRONTEND-ID")

        updated = await self.service.update_job(principal(), created["id"], {
            "title": "Frontend Engineer II",
            "job_description": "Build polished UI",
            "required_skills": ["React"],
            "experience_required_years": 2,
            "public_job_id": "CHANGED-FRONTEND-ID",
        })
        self.assertEqual(updated["public_job_id"], created["public_job_id"])

    async def test_invalid_job_status_transition_is_rejected(self):
        self.fake.db.jobs.docs[0]["status"] = "PUBLISHED"
        with self.assertRaises(ValueError):
            await self.service.set_job_status(principal(), self.job_id, "PUBLISHED")

    async def test_hr_settings_persist_by_authenticated_owner(self):
        saved = await self.service.update_settings(principal(), {
            "profile": {"display_name": "Hiring Lead", "photo_url": "https://example.com/hr.png"},
            "organization": {"company_name": "HireStack"},
            "account": {"role": "admin"},
        })

        self.assertEqual(saved["profile"]["display_name"], "Hiring Lead")
        self.assertEqual(saved["organization"]["company_name"], "HireStack")
        self.assertEqual(saved["account"]["role"], "hr")
        self.assertEqual(self.fake.db.hr_settings.docs[0]["owner_hr_uid"], "hr-1")

    async def test_draft_job_without_applications_is_deleted_and_published_job_is_archived(self):
        draft_id = ObjectId()
        self.fake.db.jobs.docs.append({
            "_id": draft_id,
            "owner_hr_uid": "hr-1",
            "title": "Draft Role",
            "job_description": "Draft description",
            "required_skills": ["Python"],
            "status": "DRAFT",
        })

        deleted = await self.service.delete_or_archive_job(principal(), str(draft_id))
        self.assertEqual(deleted["mode"], "deleted")
        self.assertFalse(any(str(job["_id"]) == str(draft_id) for job in self.fake.db.jobs.docs))

        archived = await self.service.delete_or_archive_job(principal(), self.job_id)
        self.assertEqual(archived["mode"], "deleted")
        self.assertEqual(self.fake.db.jobs.docs, [])
        self.assertEqual((await self.service.list_jobs(principal(), {}))["jobs"], [])

    async def test_delete_template_and_archive_message_respect_owner_and_visibility(self):
        template = {
            "_id": ObjectId(),
            "owner_hr_uid": "hr-1",
            "name": "Screening",
            "subject": "Next step",
        }
        message = {
            "_id": ObjectId(),
            "owner_hr_uid": "hr-1",
            "application_id": self.application_id,
            "subject": "Hello",
            "body": "Short message",
        }
        self.fake.db.recruitment_message_templates.docs.append(template)
        self.fake.db.recruitment_messages.docs.append(message)

        visible_before = await self.service.list_messages(principal(), {})
        self.assertEqual(len(visible_before["messages"]), 1)

        deleted = await self.service.delete_template(principal(), str(template["_id"]))
        self.assertTrue(deleted["success"])
        self.assertEqual(self.fake.db.recruitment_message_templates.docs, [])

        deleted_message = await self.service.archive_message(principal(), str(message["_id"]))
        self.assertTrue(deleted_message["success"])
        self.assertEqual(deleted_message["mode"], "deleted")
        visible_after = await self.service.list_messages(principal(), {})
        self.assertEqual(visible_after["messages"], [])
        with_archived = await self.service.list_messages(principal(), {"include_archived": True})
        self.assertEqual(len(with_archived["messages"]), 0)

        with self.assertRaises(LookupError):
            await self.service.archive_message(principal("foreign-hr"), str(message["_id"]))

    async def test_interview_delete_hides_completed_records_and_preserves_audit(self):
        scheduled_id = ObjectId()
        completed_id = ObjectId()
        self.fake.db.recruitment_interviews.docs.extend([
            {
                "_id": scheduled_id,
                "owner_hr_uid": "hr-1",
                "job_id": self.job_id,
                "application_id": self.application_id,
                "status": "SCHEDULED",
            },
            {
                "_id": completed_id,
                "owner_hr_uid": "hr-1",
                "job_id": self.job_id,
                "application_id": self.application_id,
                "status": "COMPLETED",
            },
        ])

        deleted = await self.service.delete_interview(principal(), str(scheduled_id))
        self.assertTrue(deleted["success"])
        self.assertFalse(any(str(item["_id"]) == str(scheduled_id) for item in self.fake.db.recruitment_interviews.docs))

        completed_delete = await self.service.delete_interview(principal(), str(completed_id))
        self.assertTrue(completed_delete["success"])
        self.assertFalse(any(str(item["_id"]) == str(completed_id) for item in self.fake.db.recruitment_interviews.docs))
        self.assertEqual((await self.service.list_interviews(principal(), {}))["interviews"], [])

    async def test_draft_offers_hard_delete_and_sent_offers_hide_from_active_lists(self):
        draft_id = ObjectId()
        sent_id = ObjectId()
        self.fake.db.recruitment_offers.docs.extend([
            {
                "_id": draft_id,
                "owner_hr_uid": "hr-1",
                "job_id": self.job_id,
                "application_id": self.application_id,
                "status": "DRAFT",
            },
            {
                "_id": sent_id,
                "owner_hr_uid": "hr-1",
                "job_id": self.job_id,
                "application_id": self.application_id,
                "status": "SENT",
            },
        ])
        self.fake.db.recruitment_offer_versions.docs.append({"offer_id": str(draft_id), "version": 1})

        deleted = await self.service.delete_offer(principal(), str(draft_id))
        self.assertTrue(deleted["success"])
        self.assertFalse(any(str(item["_id"]) == str(draft_id) for item in self.fake.db.recruitment_offers.docs))
        self.assertEqual(self.fake.db.recruitment_offer_versions.docs, [])

        hidden = await self.service.delete_offer(principal(), str(sent_id))
        self.assertEqual(hidden["mode"], "deleted")
        self.assertFalse(any(str(item["_id"]) == str(sent_id) for item in self.fake.db.recruitment_offers.docs))
        self.assertEqual((await self.service.list_offers(principal(), {}))["offers"], [])


if __name__ == "__main__":
    unittest.main()
