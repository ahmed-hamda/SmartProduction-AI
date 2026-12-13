from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    # =========================================================
    # OF FINAL
    # =========================================================

    smart_campaign_id = fields.Many2one(
        "smart.production.campaign",
        string="Campagne SmartProduction",
        index=True,
        check_company=True,
        ondelete="restrict",
        copy=True,
        readonly=True,
        help=(
            "Campagne SmartProduction directement associée "
            "à cet OF final."
        ),
    )

    # =========================================================
    # OF INTERMÉDIAIRE / SOUS-ASSEMBLAGE
    # =========================================================

    smart_source_campaign_id = fields.Many2one(
        "smart.production.campaign",
        string="Campagne SmartProduction source",
        index=True,
        check_company=True,
        ondelete="restrict",
        copy=True,
        readonly=True,
        help=(
            "Campagne SmartProduction à l'origine de cet OF "
            "intermédiaire. Ce champ est utilisé notamment "
            "pour les sous-assemblages comme le Cadre moto."
        ),
    )

    # =========================================================
    # CONTRAINTES
    # =========================================================

    @api.constrains(
        "smart_campaign_id",
        "smart_source_campaign_id",
        "product_id",
        "company_id",
    )
    def _check_smart_campaign(self):

        for production in self:

            final_campaign = (
                production.smart_campaign_id
            )

            source_campaign = (
                production.smart_source_campaign_id
            )

            # -------------------------------------------------
            # Un OF ne peut pas être final ET intermédiaire
            # -------------------------------------------------

            if final_campaign and source_campaign:
                raise ValidationError(
                    _(
                        "Un OF ne peut pas être à la fois "
                        "l'OF final et un OF intermédiaire "
                        "SmartProduction."
                    )
                )

            # -------------------------------------------------
            # OF FINAL
            # -------------------------------------------------

            if final_campaign:

                if (
                    production.product_id
                    != final_campaign.product_id
                ):
                    raise ValidationError(
                        _(
                            "L'OF final doit fabriquer "
                            "le produit de la campagne "
                            "SmartProduction."
                        )
                    )

                if (
                    production.company_id
                    != final_campaign.company_id
                ):
                    raise ValidationError(
                        _(
                            "La société de l'OF final "
                            "doit correspondre à celle "
                            "de la campagne."
                        )
                    )

            # -------------------------------------------------
            # OF INTERMÉDIAIRE
            # -------------------------------------------------

            if source_campaign:

                if (
                    production.company_id
                    != source_campaign.company_id
                ):
                    raise ValidationError(
                        _(
                            "La société de l'OF intermédiaire "
                            "doit correspondre à celle "
                            "de la campagne."
                        )
                    )

    # =========================================================
    # CREATE
    # =========================================================

    @api.model_create_multi
    def create(self, vals_list):

        is_manager = self.env.user.has_group(
            "smart_production_ai.group_smart_manager"
        )

        is_n8n = self.env.user.has_group(
            "smart_production_ai.group_smart_n8n"
        )

        for vals in vals_list:

            final_campaign_id = vals.get(
                "smart_campaign_id"
            )

            source_campaign_id = vals.get(
                "smart_source_campaign_id"
            )

            # -------------------------------------------------
            # Impossible d'avoir les deux liens
            # -------------------------------------------------

            if (
                final_campaign_id
                and source_campaign_id
            ):
                raise UserError(
                    _(
                        "Un OF ne peut pas être lié "
                        "simultanément comme OF final "
                        "et OF intermédiaire."
                    )
                )

            # =================================================
            # CAS 1 : OF FINAL
            # =================================================

            if final_campaign_id:

                campaign = (
                    self.env[
                        "smart.production.campaign"
                    ]
                    .browse(final_campaign_id)
                    .exists()
                )

                if not campaign:
                    raise UserError(
                        _(
                            "La campagne SmartProduction "
                            "indiquée n'existe pas."
                        )
                    )

                campaign.check_access(
                    "read"
                )

                if not (
                    is_manager
                    or is_n8n
                ):
                    raise AccessError(
                        _(
                            "Vous n'êtes pas autorisé "
                            "à créer un OF final lié "
                            "à une campagne SmartProduction."
                        )
                    )

                if is_manager:
                    campaign.check_access(
                        "write"
                    )

                if campaign.state not in (
                    "ready",
                    "production",
                ):
                    raise UserError(
                        _(
                            "La campagne doit être validée "
                            "ou avoir des OF en cours."
                        )
                    )

                # ---------------------------------------------
                # Produit final
                # ---------------------------------------------

                product_id = vals.get(
                    "product_id"
                )

                if not product_id:
                    raise UserError(
                        _(
                            "Le produit de l'OF "
                            "est obligatoire."
                        )
                    )

                if (
                    int(product_id)
                    != campaign.product_id.id
                ):
                    raise UserError(
                        _(
                            "L'OF final doit fabriquer "
                            "le produit de la campagne "
                            "SmartProduction."
                        )
                    )

                # ---------------------------------------------
                # BOM finale
                # ---------------------------------------------

                bom_id = vals.get(
                    "bom_id"
                )

                if (
                    bom_id
                    and int(bom_id)
                    != campaign.bom_id.id
                ):
                    raise UserError(
                        _(
                            "La nomenclature de l'OF final "
                            "ne correspond pas à celle "
                            "de la campagne."
                        )
                    )

                vals.setdefault(
                    "bom_id",
                    campaign.bom_id.id,
                )

                # ---------------------------------------------
                # Société
                # ---------------------------------------------

                company_id = vals.get(
                    "company_id"
                )

                if (
                    company_id
                    and int(company_id)
                    != campaign.company_id.id
                ):
                    raise UserError(
                        _(
                            "La société de l'OF "
                            "ne correspond pas à celle "
                            "de la campagne."
                        )
                    )

                vals.setdefault(
                    "company_id",
                    campaign.company_id.id,
                )

                # ---------------------------------------------
                # Paramètres hérités de la campagne
                # ---------------------------------------------

                vals.setdefault(
                    "product_uom_id",
                    campaign.product_uom_id.id,
                )

                vals.setdefault(
                    "picking_type_id",
                    campaign.picking_type_id.id,
                )

                vals.setdefault(
                    "date_start",
                    campaign.date_planned_start,
                )

                if campaign.date_deadline:
                    vals.setdefault(
                        "date_deadline",
                        campaign.date_deadline,
                    )

                vals.setdefault(
                    "priority",
                    campaign.priority,
                )

                vals.setdefault(
                    "origin",
                    campaign.name,
                )

            # =================================================
            # CAS 2 : OF INTERMÉDIAIRE
            # =================================================

            elif source_campaign_id:

                campaign = (
                    self.env[
                        "smart.production.campaign"
                    ]
                    .browse(source_campaign_id)
                    .exists()
                )

                if not campaign:
                    raise UserError(
                        _(
                            "La campagne SmartProduction "
                            "source n'existe pas."
                        )
                    )

                campaign.check_access(
                    "read"
                )

                # ---------------------------------------------
                # Seuls Manager ou n8n peuvent créer
                # un OF intermédiaire SmartProduction.
                # ---------------------------------------------

                if not (
                    is_manager
                    or is_n8n
                ):
                    raise AccessError(
                        _(
                            "Vous n'êtes pas autorisé "
                            "à créer un OF intermédiaire "
                            "SmartProduction."
                        )
                    )

                if is_manager:
                    campaign.check_access(
                        "write"
                    )

                if campaign.state not in (
                    "ready",
                    "production",
                ):
                    raise UserError(
                        _(
                            "La campagne doit être validée "
                            "ou avoir des OF en cours."
                        )
                    )

                # ---------------------------------------------
                # Produit intermédiaire obligatoire
                # ---------------------------------------------

                product_id = vals.get(
                    "product_id"
                )

                if not product_id:
                    raise UserError(
                        _(
                            "Le produit de l'OF intermédiaire "
                            "est obligatoire."
                        )
                    )

                # ---------------------------------------------
                # Le produit intermédiaire ne doit PAS être
                # le produit final de la campagne.
                # ---------------------------------------------

                if (
                    int(product_id)
                    == campaign.product_id.id
                ):
                    raise UserError(
                        _(
                            "Utilisez smart_campaign_id "
                            "pour l'OF final. "
                            "smart_source_campaign_id "
                            "est réservé aux "
                            "sous-assemblages."
                        )
                    )

                # ---------------------------------------------
                # Société
                # ---------------------------------------------

                company_id = vals.get(
                    "company_id"
                )

                if (
                    company_id
                    and int(company_id)
                    != campaign.company_id.id
                ):
                    raise UserError(
                        _(
                            "La société de l'OF intermédiaire "
                            "ne correspond pas à celle "
                            "de la campagne."
                        )
                    )

                vals.setdefault(
                    "company_id",
                    campaign.company_id.id,
                )

                # ---------------------------------------------
                # Origine
                # ---------------------------------------------

                vals.setdefault(
                    "origin",
                    (
                        "SmartProduction AI - "
                        f"{campaign.name}"
                    ),
                )

        # =====================================================
        # CRÉATION ODOO
        # =====================================================

        productions = super().create(
            vals_list
        )

        # =====================================================
        # OF FINAL
        #
        # ready → production
        # =====================================================

        final_campaigns = productions.mapped(
            "smart_campaign_id"
        )

        for campaign in final_campaigns:

            if campaign.state != "ready":
                continue

            if is_n8n:
                target_campaign = (
                    campaign.sudo()
                )
            else:
                target_campaign = campaign

            target_campaign._set_state(
                "production"
            )

            campaign_productions = (
                productions.filtered(
                    lambda mo:
                    mo.smart_campaign_id
                    == campaign
                )
            )

            names = ", ".join(
                campaign_productions.mapped(
                    "name"
                )
            )

            target_campaign.message_post(
                body=_(
                    "OF final créé et rattaché "
                    "à la campagne : %s. "
                    "La campagne passe à l'état "
                    "« OF créé(s) »."
                )
                % (
                    names
                    or _("OF")
                )
            )

        # =====================================================
        # OF INTERMÉDIAIRE
        #
        # Information dans le chatter campagne
        # =====================================================

        source_campaigns = productions.mapped(
            "smart_source_campaign_id"
        )

        for campaign in source_campaigns:

            campaign_productions = (
                productions.filtered(
                    lambda mo:
                    mo.smart_source_campaign_id
                    == campaign
                )
            )

            names = ", ".join(
                campaign_productions.mapped(
                    "name"
                )
            )

            campaign.sudo().message_post(
                body=_(
                    "OF intermédiaire créé "
                    "pour la campagne : %s."
                )
                % (
                    names
                    or _("OF")
                )
            )

        return productions

    # =========================================================
    # COPY
    # =========================================================

    def copy(self, default=None):
        """Une duplication manuelle devient indépendante."""

        defaults = dict(
            default or {}
        )

        defaults.setdefault(
            "smart_campaign_id",
            False,
        )

        defaults.setdefault(
            "smart_source_campaign_id",
            False,
        )

        return super().copy(
            defaults
        )

    # =========================================================
    # WRITE
    # =========================================================

    def write(self, vals):

        # =====================================================
        # 1. EMPÊCHER LA RÉAFFECTATION DE L'OF FINAL
        # =====================================================

        if "smart_campaign_id" in vals:

            new_campaign_id = (
                vals.get(
                    "smart_campaign_id"
                )
                or False
            )

            if any(
                mo.smart_campaign_id.id
                != new_campaign_id
                for mo in self
            ):
                raise UserError(
                    _(
                        "Le lien entre un OF final "
                        "et sa campagne ne peut pas "
                        "être réaffecté."
                    )
                )

        # =====================================================
        # 2. EMPÊCHER LA RÉAFFECTATION
        #    D'UN OF INTERMÉDIAIRE
        # =====================================================

        if "smart_source_campaign_id" in vals:

            new_source_campaign_id = (
                vals.get(
                    "smart_source_campaign_id"
                )
                or False
            )

            if any(
                mo.smart_source_campaign_id.id
                != new_source_campaign_id
                for mo in self
            ):
                raise UserError(
                    _(
                        "Le lien entre un OF intermédiaire "
                        "et sa campagne source ne peut pas "
                        "être réaffecté."
                    )
                )

        # =====================================================
        # 3. PROTECTION DES CAMPAGNES CLÔTURÉES
        # =====================================================

        protected_fields = {
            "product_id",
            "product_qty",
            "product_uom_id",
            "state",
        }

        if protected_fields & vals.keys():

            for mo in self:

                campaigns = (
                    mo.smart_campaign_id
                    | mo.smart_source_campaign_id
                )

                if any(
                    campaign.state
                    in (
                        "done",
                        "cancel",
                    )
                    for campaign
                    in campaigns
                ):
                    raise UserError(
                        _(
                            "La campagne SmartProduction "
                            "est clôturée ou annulée."
                        )
                    )

        # =====================================================
        # 4. WRITE STANDARD ODOO
        # =====================================================

        return super().write(
            vals
        )

    # =========================================================
    # FIN D'UN ORDRE DE FABRICATION
    # =========================================================
    #
    # Odoo termine réellement un OF via button_mark_done().
    #
    # Cette méthode gère :
    #
    # - OF intermédiaire terminé
    #     → événement subassembly.completed
    #
    # - OF final terminé
    #     → tentative de clôture automatique de la campagne
    #
    # =========================================================

    def button_mark_done(self):

        # =====================================================
        # 1. MÉMORISER LES OF AVANT LE TRAITEMENT ODOO
        # =====================================================

        intermediate_candidates = (
            self.filtered(
                lambda mo:
                bool(
                    mo.smart_source_campaign_id
                )
                and not mo.smart_campaign_id
                and mo.state != "done"
            )
        )

        final_candidates = (
            self.filtered(
                lambda mo:
                bool(
                    mo.smart_campaign_id
                )
                and not mo.smart_source_campaign_id
                and mo.state != "done"
            )
        )

        # =====================================================
        # 2. TRAITEMENT STANDARD ODOO
        # =====================================================

        result = super().button_mark_done()

        # =====================================================
        # 3. OF INTERMÉDIAIRES RÉELLEMENT TERMINÉS
        # =====================================================

        completed_intermediate = (
            intermediate_candidates.filtered(
                lambda mo:
                mo.state == "done"
            )
        )

        if completed_intermediate:

            event_model = self.env[
                "smart.production.n8n.event"
            ]

            for production in (
                completed_intermediate
            ):

                campaign = (
                    production
                    .smart_source_campaign_id
                )

                if not campaign:
                    continue

                # ---------------------------------------------
                # Une campagne terminée ou annulée
                # ne doit plus relancer n8n.
                # ---------------------------------------------

                if campaign.state not in (
                    "ready",
                    "production",
                ):
                    continue

                target_campaign = (
                    campaign.sudo()
                )

                # ---------------------------------------------
                # Payload complet de la campagne
                # ---------------------------------------------

                payload = (
                    target_campaign
                    ._prepare_n8n_payload()
                )

                # ---------------------------------------------
                # Informations du sous-assemblage
                # ---------------------------------------------

                payload.update(
                    {
                        "trigger": {

                            "model":
                                "mrp.production",

                            "action":
                                "subassembly_completed",

                            "record_id":
                                production.id,

                            "record_name":
                                production.name,

                            "product_id":
                                production
                                .product_id
                                .id,

                            "product_code":
                                production
                                .product_id
                                .default_code,

                            "product_name":
                                production
                                .product_id
                                .display_name,

                            "production_qty":
                                production
                                .product_qty,

                            "state":
                                production.state,
                        }
                    }
                )

                # ---------------------------------------------
                # Créer l'événement n8n
                # ---------------------------------------------

                event_model.sudo()._enqueue(
                    target_campaign,
                    payload=payload,
                    event_type=(
                        "subassembly.completed"
                    ),
                )

                # ---------------------------------------------
                # Chatter campagne
                # ---------------------------------------------

                target_campaign.message_post(
                    body=_(
                        "Le sous-assemblage %s "
                        "est terminé. "
                        "Une nouvelle analyse "
                        "de stock SmartProduction "
                        "a été planifiée."
                    )
                    % production.name
                )

        # =====================================================
        # 4. OF FINAUX RÉELLEMENT TERMINÉS
        # =====================================================

        completed_final = (
            final_candidates.filtered(
                lambda mo:
                mo.state == "done"
            )
        )

        final_campaigns = (
            completed_final.mapped(
                "smart_campaign_id"
            )
        )

        for campaign in final_campaigns:

            if campaign.state != "production":
                continue

            # ---------------------------------------------
            # campaign.py vérifie :
            #
            # - présence d'OF finaux
            # - tous les OF done/cancel
            # - quantité terminée >= quantité prévue
            #
            # puis :
            #
            # production → done
            # ---------------------------------------------

            campaign.sudo()._try_auto_done_from_production()

        # =====================================================
        # 5. RETOUR STANDARD ODOO
        # =====================================================

        return result

    # =========================================================
    # DELETE
    # =========================================================

    @api.ondelete(
        at_uninstall=False
    )
    def _unlink_no_campaign(self):

        if any(
            mo.smart_campaign_id
            or mo.smart_source_campaign_id
            for mo in self
        ):
            raise UserError(
                _(
                    "Annulez les OF liés à une campagne "
                    "SmartProduction au lieu de les supprimer "
                    "afin de conserver la traçabilité."
                )
            )