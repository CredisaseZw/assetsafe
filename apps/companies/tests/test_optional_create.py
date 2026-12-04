"""Company create allows the fields called out as optional, without phone formatting."""

from django.test import TestCase

from apps.common.models.models import City, Country, Province, Suburb
from apps.common.utils.lookups import invalidate_industry_lookup_cache
from apps.common.utils.seed_lookups import seed_system_lookup_options
from apps.companies.api.serializers import CompanyCreateSerializer
from apps.companies.models.models import Company


class CompanyCreateOptionalFieldsTests(TestCase):
    def setUp(self):
        seed_system_lookup_options()
        invalidate_industry_lookup_cache()
        country = Country.objects.create(
            name="Zimbabwe",
            code="ZWE",
            dial_code="+263",
            currency_code="USD",
            currency_name="Dollar",
        )
        province = Province.objects.create(country=country, name="Harare", code="HRE")
        city = City.objects.create(province=province, name="Harare")
        self.suburb = Suburb.objects.create(city=city, name="Avondale")

    def _payload(self, **overrides):
        payload = {
            "registration_name": "Optional Co",
            "industry": "finance",
            "profile": {},
            "addresses": [
                {
                    "address_type": "physical",
                    "is_primary": True,
                    "street_address": "1 Main",
                    "suburb_id": self.suburb.id,
                }
            ],
        }
        payload.update(overrides)
        return payload

    def test_create_without_optional_identity_or_contact_fields(self):
        serializer = CompanyCreateSerializer(
            data=self._payload(
                registration_number=None,
                trading_name=None,
                legal_status=None,
            )
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        company = serializer.save()

        self.assertIsNone(company.registration_number)
        self.assertIsNone(company.trading_name)
        self.assertIsNone(company.legal_status)
        self.assertIsNone(company.profile.email)
        self.assertIsNone(company.profile.mobile_phone)
        self.assertIsNone(company.profile.landline_phone)

    def test_blank_trading_name_does_not_collide(self):
        first = CompanyCreateSerializer(
            data=self._payload(registration_name="First Co")
        )
        self.assertTrue(first.is_valid(), first.errors)
        first.save()

        second = CompanyCreateSerializer(
            data=self._payload(registration_name="Second Co", trading_name="")
        )
        self.assertTrue(second.is_valid(), second.errors)
        second.save()
        self.assertEqual(Company.objects.filter(trading_name__isnull=True).count(), 2)

    def test_phone_is_stored_without_zimbabwe_format(self):
        serializer = CompanyCreateSerializer(
            data=self._payload(
                registration_name="Phone Co",
                profile={
                    "mobile_phone": "0775125458",
                    "landline_phone": "020 7946 0000",
                },
            )
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        company = serializer.save()
        self.assertEqual(company.profile.mobile_phone, "0775125458")
        self.assertEqual(company.profile.landline_phone, "020 7946 0000")
