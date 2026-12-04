"""Tests for hire purchase JSON export import."""

from __future__ import annotations

import json
import tempfile
from datetime import date
from pathlib import Path

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.clients.models.models import Client
from apps.companies.models.models import Company
from apps.hire_purchase.models import HirePurchaseRegistration
from apps.hire_purchase.services.export_import import (
    _add_months,
    _safe_email,
    import_hire_purchase_export,
    write_failed_export,
)
from apps.individuals.models.models import Individual

LOC_MEM_CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "hp-export-import-tests",
    }
}


SAMPLE_EXPORT = {
    "format": "hire_purchase_export",
    "version": 1,
    "exported_at": "2026-09-30T06:45:47.609101",
    "companies": [
        {
            "fins_number": "C001",
            "registration_name": "ABC Motors",
            "registration_number": "1/2000",
            "trading_name": "ABC Motors",
            "current_address": "1 Motor Way",
            "email": "abc@example.com",
            "mobile_phone": "0711000001, 0711000002",
            "industry": "Transport",
            "registration_date": "2000-01-15",
        },
        {
            "fins_number": "C002",
            "registration_name": "XYZ Finance",
            "registration_number": "2/2001",
            "trading_name": "XYZ Finance",
            "current_address": "2 Finance Ave",
            "email": "xyz@example.com",
            "mobile_phone": "0711000002",
            "industry": "Finance",
            "registration_date": "2001-02-20",
        },
    ],
    "individuals": [
        {
            "fins_number": "I001",
            "national_id": "630101123A45",
            "firstname": "Jane",
            "surname": "Doe",
            "dob": "1990-05-01",
            "gender": "female",
            "marital_status": "single",
            "address": "10 Main Street",
            "mobile": "0777123456",
            "identification_type": "national_id",
        }
    ],
    "currencies": [
        {"name_of_currency": "USD", "country": "America", "code": "USD"},
        {"name_of_currency": "Not Given", "country": "Not Given", "code": "Not Given"},
        {"name_of_currency": "ZWL", "country": "ZWL", "code": "ZWL"},
    ],
    "hire_purchases": [
        {
            "id": 1,
            "debtor_company": "C001",
            "debtor_individual": None,
            "financier_company": "C002",
            "agreement": "HP-ABC-001",
            "agreement_number": "HP-ABC-001",
            "asset_type": "Vehicles",
            "condition": "New",
            "purchase_amount": "25000.00",
            "installment_amount": "500.00",
            "installment_date": 5,
            "currency": "USD",
            "make": "Toyota",
            "model": "Hilux",
            "year": "2020",
            "reg_number": "ABC1234",
            "chasis": "CHS-001",
            "engine_number": "ENG-001",
            "serial": "SER-001",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
            "data_date": "2024-01-02",
            "data_source": "test",
            "is_closed": False,
            "total_paid_to_date": "1000.00",
        },
        {
            "id": 2,
            "debtor_company": None,
            "debtor_individual": "I001",
            "financier_company": "C002",
            "agreement": "HP-IND-001",
            "agreement_number": "HP-IND-001",
            "asset_type": "Car",
            "condition": "U",
            "purchase_amount": "15000.00",
            "installment_amount": "300.00",
            "installment_date": 10,
            "currency": "USD",
            "make": "Mazda",
            "model": "3",
            "year": "2018",
            "reg_number": "XYZ9876",
            "chasis": "CHS-002",
            "engine_number": "ENG-002",
            "serial": "SER-002",
            "agreement_start_date": "2023-06-01",
            "agreement_due_date": "2025-06-01",
            "data_date": "2023-06-02",
            "data_source": "test",
            "is_closed": False,
            "total_paid_to_date": "500.00",
        },
        {
            "id": 3,
            "debtor_company": None,
            "debtor_individual": None,
            "financier_company": "C002",
            "agreement": "HP-SKIP-001",
            "agreement_number": "HP-SKIP-001",
            "asset_type": "Vehicles",
            "condition": "New",
            "purchase_amount": "1000.00",
            "installment_amount": "50.00",
            "installment_date": 1,
            "currency": "USD",
            "make": "Skip",
            "model": "Me",
            "year": "2021",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2025-01-01",
            "data_date": "2024-01-01",
            "data_source": "test",
            "is_closed": False,
            "total_paid_to_date": "0",
        },
    ],
}


@override_settings(CACHES=LOC_MEM_CACHE)
class HirePurchaseExportImportTests(TestCase):
    def _write_export(self, payload: dict) -> Path:
        handle = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        )
        with handle:
            json.dump(payload, handle)
        return Path(handle.name)

    def test_normalizes_source_email_prefix(self):
        self.assertEqual(
            _safe_email("EMAIL:pmunyaradzi@deveneng.co.zw"),
            "pmunyaradzi@deveneng.co.zw",
        )

    def test_imports_and_links_company_and_individual_debtors(self):
        path = self._write_export(SAMPLE_EXPORT)
        try:
            result = import_hire_purchase_export(path)
        finally:
            path.unlink(missing_ok=True)

        abc = Company.objects.get(external_reference="C001")
        xyz = Company.objects.get(external_reference="C002")
        self.assertEqual(abc.registration_name, "ABC Motors")
        self.assertEqual(xyz.registration_name, "XYZ Finance")
        self.assertEqual(abc.profile.mobile_phone, "0711000001")
        self.assertEqual(abc.branches.get(is_headquarters=True).phone, "0711000001")

        individual = Individual.objects.get(external_reference="I001")
        self.assertEqual(individual.first_name, "Jane")
        self.assertEqual(individual.last_name, "Doe")

        company_hp = HirePurchaseRegistration.objects.get(agreement_number="HP-ABC-001")
        self.assertEqual(company_hp.purchaser_type, "company")
        self.assertEqual(company_hp.purchaser_company.company, abc)
        self.assertIsNone(company_hp.purchaser_individual)
        self.assertIsInstance(company_hp.financier, Client)
        self.assertEqual(company_hp.financier.linked_company_branch.company, xyz)
        self.assertEqual(company_hp.currency.code, "USD")
        self.assertEqual(company_hp.asset_category, "vehicles")
        self.assertEqual(company_hp.condition, "new")

        individual_hp = HirePurchaseRegistration.objects.get(
            agreement_number="HP-IND-001"
        )
        self.assertEqual(individual_hp.purchaser_type, "individual")
        self.assertEqual(individual_hp.purchaser_individual, individual)
        self.assertIsNone(individual_hp.purchaser_company)
        self.assertEqual(individual_hp.financier.linked_company_branch.company, xyz)
        self.assertEqual(individual_hp.condition, "second_hand")

        self.assertFalse(
            HirePurchaseRegistration.objects.filter(
                agreement_number="HP-SKIP-001"
            ).exists()
        )
        self.assertEqual(result.hire_purchases_created, 2)
        self.assertEqual(len(result.skipped), 1)
        self.assertIn("no debtor", result.skipped[0])

    def test_second_run_updates_without_duplicating(self):
        path = self._write_export(SAMPLE_EXPORT)
        try:
            first = import_hire_purchase_export(path)
            second = import_hire_purchase_export(path)
        finally:
            path.unlink(missing_ok=True)

        self.assertEqual(Company.objects.filter(external_reference="C001").count(), 1)
        self.assertEqual(
            Individual.objects.filter(external_reference="I001").count(), 1
        )
        self.assertEqual(
            HirePurchaseRegistration.objects.filter(
                agreement_number="HP-ABC-001"
            ).count(),
            1,
        )
        self.assertEqual(first.hire_purchases_created, 2)
        self.assertEqual(second.hire_purchases_updated, 2)
        self.assertEqual(second.hire_purchases_created, 0)

UNIMPORTABLE_EXPORT = {
    "format": "hire_purchase_export",
    "version": 1,
    "companies": [
        {"fins_number": "C001", "registration_name": "ABC Motors"},
        {"fins_number": "C002", "registration_name": "XYZ Finance"},
        {"registration_name": "No Fins Ltd"},
    ],
    "individuals": [{"firstname": "No", "surname": "Ids"}],
    "currencies": [{"name_of_currency": "USD", "country": "America", "code": "USD"}],
    "hire_purchases": [
        {
            "id": 10,
            "debtor_company": None,
            "debtor_individual": None,
            "financier_company": "C002",
            "agreement_number": "HP-10",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
        },
        {
            "id": 11,
            "debtor_company": "UNKNOWN",
            "debtor_individual": None,
            "financier_company": "C002",
            "agreement_number": "HP-11",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
        },
        {
            "id": 12,
            "debtor_company": "C001",
            "financier_company": "C002",
            "agreement_number": "HP-12",
            "agreement_start_date": "0001-01-01",
            "agreement_due_date": "0001-01-01",
            "data_date": None,
            "date_created": None,
        },
        {
            "id": 13,
            "debtor_company": "C001",
            "financier_company": None,
            "agreement_number": "HP-13",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
        },
        {
            "id": 14,
            "debtor_company": "C001",
            "financier_company": "C002",
            "agreement_number": "HP-14",
            "make": "Toyota",
            "reg_number": "AAA111",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
        },
        {
            "id": 15,
            "debtor_company": "C001",
            "financier_company": "C002",
            "agreement_number": "HP-15",
            "make": "Toyota",
            "reg_number": "AAA111",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
        },
    ],
}


@override_settings(CACHES=LOC_MEM_CACHE)
class HirePurchaseFailedRecordReasonTests(TestCase):
    def test_failed_records_explain_why_each_row_was_skipped(self):
        handle = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        )
        with handle:
            json.dump(UNIMPORTABLE_EXPORT, handle)
        export_path = Path(handle.name)
        failed_path = export_path.with_suffix(".failed.json")
        try:
            result = import_hire_purchase_export(export_path)
            write_failed_export(failed_path, result)
            written = json.loads(failed_path.read_text(encoding="utf-8"))
        finally:
            export_path.unlink(missing_ok=True)
            failed_path.unlink(missing_ok=True)

        reasons = {
            (record["section"], record["record"].get("id")): record["reason"]
            for record in written["failed_records"]
        }

        self.assertIn("no debtor", reasons[("hire_purchases", 10)])
        self.assertIn(
            "unknown debtor_company UNKNOWN", reasons[("hire_purchases", 11)]
        )
        # Row 12 has no usable agreement dates but is still imported: the start
        # falls back to today and the due date is randomized.
        self.assertNotIn(("hire_purchases", 12), reasons)
        self.assertIn("no financier", reasons[("hire_purchases", 13)])
        self.assertIn("duplicate asset identity", reasons[("hire_purchases", 15)])
        self.assertEqual(reasons[("companies", None)], "missing fins_number")
        self.assertEqual(
            reasons[("individuals", None)], "missing fins_number and national_id"
        )

        for record in written["failed_records"]:
            self.assertNotIn("no reason recorded", record["reason"])
            self.assertFalse(
                record["reason"].strip().endswith("skipped"),
                f"unexplained reason: {record['reason']}",
            )

        self.assertEqual(HirePurchaseRegistration.objects.count(), 2)
        self.assertTrue(
            HirePurchaseRegistration.objects.filter(agreement_number="HP-14").exists()
        )

        defaulted = HirePurchaseRegistration.objects.get(agreement_number="HP-12")
        today = timezone.now().date()
        self.assertEqual(defaulted.agreement_start_date, today)
        self.assertEqual(defaulted.data_date, today)
        self.assertGreaterEqual(defaulted.agreement_end_date, _add_months(today, 12))
        self.assertLessEqual(defaulted.agreement_end_date, _add_months(today, 60))
        self.assertEqual(result.hire_purchases_start_defaulted, 1)
        self.assertEqual(result.hire_purchases_end_randomized, 1)


DATE_FALLBACK_EXPORT = {
    "format": "hire_purchase_export",
    "version": 1,
    "companies": [
        {"fins_number": "C001", "registration_name": "ABC Motors"},
        {"fins_number": "C002", "registration_name": "XYZ Finance"},
    ],
    "individuals": [],
    "currencies": [],
    "hire_purchases": [
        {
            "id": 1,
            "debtor_company": "C001",
            "financier_company": "C002",
            "agreement_number": "HP-NODATE",
            "make": "Nissan",
            "agreement_start_date": "0001-01-01",
            "agreement_due_date": None,
            "data_date": None,
            "date_created": None,
        },
        {
            "id": 2,
            "debtor_company": "C001",
            "financier_company": "C002",
            "agreement_number": "HP-DATADATE",
            "make": "Mazda",
            "agreement_start_date": None,
            "agreement_due_date": None,
            "data_date": "2021-03-04",
            "date_created": "2021-04-05",
        },
        {
            "id": 3,
            "debtor_company": "C001",
            "financier_company": "C002",
            "agreement_number": "HP-NODUE",
            "make": "Honda",
            "agreement_start_date": "2020-01-31",
            "agreement_due_date": "0001-01-01",
            "data_date": "2020-02-01",
        },
        {
            "id": 4,
            "debtor_company": "C001",
            "financier_company": "C002",
            "agreement_number": "HP-EXPLICIT",
            "make": "Toyota",
            "agreement_start_date": "2019-05-06",
            "agreement_due_date": "2023-05-06",
            "data_date": "2019-05-07",
        },
    ],
}


@override_settings(CACHES=LOC_MEM_CACHE)
class HirePurchaseDateFallbackTests(TestCase):
    def _write_export(self, payload: dict) -> Path:
        handle = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        )
        with handle:
            json.dump(payload, handle)
        return Path(handle.name)

    def _import(self, payload: dict = DATE_FALLBACK_EXPORT):
        path = self._write_export(payload)
        try:
            return import_hire_purchase_export(path)
        finally:
            path.unlink(missing_ok=True)

    def test_missing_start_defaults_to_today_and_end_is_randomized(self):
        result = self._import()
        today = timezone.now().date()
        hp = HirePurchaseRegistration.objects.get(agreement_number="HP-NODATE")
        self.assertEqual(hp.agreement_start_date, today)
        self.assertEqual(hp.data_date, today)
        self.assertGreaterEqual(hp.agreement_end_date, _add_months(today, 12))
        self.assertLessEqual(hp.agreement_end_date, _add_months(today, 60))
        self.assertEqual(result.hire_purchases_start_defaulted, 2)
        self.assertEqual(result.hire_purchases_end_randomized, 3)
        self.assertEqual(result.hire_purchases_created, 4)
        self.assertEqual(result.skipped, [])

    def test_data_date_still_wins_over_today(self):
        self._import()
        hp = HirePurchaseRegistration.objects.get(agreement_number="HP-DATADATE")
        self.assertEqual(hp.agreement_start_date, date(2021, 3, 4))
        self.assertEqual(hp.data_date, date(2021, 3, 4))
        self.assertGreaterEqual(
            hp.agreement_end_date, _add_months(date(2021, 3, 4), 12)
        )
        self.assertLessEqual(hp.agreement_end_date, _add_months(date(2021, 3, 4), 60))

    def test_known_start_with_blank_due_randomizes_from_that_start(self):
        self._import()
        hp = HirePurchaseRegistration.objects.get(agreement_number="HP-NODUE")
        self.assertEqual(hp.agreement_start_date, date(2020, 1, 31))
        self.assertGreaterEqual(
            hp.agreement_end_date, _add_months(date(2020, 1, 31), 12)
        )
        self.assertLessEqual(hp.agreement_end_date, _add_months(date(2020, 1, 31), 60))

    def test_provided_dates_are_preserved(self):
        self._import()
        hp = HirePurchaseRegistration.objects.get(agreement_number="HP-EXPLICIT")
        self.assertEqual(hp.agreement_start_date, date(2019, 5, 6))
        self.assertEqual(hp.agreement_end_date, date(2023, 5, 6))

    def test_randomized_end_date_is_stable_across_runs(self):
        first = self._import()
        second = self._import()
        first_end = HirePurchaseRegistration.objects.get(
            agreement_number="HP-NODATE"
        ).agreement_end_date
        second_end = HirePurchaseRegistration.objects.get(
            agreement_number="HP-NODATE"
        ).agreement_end_date
        self.assertEqual(first_end, second_end)
        self.assertEqual(first.hire_purchases_end_randomized, 3)
        self.assertEqual(second.hire_purchases_created, 0)
        self.assertEqual(second.hire_purchases_updated, 4)

    def test_add_months_clamps_to_end_of_short_month(self):
        self.assertEqual(_add_months(date(2024, 1, 31), 1), date(2024, 2, 29))
        self.assertEqual(_add_months(date(2023, 1, 31), 1), date(2023, 2, 28))
        self.assertEqual(_add_months(date(2020, 8, 31), 6), date(2021, 2, 28))


FINCHECK_EXPORT = {
    "format": "hire_purchase_export",
    "version": 1,
    "companies": [
        {"fins_number": "C001", "registration_name": "ABC Motors"},
        {"fins_number": "fincheck", "registration_name": "FINCHECK (PVT) LTD"},
    ],
    "individuals": [],
    "currencies": [],
    "hire_purchases": [
        {
            "id": 1,
            "debtor_company": "C001",
            "financier_company": "fincheck",
            "agreement_number": "HP-FIN-FINCHECK",
            "make": "Nissan",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
        },
        {
            "id": 2,
            "debtor_company": "fincheck",
            "financier_company": "C001",
            "agreement_number": "HP-DEB-FINCHECK",
            "make": "Mazda",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
        },
        {
            "id": 3,
            "debtor_company": "C001",
            "financier_company": " FINCHECK ",
            "agreement_number": "HP-CASE-FINCHECK",
            "make": "Honda",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
        },
        {
            "id": 4,
            "debtor_company": "C001",
            "financier_company": "C001",
            "agreement_number": "HP-KEPT",
            "make": "Toyota",
            "agreement_start_date": "2024-01-01",
            "agreement_due_date": "2026-01-01",
        },
    ],
}


@override_settings(CACHES=LOC_MEM_CACHE)
class HirePurchaseFincheckExclusionTests(TestCase):
    def test_rows_with_fincheck_as_financier_or_debtor_are_not_imported(self):
        handle = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        )
        with handle:
            json.dump(FINCHECK_EXPORT, handle)
        export_path = Path(handle.name)
        try:
            result = import_hire_purchase_export(export_path)
        finally:
            export_path.unlink(missing_ok=True)

        self.assertFalse(
            HirePurchaseRegistration.objects.filter(
                agreement_number__contains="FINCHECK"
            ).exists()
        )
        self.assertTrue(
            HirePurchaseRegistration.objects.filter(
                agreement_number="HP-KEPT"
            ).exists()
        )
        self.assertEqual(result.hire_purchases_created, 1)
        self.assertEqual(result.hire_purchases_excluded, 3)
        self.assertEqual(len(result.excluded), 3)
        self.assertEqual(result.skipped, [])
        self.assertEqual(result.failed_records, [])
        self.assertTrue(
            any("financier is fincheck" in item for item in result.excluded)
        )
        self.assertTrue(any("debtor is fincheck" in item for item in result.excluded))
