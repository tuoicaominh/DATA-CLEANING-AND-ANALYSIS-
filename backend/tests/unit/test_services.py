import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.api.middlewares.authentication import require_current_user
from app.api.routes import analysis, files
from app.api.routes import processing as processing_routes
from app.api.routes.health import health_check
from app.models.processing_job import ProcessingJob
from app.modules.authentication import service as auth
from app.modules.processing import service as processing
from app.modules.processing.data_io import read_dataset
from app.utils.security import create_access_token, hash_password, verify_password
from app.validators.auth import ChangePasswordRequest, RegisterRequest
from app.validators.processing import CleaningActionRequest, CreateProcessingJobRequest


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.user = SimpleNamespace(id=12, email="user@example.com", full_name="Test User",
                                    is_active=True, hashed_password=hash_password("original password"))

    def test_registration_trims_name_and_passes_password_hash_to_repository(self):
        with (
            patch.object(auth.repository, "get_user_by_email", return_value=None),
            patch.object(auth.repository, "create_user", return_value=self.user) as create,
        ):
            result = auth.register_user(self.db, email=" USER@example.com ", full_name=" Test User ", password="new password")
        self.assertIs(result, self.user)
        self.assertEqual(create.call_args.kwargs["email"], self.user.email)
        self.assertEqual(create.call_args.kwargs["full_name"], "Test User")
        self.assertTrue(verify_password("new password", create.call_args.kwargs["hashed_password"]))

    def test_registration_rolls_back_when_email_is_inserted_concurrently(self):
        cause = Exception()
        cause.sqlstate = "23505"
        error = IntegrityError(None, None, cause)
        with (
            patch.object(auth.repository, "get_user_by_email", return_value=None),
            patch.object(auth.repository, "create_user", side_effect=error),
            self.assertRaises(auth.EmailAlreadyRegistered),
        ):
            auth.register_user(self.db, email=self.user.email, full_name=self.user.full_name, password="new password")
        self.db.rollback.assert_called_once()

    def test_sign_in_checks_password_and_account_status(self):
        with patch.object(auth.repository, "get_user_by_email", return_value=self.user):
            self.assertIsNone(auth.sign_in(self.db, self.user.email, "wrong"))
            response = auth.sign_in(self.db, self.user.email, "original password")
            self.assertEqual(response.user.id, self.user.id)
            self.assertEqual(response.token_type, "bearer")
            self.user.is_active = False
            self.assertIsNone(auth.sign_in(self.db, self.user.email, "original password"))

    def test_change_password_requires_current_password_before_commit(self):
        previous_hash = self.user.hashed_password
        with self.assertRaises(auth.IncorrectCurrentPassword):
            auth.change_password(self.db, self.user, "wrong", "different password")
        self.db.commit.assert_not_called()
        self.assertEqual(self.user.hashed_password, previous_hash)
        auth.change_password(self.db, self.user, "original password", "different password")
        self.db.refresh.assert_called_with(self.user, with_for_update=True)
        self.db.commit.assert_called_once()
        self.assertTrue(verify_password("different password", self.user.hashed_password))

    def test_authentication_middleware_requires_valid_token_and_active_user(self):
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=create_access_token("12"))
        with patch.object(auth.repository, "get_user_by_id", return_value=self.user) as lookup:
            for invalid in [None, HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid")]:
                with self.subTest(credentials=invalid), self.assertRaises(HTTPException) as raised:
                    require_current_user(invalid, self.db)
                self.assertEqual(raised.exception.status_code, 401)
            lookup.assert_not_called()
            self.assertIs(require_current_user(credentials, self.db), self.user)
            lookup.assert_called_once_with(self.db, 12)
            self.user.is_active = False
            with self.assertRaises(HTTPException) as raised:
                require_current_user(credentials, self.db)
            self.assertEqual(raised.exception.status_code, 401)

    def test_auth_validators_check_name_confirmation_and_password_reuse(self):
        base = dict(email="user@example.com", full_name=" Test User ", password="original password",
                    confirm_password="original password")
        self.assertEqual(RegisterRequest(**base).full_name, "Test User")
        for invalid in [{"full_name": "   "}, {"email": "invalid"}, {"confirm_password": "different password"}]:
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                RegisterRequest(**(base | invalid))
        with self.assertRaises(ValidationError):
            ChangePasswordRequest(current_password=base["password"], new_password=base["password"],
                                  confirm_password=base["password"])


class ProcessingServiceTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        storage = patch.object(processing.settings, "storage_root", self.root)
        storage.start()
        self.addCleanup(storage.stop)
        self.db = Mock()
        self.db.scalars.return_value.all.return_value = []
        self.db.add.side_effect = self.capture_job
        self.file = SimpleNamespace(id=8, stored_path="input.csv", file_format="csv", original_name="input.csv")
        (self.root / "input.csv").write_text("name\n Lan \n", encoding="utf-8")

    def capture_job(self, record):
        if isinstance(record, ProcessingJob):
            record.id = 10
            self.db.get.return_value = record

    def test_storage_resolves_paths_only_within_root(self):
        self.assertEqual(processing.stored_path("input.csv"), (self.root / "input.csv").resolve())
        with self.assertRaises(ValueError):
            processing.stored_path("../outside.csv")

    def test_empty_and_unsupported_actions_fail_before_database_work(self):
        for actions in [[], [CleaningActionRequest.model_construct(type="unknown")]]:
            with self.subTest(actions=actions), self.assertRaises(HTTPException) as raised:
                processing.create_and_run_job(self.db, data_file=self.file, user_id=12, actions=actions)
            self.assertEqual(raised.exception.status_code, 422)
        self.db.add.assert_not_called()

    def test_job_writes_cleaned_output_and_reports_original_rows(self):
        action = CleaningActionRequest(type="normalize_format")
        with patch.object(processing, "save_quality_report") as report, patch.object(processing, "_job_payload"):
            processing.create_and_run_job(self.db, data_file=self.file, user_id=12, actions=[action])
        self.assertEqual(self.db.get.return_value.status, "COMPLETED")
        self.assertEqual(report.call_args.args[3], [[" Lan "]])
        output, = (self.root / "outputs" / "12").glob("*.csv")
        self.assertEqual(read_dataset(output, "csv"), (["name"], [["Lan"]]))
        self.db.rollback.assert_not_called()

    def test_job_rolls_back_and_removes_output_when_reporting_fails(self):
        action = CleaningActionRequest(type="normalize_format")
        with patch.object(processing, "save_quality_report", side_effect=RuntimeError("report failed")):
            processing.create_and_run_job(self.db, data_file=self.file, user_id=12, actions=[action])
        self.db.rollback.assert_called_once()
        self.assertEqual(self.db.get.return_value.status, "FAILED")
        self.assertEqual(self.db.get.return_value.error_message, "report failed")
        self.assertEqual(list((self.root / "outputs" / "12").glob("*.csv")), [])


class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_upload_rejects_invalid_name_type_and_size(self):
        db = Mock()
        user = SimpleNamespace(id=12)
        for name, length, status in [
            ("nested/sample.csv", "0", 400),
            ("sample.txt", "0", 400),
            ("sample.csv", str(files.MAX_FILE_SIZE + 1), 413),
            ("sample.csv", "invalid", 400),
        ]:
            request = SimpleNamespace(headers={"content-length": length})
            with self.subTest(name=name, length=length), self.assertRaises(HTTPException) as raised:
                await files.upload_file(uuid4(), request, name, user, db)
            self.assertEqual(raised.exception.status_code, status)
        self.assertEqual(db.mock_calls, [])

    def test_missing_resources_are_reported_as_not_found(self):
        db = Mock()
        db.scalar.return_value = None
        db.execute.return_value.one_or_none.return_value = None
        user = SimpleNamespace(id=12)
        payload = CreateProcessingJobRequest(actions=[CleaningActionRequest(type="normalize_format")])
        for endpoint, arguments in [
            (files.read_file, (8,)),
            (files.list_file_columns, (8,)),
            (processing_routes.create_processing_job, (8, payload)),
            (processing_routes.download_processing_output, (8,)),
            (analysis.get_cleaned_file_statistics, (8,)),
            (analysis.get_cleaned_file_comparison, (8, 1, 2)),
            (analysis.get_cleaned_file_quality, (8, 0, 25)),
        ]:
            with self.subTest(endpoint=endpoint.__name__), self.assertRaises(HTTPException) as raised:
                endpoint(*arguments, user=user, db=db)
            self.assertEqual(raised.exception.status_code, 404)


class HealthTests(unittest.TestCase):
    def test_health_payload(self):
        self.assertEqual(health_check(), {"status": "ok"})
