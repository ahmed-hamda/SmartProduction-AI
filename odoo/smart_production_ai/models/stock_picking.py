from odoo import fields, models, _


class StockPicking(models.Model):
    _inherit = "stock.picking"

    # =========================================================
    # ÉVÉNEMENT SMARTPRODUCTION DÉJÀ ENVOYÉ
    # =========================================================

    smart_received_event_sent = fields.Boolean(
        string="Événement SmartProduction réception envoyé",
        default=False,
        copy=False,
        readonly=True,
        index=True,
    )

    # =========================================================
    # COMMANDES D'ACHAT LIÉES AU PICKING
    # =========================================================

    def _smart_purchase_orders(self):
        self.ensure_one()

        # purchase_id existe avec purchase_stock.
        # Le fallback via les mouvements rend la détection
        # plus robuste.
        purchase_orders = self.purchase_id

        purchase_orders |= self.move_ids.mapped(
            "purchase_line_id.order_id"
        )

        return purchase_orders

    # =========================================================
    # VÉRIFIER SI TOUTES LES RÉCEPTIONS SONT TERMINÉES
    # =========================================================

    def _smart_maybe_enqueue_purchase_received(self):

        Event = self.env[
            "smart.production.n8n.event"
        ]

        PurchaseOrder = self.env[
            "purchase.order"
        ]

        campaigns = self.env[
            "smart.production.campaign"
        ]

        # -----------------------------------------------------
        # Déterminer les campagnes concernées
        # -----------------------------------------------------

        for picking in self:

            purchase_orders = (
                picking._smart_purchase_orders()
            )

            campaigns |= purchase_orders.mapped(
                "smart_campaign_id"
            )

        # -----------------------------------------------------
        # Une vérification globale par campagne
        # -----------------------------------------------------

        for campaign in campaigns:

            if campaign.state not in (
                "ready",
                "production",
            ):
                continue

            target_campaign = campaign.sudo()

            # -------------------------------------------------
            # Toutes les commandes d'achat SmartProduction
            # non annulées de cette campagne
            # -------------------------------------------------

            purchase_orders = (
                PurchaseOrder
                .sudo()
                .search(
                    [
                        (
                            "smart_campaign_id",
                            "=",
                            campaign.id,
                        ),
                        (
                            "state",
                            "!=",
                            "cancel",
                        ),
                    ]
                )
            )

            if not purchase_orders:
                continue

            # -------------------------------------------------
            # Tant qu'une RFQ n'est pas confirmée,
            # on ne relance pas n8n.
            # -------------------------------------------------

            if any(
                order.state
                not in (
                    "purchase",
                    "done",
                )
                for order
                in purchase_orders
            ):
                continue

            # -------------------------------------------------
            # Réceptions entrantes des commandes
            # -------------------------------------------------

            incoming_pickings = (
                purchase_orders
                .mapped("picking_ids")
                .filtered(
                    lambda p:
                    p.picking_type_id.code
                    == "incoming"
                    and p.state != "cancel"
                )
            )

            if not incoming_pickings:
                continue

            # -------------------------------------------------
            # Chaque commande doit réellement avoir
            # au moins une réception.
            # -------------------------------------------------

            orders_without_receipt = (
                purchase_orders.filtered(
                    lambda order:
                    not order.picking_ids.filtered(
                        lambda p:
                        p.picking_type_id.code
                        == "incoming"
                        and p.state != "cancel"
                    )
                )
            )

            if orders_without_receipt:
                continue

            # -------------------------------------------------
            # Toutes les réceptions doivent être terminées.
            #
            # Cela gère également les éventuels backorders :
            # si un backorder existe encore, pas d'événement.
            # -------------------------------------------------

            if any(
                picking.state != "done"
                for picking
                in incoming_pickings
            ):
                continue

            # -------------------------------------------------
            # Anti-doublon
            # -------------------------------------------------

            unsent_pickings = (
                incoming_pickings.filtered(
                    lambda p:
                    not p.smart_received_event_sent
                )
            )

            if not unsent_pickings:
                continue

            # -------------------------------------------------
            # Produits réellement reçus
            # -------------------------------------------------

            received_products = []

            for move in incoming_pickings.mapped(
                "move_ids"
            ).filtered(
                lambda m:
                m.state == "done"
            ):

                received_products.append(
                    {
                        "product_id":
                            move.product_id.id,

                        "product_code":
                            move.product_id.default_code,

                        "product_name":
                            move.product_id.display_name,

                        "quantity":
                            move.quantity,

                        "uom":
                            move.product_uom.name,
                    }
                )

            # -------------------------------------------------
            # Payload complet de la campagne
            # -------------------------------------------------

            payload = (
                target_campaign
                ._prepare_n8n_payload()
            )

            payload.update(
                {
                    "trigger": {
                        "model":
                            "stock.picking",

                        "action":
                            "all_purchases_received",

                        "purchase_order_ids":
                            purchase_orders.ids,

                        "purchase_order_names":
                            purchase_orders.mapped(
                                "name"
                            ),

                        "receipt_ids":
                            incoming_pickings.ids,

                        "receipt_names":
                            incoming_pickings.mapped(
                                "name"
                            ),

                        "received_products":
                            received_products,
                    }
                }
            )

            # -------------------------------------------------
            # Créer l'événement purchase.received
            # -------------------------------------------------

            Event.sudo()._enqueue(
                target_campaign,
                payload=payload,
                event_type="purchase.received",
            )

            # -------------------------------------------------
            # Marquer toutes les réceptions de cette vague
            # comme traitées.
            # -------------------------------------------------

            incoming_pickings.sudo().write(
                {
                    "smart_received_event_sent":
                        True,
                }
            )

            # -------------------------------------------------
            # Chatter campagne
            # -------------------------------------------------

            target_campaign.message_post(
                body=_(
                    "Toutes les réceptions fournisseurs "
                    "de la campagne sont terminées. "
                    "Une nouvelle analyse de stock "
                    "SmartProduction a été planifiée."
                )
            )

        return True

    # =========================================================
    # RÉCEPTION TERMINÉE
    # =========================================================

    def _action_done(self):

        # -----------------------------------------------------
        # Mémoriser les réceptions SmartProduction concernées
        # AVANT le traitement standard Odoo.
        # -----------------------------------------------------

        candidates = self.filtered(
            lambda picking:
            picking.picking_type_id.code
            == "incoming"
            and not picking.smart_received_event_sent
            and bool(
                picking
                ._smart_purchase_orders()
                .mapped(
                    "smart_campaign_id"
                )
            )
        )

        # -----------------------------------------------------
        # Traitement stock standard Odoo
        # -----------------------------------------------------

        result = super()._action_done()

        # -----------------------------------------------------
        # Vérifier l'état réel APRÈS validation
        # -----------------------------------------------------

        completed = candidates.filtered(
            lambda picking:
            picking.state == "done"
        )

        if completed:
            completed._smart_maybe_enqueue_purchase_received()

        return result