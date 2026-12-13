from odoo import models, _
from odoo.exceptions import UserError


class SmartProductionCampaignN8n(models.Model):
    _inherit = "smart.production.campaign"

    def _prepare_n8n_payload(self):
        """Photographie des besoins au moment de la validation."""
        self.ensure_one()

        requirements = []

        for row in self._requirements():
            product = row["product"]

            requirements.append({
                "product_id": product.id,
                "product_code": product.default_code or "",
                "product_name": product.name,
                "uom_id": product.uom_id.id,
                "uom": product.uom_id.name,
                "stock_tracked": product.is_storable,
                "required": row["required"],
                "available": row["available"],
                "missing": row["missing"],
            })

        return {
            "schema_version": 1,
            "source": {
                "application": "smart_production_ai",
                "database": self.env.cr.dbname,
            },
            "campaign": {
                "id": self.id,
                "reference": self.name,
                "title": self.title,
                "product": {
                    "id": self.product_id.id,
                    "code": self.product_id.default_code or "",
                    "name": self.product_id.name,
                },
                "quantity": self.product_qty,
                "uom_id": self.product_uom_id.id,
                "uom": self.product_uom_id.name,
                "priority": (
                    "urgent" if self.priority == "1" else "normal"
                ),
                "warehouse_id": self.warehouse_id.id,
                "warehouse": self.warehouse_id.name,
                "company_id": self.company_id.id,
                "bom_id": self.bom_id.id,
                "planned_start": (
                    self.date_planned_start.isoformat() + "Z"
                    if self.date_planned_start
                    else None
                ),
                "deadline": (
                    self.date_deadline.isoformat() + "Z"
                    if self.date_deadline
                    else None
                ),
            },
            "requirements": requirements,
        }

    def action_validate(self):
        self.ensure_one()

        parameters = self.env["ir.config_parameter"].sudo()

        webhook_url = parameters.get_param(
            "smart_production.n8n_webhook_url"
        )
        token = parameters.get_param(
            "smart_production.n8n_webhook_token"
        )

        if not (webhook_url or "").strip() or not (token or "").strip():
            raise UserError(
                _("Configurez l'URL et le jeton n8n avant de valider.")
            )

        # La méthode d'origine vérifie les droits, verrouille la
        # campagne et passe son état de brouillon à validée.
        result = super().action_validate()

        payload = self._prepare_n8n_payload()

        # L'événement et la validation sont enregistrés ensemble.
        # Aucun appel HTTP n'est exécuté dans cette transaction.
        self.env["smart.production.n8n.event"]._enqueue(
            self,
            payload,
        )

        self.message_post(
            body=_(
                "Événement ajouté à la file n8n. "
                "L'envoi sera effectué par l'action planifiée."
            )
        )

        return result

    def _cancel_unsent_n8n_events(self):
        """Invalider les messages non acceptés devenus obsolètes."""
        events = self.env["smart.production.n8n.event"].sudo().search([
            ("campaign_id", "in", self.ids),
            ("state", "in", ["pending", "failed"]),
        ])

        if events:
            events._update_event({
                "state": "cancel",
                "next_attempt_at": False,
                "last_error": (
                    "Événement annulé après modification "
                    "de l'état de la campagne."
                ),
            })

    def action_reset_draft(self):
        result = super().action_reset_draft()
        self._cancel_unsent_n8n_events()
        return result

    def action_cancel(self):
        result = super().action_cancel()
        self._cancel_unsent_n8n_events()
        return result