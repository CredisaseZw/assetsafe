"""
models.py — Hire Purchase
"""

from __future__ import annotations

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import (
    Currency,
)
from apps.clients.models import Client
from apps.common.models.base_models import BaseModelWithUser


class HirePurchaseRegistration(BaseModelWithUser):
    """
    An asset held under a Hire Purchase agreement.

    Lifecycle
    ---------
    * ``Active`` — ``agreement_end_date`` has not yet arrived.
    * ``Pending Closure Confirmation`` — ``agreement_end_date`` has passed but
      the financier has not confirmed closure (the agreement may have been
      extended without the system being updated).
    * ``Closed`` — ``closure_confirmed=True``; the financier has acknowledged
      that the agreement has ended.
    """

    # ---- Financier ----
    financier = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="hp_records_as_financier",
        db_index=True,
        verbose_name=_("Financier"),
    )
    data_date = models.DateField(
        default=timezone.now,
        verbose_name=_("Data Date"),
        help_text=_("Date the record is lodged; defaults to today."),
    )
    data_source_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name=_("Data Source Name"),
    )
    data_source_position = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name=_("Data Source Position"),
    )

    # ---- Purchaser ----
    purchaser_type = models.CharField(
        max_length=20,
        db_index=True,
        verbose_name=_("Purchaser Type"),
    )
    purchaser_individual = models.ForeignKey(
        "individuals.Individual",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="hp_records_as_purchaser",
        db_index=True,
        verbose_name=_("Purchaser (Individual)"),
    )
    purchaser_company = models.ForeignKey(
        "companies.CompanyBranch",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="hp_records_as_purchaser",
        db_index=True,
        verbose_name=_("Purchaser (Company Branch)"),
    )

    # ---- Agreement & asset details ----
    agreement_number = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        verbose_name=_("Agreement Number"),
        help_text=_("The financier's own agreement reference number."),
    )
    asset_category = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name=_("Asset Category"),
        help_text=_("High-level category from managed base asset types."),
    )
    asset_type = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name=_("Asset Type"),
        help_text=_("Free-text subtype describing the asset within its category."),
    )
    make = models.CharField(max_length=100, blank=True, verbose_name=_("Make"))
    model = models.CharField(max_length=100, blank=True, verbose_name=_("Model"))
    year_of_make = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Year of Make"),
    )
    condition = models.CharField(
        max_length=20,
        blank=True,
        verbose_name=_("Condition"),
    )
    mv_registration_number = models.CharField(
        max_length=50,
        blank=True,
        db_index=True,
        verbose_name=_("MV Registration Number"),
    )
    chassis_number = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name=_("Chassis Number"),
    )
    engine_number = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Engine Number"),
    )
    serial_number = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name=_("Serial Number"),
    )

    # ---- Financials ----
    currency = models.ForeignKey(
        Currency, on_delete=models.PROTECT, null=True, blank=True
    )
    purchase_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name=_("Purchase Amount"),
        help_text=_("Total contractual amount to be paid over the HP period."),
    )
    instalment_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        verbose_name=_("Instalment Amount"),
    )
    instalment_day = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(31)],
        verbose_name=_("Instalment Day"),
        help_text=_("Day-of-month (dd) when each instalment falls due."),
    )
    total_paid_to_date = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name=_("Total Paid to Date"),
    )
    balance = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name=_("Balance"),
        help_text=_("Stored derived value: purchase_amount - total_paid_to_date."),
    )

    # ---- Agreement window ----
    agreement_start_date = models.DateField(
        null=True,
        blank=True,
        db_index=True,
        verbose_name=_("Agreement Start Date"),
    )
    agreement_end_date = models.DateField(
        null=True,
        blank=True,
        db_index=True,
        verbose_name=_("Agreement End Date"),
    )
    lodge_date = models.DateField(
        auto_now_add=True,
        editable=False,
        db_index=True,
        verbose_name=_("Lodge Date"),
    )

    # ---- Closure tracking ----
    closure_confirmed = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Closure Confirmed"),
        help_text=_(
            "Financier must actively confirm when an agreement closes. "
            "Until confirmed, an ended agreement is counted as 'Pending Closure Confirmation'."
        ),
    )
    closure_confirmed_at = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        verbose_name=_("Closure Confirmed At"),
    )

    class Meta:
        ordering = ["-lodge_date"]
        verbose_name = _("Hire Purchase Registration")
        verbose_name_plural = _("Hire Purchase Registrations")
        indexes = [
            # Dashboard active-agreement range filter.
            models.Index(
                fields=["agreement_start_date", "agreement_end_date"],
                name="hp_agreement_period_idx",
            ),
            # Pending-closure filter.
            models.Index(
                fields=["closure_confirmed", "agreement_end_date"],
                name="hp_closure_status_idx",
            ),
            # Per-financier closure status (used by the financier search feature).
            models.Index(
                fields=["financier", "closure_confirmed"],
                name="hp_financier_closure_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                check=(
                    (
                        Q(purchaser_type="individual")
                        & Q(
                            purchaser_individual__isnull=False,
                            purchaser_company__isnull=True,
                        )
                    )
                    | (
                        Q(purchaser_type="company")
                        & Q(
                            purchaser_individual__isnull=True,
                            purchaser_company__isnull=False,
                        )
                    )
                ),
                name="hp_exclusive_purchaser",
                violation_error_message=_(
                    "Purchaser type must match the provided purchaser (Individual or Company Branch), and only one must be provided."
                ),
            ),
            models.UniqueConstraint(
                fields=[
                    "financier",
                    "purchaser_individual",
                    "make",
                    "mv_registration_number",
                ],
                condition=~Q(mv_registration_number="")
                & Q(purchaser_individual__isnull=False),
                name="hp_uniq_mv_reg_ind",
            ),
            models.UniqueConstraint(
                fields=[
                    "financier",
                    "purchaser_company",
                    "make",
                    "mv_registration_number",
                ],
                condition=~Q(mv_registration_number="")
                & Q(purchaser_company__isnull=False),
                name="hp_uniq_mv_reg_comp",
            ),
            models.UniqueConstraint(
                fields=["financier", "purchaser_individual", "make", "serial_number"],
                condition=~Q(serial_number="") & Q(purchaser_individual__isnull=False),
                name="hp_uniq_serial_ind",
            ),
            models.UniqueConstraint(
                fields=["financier", "purchaser_company", "make", "serial_number"],
                condition=~Q(serial_number="") & Q(purchaser_company__isnull=False),
                name="hp_uniq_serial_comp",
            ),
            models.UniqueConstraint(
                fields=["financier", "purchaser_individual", "make"],
                condition=Q(mv_registration_number="", serial_number="")
                & Q(purchaser_individual__isnull=False),
                name="hp_uniq_no_id_ind",
            ),
            models.UniqueConstraint(
                fields=["financier", "purchaser_company", "make"],
                condition=Q(mv_registration_number="", serial_number="")
                & Q(purchaser_company__isnull=False),
                name="hp_uniq_no_id_comp",
            ),
        ]

    @property
    def purchaser(self):
        return self.purchaser_individual or self.purchaser_company

    def save(self, *args, **kwargs):
        if self.purchaser_individual:
            self.purchaser_type = "individual"
        elif self.purchaser_company:
            self.purchaser_type = "company"

        if self.purchase_amount is not None and self.total_paid_to_date is not None:
            self.balance = self.purchase_amount - self.total_paid_to_date

        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return (
            f"HP {self.agreement_number or '—'} — {self.purchaser} ({self.make} {self.model})"
        )

    # ------------------------------------------------------------------
    # Business-logic helpers
    # ------------------------------------------------------------------

    def is_active(self) -> bool:
        """Returns ``True`` when today falls within the agreement window."""
        if self.agreement_end_date is None:
            return True
        return timezone.now().date() <= self.agreement_end_date

    def is_pending_closure(self) -> bool:
        """
        Returns ``True`` when the agreement end date has passed but closure has
        not yet been confirmed by the financier.  Corresponds to the
        "Pending Closure Confirmation" metric on the HP dashboard
        """
        return (
            self.agreement_end_date is not None
            and timezone.now().date() > self.agreement_end_date
            and not self.closure_confirmed
        )
