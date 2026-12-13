"""File d'événements sortants SmartProduction → n8n."""

import json
import uuid
from datetime import timedelta
from http.client import HTTPException

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .n8n_transport import N8nDeliveryError, send_event


class SmartProductionN8nEvent(models.Model):
    _name = "smart.production.n8n.event"
    _description = "Événement SmartProduction vers n8n"
    _rec_name = "event_id"
    _order = "create_date desc, id desc"
    _check_company_auto = True

    # =========================================================
    # TYPES D'ÉVÉNEMENTS SUPPORTÉS
    # =========================================================

    EVENT_CAMPAIGN_VALIDATED = "campaign.validated"
    EVENT_PURCHASE_RECEIVED = "purchase.received"
    EVENT_SUBASSEMBLY_COMPLETED = "subassembly.completed"

    SUPPORTED_EVENT_TYPES = {
        EVENT_CAMPAIGN_VALIDATED,
        EVENT_PURCHASE_RECEIVED,
        EVENT_SUBASSEMBLY_COMPLETED,
    }

    # =========================================================
    # CHAMPS
    # =========================================================

    event_id = fields.Char(
        string="Identifiant",
        required=True,
        readonly=True,
        copy=False,
        index=True,
    )

    event_type = fields.Selection(
        [
            (
                EVENT_CAMPAIGN_VALIDATED,
                "Campagne validée",
            ),
            (
                EVENT_PURCHASE_RECEIVED,
                "Réception fournisseur terminée",
            ),
            (
                EVENT_SUBASSEMBLY_COMPLETED,
                "Sous-assemblage terminé",
            ),
        ],
        string="Type d'événement",
        required=True,
        readonly=True,
        index=True,
        default=EVENT_CAMPAIGN_VALIDATED,
    )

    campaign_id = fields.Many2one(
        "smart.production.campaign",
        string="Campagne",
        required=True,
        readonly=True,
        ondelete="restrict",
        check_company=True,
        index=True,
    )

    company_id = fields.Many2one(
        related="campaign_id.company_id",
        store=True,
        index=True,
    )

    payload_json = fields.Text(
        string="Message JSON",
        required=True,
        readonly=True,
    )

    state = fields.Selection(
        [
            ("pending", "En attente"),
            ("sent", "Accepté par n8n"),
            ("failed", "Échec"),
            ("cancel", "Annulé"),
        ],
        string="État",
        default="pending",
        required=True,
        readonly=True,
        index=True,
    )

    attempts = fields.Integer(
        string="Tentatives",
        default=0,
        readonly=True,
    )

    next_attempt_at = fields.Datetime(
        string="Prochaine tentative",
        default=fields.Datetime.now,
        readonly=True,
        index=True,
    )

    last_attempt_at = fields.Datetime(
        string="Dernière tentative",
        readonly=True,
    )

    sent_at = fields.Datetime(
        string="Accepté le",
        readonly=True,
    )

    last_error = fields.Text(
        string="Dernière erreur",
        readonly=True,
    )

    # =========================================================
    # CONTRAINTES
    # =========================================================

    _event_id_unique = models.Constraint(
        "UNIQUE(event_id)",
        "L'identifiant de l'événement doit être unique.",
    )

    # =========================================================
    # PROTECTION DES ÉVÉNEMENTS
    # =========================================================

    @api.model_create_multi
    def create(self, vals_list):
        raise UserError(
            _(
                "Les événements sont créés automatiquement "
                "par SmartProduction."
            )
        )

    def write(self, vals):
        raise UserError(
            _(
                "Les événements ne peuvent pas être "
                "modifiés directement."
            )
        )

    def _update_event(self, values):
        """Écriture interne uniquement."""
        return super(
            SmartProductionN8nEvent,
            self,
        ).write(values)

    # =========================================================
    # VALIDATION DE L'ÉTAT DE LA CAMPAGNE
    # =========================================================

    @api.model
    def _check_campaign_state_for_event(
        self,
        campaign,
        event_type,
    ):
        """Vérifier qu'un événement est cohérent avec l'état campagne."""

        campaign.ensure_one()

        if event_type == self.EVENT_CAMPAIGN_VALIDATED:
            allowed_states = {"ready"}

        elif event_type in {
            self.EVENT_PURCHASE_RECEIVED,
            self.EVENT_SUBASSEMBLY_COMPLETED,
        }:
            allowed_states = {
                "ready",
                "production",
            }

        else:
            raise UserError(
                _(
                    "Type d'événement SmartProduction "
                    "non supporté : %s"
                )
                % event_type
            )

        if campaign.state not in allowed_states:
            raise UserError(
                _(
                    "L'événement %(event)s ne peut pas être "
                    "créé lorsque la campagne est dans "
                    "l'état %(state)s."
                )
                % {
                    "event": event_type,
                    "state": campaign.state,
                }
            )

    # =========================================================
    # CONSTRUCTION DU PAYLOAD
    # =========================================================

    @api.model
    def _prepare_event_payload(
        self,
        campaign,
        payload,
        event_type,
        event_id,
        now,
    ):
        """Construire le message final envoyé à n8n."""

        campaign.ensure_one()

        message = dict(payload or {})

        # -----------------------------------------------------
        # Informations minimales toujours présentes
        # -----------------------------------------------------

        message.setdefault(
            "campaign_id",
            campaign.id,
        )

        message.setdefault(
            "campaign_reference",
            campaign.name,
        )

        message.setdefault(
            "production_qty",
            campaign.product_qty,
        )

        message.setdefault(
            "product_id",
            campaign.product_id.id,
        )

        message.setdefault(
            "product_code",
            campaign.product_id.default_code,
        )

        message.setdefault(
            "product_name",
            campaign.product_id.display_name,
        )

        message.setdefault(
            "bom_id",
            campaign.bom_id.id,
        )

        message.setdefault(
            "warehouse_id",
            campaign.warehouse_id.id,
        )

        message.setdefault(
            "company_id",
            campaign.company_id.id,
        )

        # -----------------------------------------------------
        # Métadonnées événement
        # -----------------------------------------------------

        message.update(
            {
                "event_id": event_id,
                "event_type": event_type,
                "sent_at": now.isoformat() + "Z",
            }
        )

        return message

    # =========================================================
    # ENQUEUE
    # =========================================================

    @api.model
    def _enqueue(
        self,
        campaign,
        payload=None,
        event_type=EVENT_CAMPAIGN_VALIDATED,
    ):
        """Ajouter un événement SmartProduction à la file.

        Aucun appel réseau n'est réalisé ici.

        Exemples :

            _enqueue(
                campaign,
                payload,
                event_type="campaign.validated",
            )

            _enqueue(
                campaign,
                payload,
                event_type="purchase.received",
            )

            _enqueue(
                campaign,
                payload,
                event_type="subassembly.completed",
            )
        """

        campaign.ensure_one()

        # -----------------------------------------------------
        # Sécurité
        # -----------------------------------------------------

        campaign.check_access("write")

        if event_type not in self.SUPPORTED_EVENT_TYPES:
            raise UserError(
                _(
                    "Type d'événement SmartProduction "
                    "non supporté : %s"
                )
                % event_type
            )

        # -----------------------------------------------------
        # Vérifier l'état campagne
        # -----------------------------------------------------

        self._check_campaign_state_for_event(
            campaign,
            event_type,
        )

        # -----------------------------------------------------
        # Si aucun payload n'est fourni,
        # réutiliser le payload complet de la campagne
        # -----------------------------------------------------

        if payload is None:
            if not hasattr(
                campaign,
                "_prepare_n8n_payload",
            ):
                raise UserError(
                    _(
                        "Impossible de préparer le payload "
                        "n8n de la campagne."
                    )
                )

            payload = campaign._prepare_n8n_payload()

        # -----------------------------------------------------
        # Création identifiant événement
        # -----------------------------------------------------

        event_id = str(uuid.uuid4())
        now = fields.Datetime.now()

        # -----------------------------------------------------
        # Construire message final
        # -----------------------------------------------------

        message = self._prepare_event_payload(
            campaign=campaign,
            payload=payload,
            event_type=event_type,
            event_id=event_id,
            now=now,
        )

        # -----------------------------------------------------
        # Valeurs Odoo
        # -----------------------------------------------------

        values = {
            "event_id": event_id,
            "event_type": event_type,
            "campaign_id": campaign.id,
            "payload_json": json.dumps(
                message,
                ensure_ascii=False,
                allow_nan=False,
            ),
            "state": "pending",
            "next_attempt_at": now,
        }

        # -----------------------------------------------------
        # Création interne uniquement
        # -----------------------------------------------------

        return super(
            SmartProductionN8nEvent,
            self.sudo(),
        ).create(values)

    # =========================================================
    # LOCK
    # =========================================================

    def _lock_event(self):
        """Sérialiser les actions campagne puis événement."""

        self.ensure_one()

        # -----------------------------------------------------
        # Lock campagne
        # -----------------------------------------------------

        self.campaign_id.flush_recordset()

        self.env.cr.execute(
            """
            SELECT id
              FROM smart_production_campaign
             WHERE id = %s
             FOR UPDATE SKIP LOCKED
            """,
            [self.campaign_id.id],
        )

        if not self.env.cr.fetchone():
            return False

        # -----------------------------------------------------
        # Lock événement
        # -----------------------------------------------------

        self.flush_recordset()

        self.env.cr.execute(
            """
            SELECT id
              FROM smart_production_n8n_event
             WHERE id = %s
             FOR UPDATE SKIP LOCKED
            """,
            [self.id],
        )

        if not self.env.cr.fetchone():
            return False

        self.invalidate_recordset()

        self.campaign_id.invalidate_recordset(
            ["state"]
        )

        return True

    # =========================================================
    # DELIVERY
    # =========================================================

    def _deliver(self):
        """Effectuer une tentative d'envoi vers n8n."""

        self.ensure_one()

        if not self._lock_event():
            return

        now = fields.Datetime.now()

        # -----------------------------------------------------
        # État événement
        # -----------------------------------------------------

        if self.state != "pending":
            return

        if (
            self.next_attempt_at
            and self.next_attempt_at > now
        ):
            return

        # -----------------------------------------------------
        # Une campagne terminée ou annulée
        # ne doit plus relancer n8n.
        # -----------------------------------------------------

        if self.campaign_id.state not in (
            "ready",
            "production",
        ):
            self._update_event(
                {
                    "state": "cancel",
                    "next_attempt_at": False,
                    "last_error": (
                        "La campagne n'est plus à traiter."
                    ),
                }
            )
            return

        # -----------------------------------------------------
        # Tentative
        # -----------------------------------------------------

        attempt = self.attempts + 1

        self._update_event(
            {
                "attempts": attempt,
                "last_attempt_at": now,
            }
        )

        # -----------------------------------------------------
        # Configuration
        # -----------------------------------------------------

        parameters = (
            self.env["ir.config_parameter"]
            .sudo()
        )

        webhook_url = parameters.get_param(
            "smart_production.n8n_webhook_url"
        )

        token = parameters.get_param(
            "smart_production.n8n_webhook_token"
        )

        error_message = None

        # -----------------------------------------------------
        # Envoi
        # -----------------------------------------------------

        try:
            payload = json.loads(
                self.payload_json
            )

            send_event(
                webhook_url,
                token,
                payload,
            )

        except N8nDeliveryError as error:
            error_message = str(error)

        except HTTPException:
            error_message = (
                "Réponse HTTP interrompue ou invalide."
            )

        except (ValueError, TypeError):
            error_message = (
                "Message ou configuration invalide."
            )

        # -----------------------------------------------------
        # Échec
        # -----------------------------------------------------

        if error_message is not None:

            exhausted = attempt >= 5

            self._update_event(
                {
                    "state": (
                        "failed"
                        if exhausted
                        else "pending"
                    ),
                    "last_error": error_message,
                    "next_attempt_at": (
                        False
                        if exhausted
                        else (
                            fields.Datetime.now()
                            + timedelta(
                                minutes=2 ** (
                                    attempt - 1
                                )
                            )
                        )
                    ),
                }
            )

            return

        # -----------------------------------------------------
        # Succès
        # -----------------------------------------------------

        self._update_event(
            {
                "state": "sent",
                "sent_at": fields.Datetime.now(),
                "next_attempt_at": False,
                "last_error": False,
            }
        )

    # =========================================================
    # CRON
    # =========================================================

    @api.model
    def _cron_send_pending(self):
        """Traiter un événement par lot."""

        if not self.env.context.get(
            "cron_id"
        ):
            raise UserError(
                _(
                    "Cette méthode doit être exécutée "
                    "par l'action planifiée."
                )
            )

        events = self.sudo()

        domain = [
            ("state", "=", "pending"),
            (
                "next_attempt_at",
                "<=",
                fields.Datetime.now(),
            ),
        ]

        event = events.search(
            domain,
            order="next_attempt_at, id",
            limit=1,
        )

        if event:
            event._deliver()

        self.env[
            "ir.cron"
        ]._commit_progress(
            1 if event else 0,
            remaining=events.search_count(
                domain
            ),
        )

    # =========================================================
    # RETRY MANUEL
    # =========================================================

    def action_retry(self):
        """Remettre un événement en échec dans la file."""

        self.ensure_one()

        self.check_access("write")

        if not self.env.user.has_group(
            "smart_production_ai.group_smart_manager"
        ):
            raise AccessError(
                _(
                    "Seul un responsable peut "
                    "relancer un événement."
                )
            )

        if not self._lock_event():
            raise UserError(
                _(
                    "Cet événement est en cours "
                    "de traitement."
                )
            )

        if self.state != "failed":
            raise UserError(
                _(
                    "Seul un événement en échec "
                    "peut être relancé."
                )
            )

        if self.campaign_id.state not in (
            "ready",
            "production",
        ):
            raise UserError(
                _(
                    "La campagne n'est plus "
                    "à traiter."
                )
            )

        self._update_event(
            {
                "state": "pending",
                "attempts": 0,
                "next_attempt_at": (
                    fields.Datetime.now()
                ),
                "last_error": False,
            }
        )

        return {
            "type": "ir.actions.client",
            "tag": "reload",
        }