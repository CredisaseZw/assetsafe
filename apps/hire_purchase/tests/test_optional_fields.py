"""Hire purchase create allows a missing agreement number and instalment."""

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from rest_framework.test import APIRequestFactory

from apps.clients.models.models import Client
from apps.common.utils.seed_lookups import seed_system_lookup_options
from apps.hire_purchase.api.serializers import HirePurchaseRegistrationSerializer
from apps.hire_purchase.models import HirePurchaseRegistration
from apps.individuals.models.models import Individual

User = get_user_model()


class HirePurchaseOptionalFieldsTests(TestCase):
    def setUp(self):
        seed_system_lookup_options()
        self.user = User.objects.create_user(
            username="hp-staff",
            email="hp-staff@test.com",
            password="pass",
            is_staff=True,
        )
        self.financier_party = Individual.objects.create(
            first_name="Fin",
            last_name="Ancier",
            identification_type="national_id",
            identification_number="11111111A11",
        )
        self.purchaser = Individual.objects.create(
            first_name="Pur",
            last_name="Chaser",
            identification_type="national_id",
            identification_number="22222222B22",
        )
        self.financier = Client.objects.create(
            client_content_type=ContentType.objects.get_for_model(Individual),
            client_object_id=self.financier_party.id,
            name="Financier Co",
        )

    def _payload(self, **overrides):
        payload = {
            "financier": self.financier.id,
            "purchaser_individual": self.purchaser.id,
            "asset_category": "equipment",
            "make": "Make",
            "serial_number": "SN-1",
            "purchase_amount": "1000.00",
            "agreement_start_date": "2026-01-01",
            "agreement_end_date": "2027-01-01",
        }
        payload.update(overrides)
        return payload

    def _serializer(self, **overrides):
        request = APIRequestFactory().post("/api/hire-purchase/")
        request.user = self.user
        return HirePurchaseRegistrationSerializer(
            data=self._payload(**overrides),
            context={"request": request},
        )

    def test_create_without_agreement_or_instalment(self):
        serializer = self._serializer()
        self.assertTrue(serializer.is_valid(), serializer.errors)
        record = serializer.save()

        self.assertIsNone(record.agreement_number)
        self.assertIsNone(record.instalment_amount)
        self.assertIsNone(record.instalment_day)
        self.assertEqual(record.balance, Decimal("1000.00"))
        self.assertEqual(record.agreement_start_date, date(2026, 1, 1))

    def test_blank_agreement_number_is_stored_as_null(self):
        serializer = self._serializer(agreement_number="  ", serial_number="SN-BLANK")
        self.assertTrue(serializer.is_valid(), serializer.errors)
        record = serializer.save()
        self.assertIsNone(record.agreement_number)

    def test_second_record_without_agreement_number_is_allowed(self):
        first = self._serializer(serial_number="SN-A")
        second = self._serializer(serial_number="SN-B", make="Other")
        self.assertTrue(first.is_valid(), first.errors)
        self.assertTrue(second.is_valid(), second.errors)
        first.save()
        second.save()
        self.assertEqual(
            HirePurchaseRegistration.objects.filter(
                agreement_number__isnull=True
            ).count(),
            2,
        )

    def test_duplicate_agreement_number_is_rejected(self):
        first = self._serializer(agreement_number="HP-1", serial_number="SN-A")
        self.assertTrue(first.is_valid(), first.errors)
        first.save()

        second = self._serializer(
            agreement_number="HP-1", serial_number="SN-B", make="Other"
        )
        self.assertFalse(second.is_valid())
        self.assertIn("agreement_number", second.errors)
