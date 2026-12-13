# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    # =========================================================
    # SmartProduction AI
    # =========================================================

    smart_campaign_id = fields.Many2one(
        comodel_name="smart.production.campaign",
        string="Campagne SmartProduction",
        index=True,
        copy=False,
        ondelete="set null",
        help=(
            "Campagne SmartProduction à l'origine de cette "
            "demande de prix / commande fournisseur."
        ),
    )

    # =========================================================
    # Validation de cohérence société
    # =========================================================

    @api.constrains("smart_campaign_id", "company_id")
    def _check_smart_campaign_company(self):
        for order in self:
            if (
                order.smart_campaign_id
                and order.company_id
                and order.smart_campaign_id.company_id
                and order.company_id != order.smart_campaign_id.company_id
            ):
                raise ValidationError(
                    "La commande fournisseur et la campagne "
                    "SmartProduction doivent appartenir à la même société."
                )