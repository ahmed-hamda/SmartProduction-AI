from collections import defaultdict
from html import escape
import math

from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare


class SmartProductionCampaign(models.Model):
    _name = "smart.production.campaign"
    _description = "Campagne de production"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "priority desc, date_planned_start, id desc"
    _check_company_auto = True

    # =========================================================
    # CHAMPS
    # =========================================================

    name = fields.Char(
        "Référence",
        required=True,
        default="Nouveau",
        copy=False,
        readonly=True,
        index=True,
    )

    title = fields.Char(
        "Intitulé",
        required=True,
        tracking=True,
    )

    active = fields.Boolean(
        default=True,
    )

    company_id = fields.Many2one(
        "res.company",
        string="Société",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )

    responsible_id = fields.Many2one(
        "res.users",
        string="Responsable",
        required=True,
        default=lambda self: self.env.user,
        tracking=True,
        domain=[("share", "=", False)],
    )

    product_id = fields.Many2one(
        "product.product",
        string="Produit à fabriquer",
        required=True,
        check_company=True,
        tracking=True,
        domain=[("type", "=", "consu")],
    )

    product_tmpl_id = fields.Many2one(
        related="product_id.product_tmpl_id",
    )

    product_uom_id = fields.Many2one(
        related="product_id.uom_id",
        string="Unité",
        store=True,
    )

    product_qty = fields.Float(
        "Quantité prévue",
        required=True,
        default=1.0,
        digits="Product Unit",
        tracking=True,
    )

    bom_id = fields.Many2one(
        "mrp.bom",
        string="Nomenclature",
        required=True,
        check_company=True,
        tracking=True,
    )

    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Entrepôt",
        required=True,
        check_company=True,
        tracking=True,
        default=lambda self: self.env["stock.warehouse"].search(
            [
                (
                    "company_id",
                    "=",
                    self.env.company.id,
                )
            ],
            limit=1,
        ),
    )

    picking_type_id = fields.Many2one(
        related="warehouse_id.manu_type_id",
        string="Type de fabrication",
    )

    priority = fields.Selection(
        [
            ("0", "Normale"),
            ("1", "Urgente"),
        ],
        default="0",
        required=True,
        tracking=True,
    )

    date_planned_start = fields.Datetime(
        "Début prévu",
        required=True,
        default=fields.Datetime.now,
        tracking=True,
    )

    date_deadline = fields.Datetime(
        "Échéance",
        tracking=True,
    )

    notes = fields.Html(
        "Notes",
    )

    state = fields.Selection(
        [
            ("draft", "Brouillon"),
            ("ready", "Validée"),
            ("production", "OF créé(s)"),
            ("done", "Terminée"),
            ("cancel", "Annulée"),
        ],
        default="draft",
        required=True,
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
    )

    production_ids = fields.One2many(
        "mrp.production",
        "smart_campaign_id",
        string="Ordres de fabrication",
        readonly=True,
    )

    production_count = fields.Integer(
        compute="_compute_production_summary",
        string="Ordres de fabrication",
    )

    qty_done = fields.Float(
        "Quantité terminée",
        compute="_compute_production_summary",
        digits="Product Unit",
    )

    requirements_html = fields.Html(
        "Besoins et stock libre",
        compute="_compute_requirements",
        sanitize=True,
    )

    # =========================================================
    # RÉSUMÉ DES OF
    # =========================================================

    @api.depends(
        "production_ids",
        "production_ids.state",
        "production_ids.product_qty",
        "production_ids.product_uom_id",
    )
    def _compute_production_summary(self):

        for campaign in self:

            campaign.production_count = len(
                campaign.production_ids
            )

            campaign.qty_done = sum(
                mo.product_uom_id._compute_quantity(
                    mo.product_qty,
                    campaign.product_uom_id,
                    round=False,
                )
                for mo in campaign.production_ids
                if mo.state == "done"
            )

    # =========================================================
    # ONCHANGE PRODUIT
    # =========================================================

    @api.onchange(
        "product_id",
        "company_id",
        "warehouse_id",
    )
    def _onchange_product(self):

        for campaign in self:

            if campaign.product_id:

                campaign.bom_id = (
                    self.env["mrp.bom"]
                    ._bom_find(
                        campaign.product_id,
                        company_id=campaign.company_id.id,
                        picking_type=campaign.picking_type_id,
                        bom_type="normal",
                    )
                    .get(
                        campaign.product_id,
                        self.env["mrp.bom"],
                    )
                )

            else:
                campaign.bom_id = False

    # =========================================================
    # VALIDATION CONFIGURATION
    # =========================================================

    @api.constrains(
        "product_qty",
        "product_id",
        "bom_id",
        "warehouse_id",
        "company_id",
        "date_planned_start",
        "date_deadline",
    )
    def _check_configuration(self):

        for campaign in self:

            if (
                not math.isfinite(
                    campaign.product_qty
                )
                or campaign.product_qty <= 0
            ):
                raise ValidationError(
                    _(
                        "La quantité doit être strictement "
                        "positive et finie."
                    )
                )

            if campaign.product_id.type != "consu":
                raise ValidationError(
                    _(
                        "Choisissez un bien matériel "
                        "à fabriquer."
                    )
                )

            bom = campaign.bom_id

            if bom and (
                bom.type != "normal"
                or not bom.active
                or (
                    bom.product_tmpl_id
                    != campaign.product_id.product_tmpl_id
                )
                or (
                    bom.product_id
                    and bom.product_id
                    != campaign.product_id
                )
            ):
                raise ValidationError(
                    _(
                        "La nomenclature doit être active, "
                        "de type fabrication et correspondre "
                        "au produit."
                    )
                )

            if (
                bom.company_id
                and bom.company_id
                != campaign.company_id
            ):
                raise ValidationError(
                    _(
                        "La nomenclature appartient "
                        "à une autre société."
                    )
                )

            if (
                campaign.warehouse_id.company_id
                != campaign.company_id
            ):
                raise ValidationError(
                    _(
                        "L'entrepôt appartient "
                        "à une autre société."
                    )
                )

            if not campaign.picking_type_id:
                raise ValidationError(
                    _(
                        "Aucun type de fabrication n'est "
                        "configuré pour cet entrepôt."
                    )
                )

            if (
                bom.picking_type_id
                and bom.picking_type_id
                != campaign.picking_type_id
            ):
                raise ValidationError(
                    _(
                        "La nomenclature est réservée "
                        "à un autre type de fabrication."
                    )
                )

            if (
                campaign.date_deadline
                and campaign.date_deadline
                < campaign.date_planned_start
            ):
                raise ValidationError(
                    _(
                        "L'échéance doit être postérieure "
                        "ou égale au début prévu."
                    )
                )

    # =========================================================
    # CREATE
    # =========================================================

    @api.model_create_multi
    def create(self, vals_list):

        for vals in vals_list:

            if (
                vals.get("state", "draft")
                != "draft"
                or vals.get("production_ids")
            ):
                raise UserError(
                    _(
                        "Une nouvelle campagne doit être "
                        "créée en brouillon, sans OF."
                    )
                )

            company = self.env[
                "res.company"
            ].browse(
                vals.get("company_id")
                or self.env.company.id
            )

            vals["name"] = (
                self.env["ir.sequence"]
                .with_company(company)
                .next_by_code(
                    "smart.production.campaign"
                )
                or "Nouveau"
            )

        return super().create(
            vals_list
        )

    # =========================================================
    # WRITE
    # =========================================================

    def write(self, vals):

        if {
            "name",
            "state",
            "production_ids",
        } & vals.keys():
            raise UserError(
                _(
                    "Utilisez les boutons de la campagne "
                    "pour modifier son état ou ses OF."
                )
            )

        structural = {
            "product_id",
            "product_qty",
            "bom_id",
            "warehouse_id",
            "company_id",
            "date_planned_start",
            "date_deadline",
            "priority",
        }

        if (
            structural & vals.keys()
            and any(
                campaign.state != "draft"
                for campaign in self
            )
        ):
            raise UserError(
                _(
                    "Les paramètres de production "
                    "ne peuvent être modifiés "
                    "qu'en brouillon."
                )
            )

        return super().write(
            vals
        )

    # =========================================================
    # DELETE
    # =========================================================

    @api.ondelete(
        at_uninstall=False
    )
    def _unlink_only_unused_draft(self):

        if any(
            campaign.state != "draft"
            or campaign.production_ids
            for campaign in self
        ):
            raise UserError(
                _(
                    "Seule une campagne brouillon "
                    "sans OF peut être supprimée. "
                    "Archivez les autres."
                )
            )

    # =========================================================
    # LOCK RESPONSABLE
    # =========================================================

    def _manager_lock(self):
        """Serialize workflow actions."""

        self.ensure_one()

        self.check_access(
            "write"
        )

        if not self.env.user.has_group(
            "smart_production_ai.group_smart_manager"
        ):
            raise AccessError(
                _(
                    "Seul un responsable SmartProduction "
                    "peut effectuer cette action."
                )
            )

        self.flush_recordset()

        self.env.cr.execute(
            """
            SELECT id
              FROM smart_production_campaign
             WHERE id = %s
             FOR UPDATE
            """,
            [self.id],
        )

        self.invalidate_recordset(
            [
                "state",
                "production_ids",
            ]
        )

    # =========================================================
    # CHANGEMENT D'ÉTAT INTERNE
    # =========================================================

    def _set_state(self, state):
        """Modification interne de l'état de la campagne."""

        return super(
            SmartProductionCampaign,
            self,
        ).write(
            {
                "state": state,
            }
        )

    # =========================================================
    # CLÔTURE AUTOMATIQUE
    # =========================================================

    def _try_auto_done_from_production(self):
        """Clôturer automatiquement une campagne lorsque
        tous ses OF finaux sont terminés et que la quantité
        produite couvre la quantité prévue.

        Cette méthode est interne et ne doit pas être appelée
        directement par RPC.
        """

        for campaign in self:

            # -------------------------------------------------
            # La campagne doit avoir atteint la production
            # -------------------------------------------------

            if campaign.state != "production":
                continue

            # -------------------------------------------------
            # Au moins un OF final doit exister
            # -------------------------------------------------

            if not campaign.production_ids:
                continue

            # -------------------------------------------------
            # Tous les OF finaux doivent être terminés
            # ou annulés
            # -------------------------------------------------

            if any(
                production.state
                not in (
                    "done",
                    "cancel",
                )
                for production
                in campaign.production_ids
            ):
                continue

            # -------------------------------------------------
            # Recalcul du résumé avant vérification
            # -------------------------------------------------

            campaign.invalidate_recordset(
                [
                    "production_ids",
                    "qty_done",
                ]
            )

            # -------------------------------------------------
            # Quantité terminée suffisante
            # -------------------------------------------------

            if float_compare(
                campaign.qty_done,
                campaign.product_qty,
                precision_rounding=(
                    campaign.product_uom_id.rounding
                ),
            ) < 0:
                continue

            # -------------------------------------------------
            # Clôture automatique
            # -------------------------------------------------

            campaign._set_state(
                "done"
            )

            campaign.message_post(
                body=_(
                    "Tous les ordres de fabrication "
                    "finaux sont terminés. "
                    "La campagne SmartProduction est "
                    "automatiquement passée à l'état "
                    "« Terminée »."
                )
            )

        return True


    def action_n8n_post_notification(self, body):
        """
        Publier une notification SmartProduction dans le chatter.

        Méthode réservée à l'intégration n8n.
        """

        self.ensure_one()

        # -----------------------------------------------------
        # Sécurité
        # -----------------------------------------------------

        if not (
            self.env.user.has_group(
                "smart_production_ai.group_smart_n8n"
            )
            or self.env.user.has_group(
                "base.group_system"
            )
        ):
            raise AccessError(
                _(
                    "Vous n'êtes pas autorisé à publier "
                    "des notifications SmartProduction."
                )
            )

        # -----------------------------------------------------
        # Validation
        # -----------------------------------------------------

        if not body or not isinstance(body, str):
            raise ValidationError(
                _(
                    "Le contenu de la notification "
                    "est obligatoire."
                )
            )

        body = body.strip()

        if not body:
            raise ValidationError(
                _(
                    "Le contenu de la notification "
                    "est vide."
                )
            )

        # -----------------------------------------------------
        # Normaliser les anciennes balises HTML envoyées par n8n
        # -----------------------------------------------------

        body = (
            body
            .replace("<br/>", "\n")
            .replace("<br />", "\n")
            .replace("<br>", "\n")
        )

        # -----------------------------------------------------
        # Conversion sécurisée en HTML pour le chatter Odoo
        # -----------------------------------------------------

        lines = [
            Markup.escape(line)
            for line in body.splitlines()
        ]

        body_html = Markup("<br/>").join(lines)


        # -----------------------------------------------------
        # Administrateur uniquement
        # -----------------------------------------------------

        admin_user = self.env.ref(
            "base.user_admin",
            raise_if_not_found=False,
        )

        partner_ids = []

        if (
            admin_user
            and admin_user.partner_id
        ):
            partner_ids = [
                admin_user.partner_id.id
            ]

        # -----------------------------------------------------
        # Publication + notification Administrator
        # -----------------------------------------------------

        message = self.sudo().message_post(
            body=body_html,
            message_type="notification",
            subtype_xmlid="mail.mt_note",
            partner_ids=partner_ids,
        )

        return message.id



    
    # =========================================================
    # CALCUL DES BESOINS
    # =========================================================

    def _requirements(self):
        """Besoins directs de fabrication.

        Odoo développe les kits phantom et gère les variantes.

        Les sous-assemblages normaux restent des composants :
        ce calcul n'est pas un plan d'approvisionnement récursif.
        """

        self.ensure_one()

        if (
            not self.product_id
            or not self.bom_id
            or not self.warehouse_id
            or self.product_qty <= 0
        ):
            return []

        factor = (
            self.product_uom_id._compute_quantity(
                self.product_qty,
                self.bom_id.product_uom_id,
                round=False,
            )
            / self.bom_id.product_qty
        )

        _boms, lines = (
            self.bom_id
            .with_company(
                self.company_id
            )
            .explode(
                self.product_id,
                factor,
                picking_type=self.picking_type_id,
            )
        )

        quantities = defaultdict(
            float
        )

        products = {}

        for line, info in lines:

            product = line.product_id

            if product.type != "consu":
                continue

            quantities[
                product.id
            ] += line.product_uom_id._compute_quantity(
                info["qty"],
                product.uom_id,
                round=False,
            )

            products[
                product.id
            ] = product

        source = (
            self.picking_type_id.default_location_src_id
            or self.warehouse_id.lot_stock_id
        )

        result = []

        for product_id, required in quantities.items():

            product = products[
                product_id
            ]

            available = (
                product
                .with_company(
                    self.company_id
                )
                .with_context(
                    allowed_company_ids=[
                        self.company_id.id
                    ],
                    location=source.id,
                    warehouse_id=False,
                    to_date=False,
                    from_date=False,
                    lot_id=False,
                    owner_id=False,
                    package_id=False,
                )
                .free_qty
                if product.is_storable
                else None
            )

            missing = (
                max(
                    required
                    - max(
                        available,
                        0.0,
                    ),
                    0.0,
                )
                if available is not None
                else None
            )

            result.append(
                {
                    "product": product,
                    "required": required,
                    "available": available,
                    "missing": missing,
                }
            )

        return result

    # =========================================================
    # AFFICHAGE BESOINS
    # =========================================================

    @api.depends(
        "product_id",
        "product_qty",
        "bom_id",
        "warehouse_id",
        "company_id",
    )
    def _compute_requirements(self):

        for campaign in self:

            rows = (
                campaign._requirements()
            )

            if not rows:

                campaign.requirements_html = (
                    "<p>"
                    "Renseignez le produit, la quantité, "
                    "la nomenclature et l'entrepôt."
                    "</p>"
                )

                continue

            source = (
                campaign.picking_type_id
                .default_location_src_id
                or campaign.warehouse_id
                .lot_stock_id
            )

            table = [
                (
                    "<p>"
                    "Emplacement : %s. "
                    "Stock libre au moment du chargement, "
                    "sans réservation."
                    "</p>"
                )
                % escape(
                    source.display_name
                ),
                (
                    '<table class="table table-sm '
                    'table-bordered">'
                    "<thead>"
                    "<tr>"
                    "<th>Composant</th>"
                    "<th>Unité</th>"
                    "<th>Besoin</th>"
                    "<th>Libre</th>"
                    "<th>Manquant</th>"
                    "</tr>"
                    "</thead>"
                    "<tbody>"
                ),
            ]

            def fmt(number):
                return (
                    "Non suivi"
                    if number is None
                    else f"{number:,.3f}"
                )

            for row in rows:

                table.append(
                    (
                        "<tr>"
                        "<td>%s</td>"
                        "<td>%s</td>"
                        "<td>%s</td>"
                        "<td>%s</td>"
                        "<td>%s</td>"
                        "</tr>"
                    )
                    % (
                        escape(
                            row[
                                "product"
                            ].display_name
                        ),
                        escape(
                            row[
                                "product"
                            ].uom_id.name
                        ),
                        fmt(
                            row["required"]
                        ),
                        fmt(
                            row["available"]
                        ),
                        fmt(
                            row["missing"]
                        ),
                    )
                )

            table.append(
                "</tbody></table>"
                "<p>"
                "Les sous-ensembles fabriqués restent "
                "des composants à ce niveau. "
                "Leurs matières premières ne sont pas "
                "développées ici. "
                "Les kits sont développés par Odoo. "
                "Après réservation d'un OF, son stock "
                "réservé n'est plus compté comme libre."
                "</p>"
            )

            campaign.requirements_html = (
                "".join(table)
            )

    # =========================================================
    # RAFRAÎCHIR BESOINS
    # =========================================================

    def action_refresh_requirements(self):

        self.ensure_one()

        self.check_access(
            "read"
        )

        return {
            "type": "ir.actions.client",
            "tag": "reload",
        }

    # =========================================================
    # VALIDER CAMPAGNE
    # =========================================================

    def action_validate(self):

        self._manager_lock()

        if self.state != "draft":
            raise UserError(
                _(
                    "Seule une campagne brouillon "
                    "peut être validée."
                )
            )

        self._check_configuration()

        if not self._requirements():
            raise UserError(
                _(
                    "La nomenclature ne contient "
                    "aucun composant applicable "
                    "à ce produit."
                )
            )

        self._set_state(
            "ready"
        )

        self.message_post(
            body=_(
                "Campagne validée. "
                "Le stock n'est pas réservé. "
                "Aucun achat ni workflow n8n "
                "n'a été déclenché."
            )
        )

    # =========================================================
    # CRÉATION MANUELLE OF
    # =========================================================

    def action_create_production(self):

        self._manager_lock()

        if self.production_ids:
            return (
                self.action_view_productions()
            )

        if self.state != "ready":
            raise UserError(
                _(
                    "Validez la campagne avant "
                    "de créer son OF."
                )
            )

        self._check_configuration()

        self.env[
            "mrp.production"
        ].with_company(
            self.company_id
        ).create(
            {
                "smart_campaign_id":
                    self.id,

                "company_id":
                    self.company_id.id,

                "origin":
                    self.name,

                "product_id":
                    self.product_id.id,

                "product_qty":
                    self.product_qty,

                "product_uom_id":
                    self.product_uom_id.id,

                "bom_id":
                    self.bom_id.id,

                "picking_type_id":
                    self.picking_type_id.id,

                "date_start":
                    self.date_planned_start,

                "date_deadline":
                    self.date_deadline,

                "priority":
                    self.priority,
            }
        )

        self._set_state(
            "production"
        )

        self.message_post(
            body=_(
                "OF brouillon créé. "
                "Sa confirmation et son exécution "
                "se font dans Fabrication."
            )
        )

        return (
            self.action_view_productions()
        )

    # =========================================================
    # VOIR LES OF
    # =========================================================

    def action_view_productions(self):

        self.ensure_one()

        self.check_access(
            "read"
        )

        action = {
            "type":
                "ir.actions.act_window",

            "name":
                _("Ordres de fabrication"),

            "res_model":
                "mrp.production",

            "view_mode":
                "list,form",

            "domain":
                [
                    (
                        "smart_campaign_id",
                        "=",
                        self.id,
                    )
                ],

            "context":
                {
                    "create": False,
                },
        }

        if len(
            self.production_ids
        ) == 1:

            action.update(
                view_mode="form",
                res_id=(
                    self.production_ids.id
                ),
            )

        return action

    # =========================================================
    # CLÔTURE MANUELLE
    # =========================================================

    def action_done(self):

        self._manager_lock()

        if self.state != "production":
            raise UserError(
                _(
                    "La campagne doit avoir "
                    "des OF pour être clôturée."
                )
            )

        if any(
            mo.state
            not in (
                "done",
                "cancel",
            )
            for mo
            in self.production_ids
        ):
            raise UserError(
                _(
                    "Terminez ou annulez "
                    "les OF restants "
                    "avant la clôture."
                )
            )

        if float_compare(
            self.qty_done,
            self.product_qty,
            precision_rounding=(
                self.product_uom_id.rounding
            ),
        ) < 0:
            raise UserError(
                _(
                    "La quantité terminée "
                    "est inférieure à "
                    "la quantité prévue."
                )
            )

        self._set_state(
            "done"
        )

        self.message_post(
            body=_(
                "La campagne SmartProduction "
                "a été clôturée manuellement."
            )
        )

        return True

    # =========================================================
    # ANNULATION
    # =========================================================

    def action_cancel(self):

        self._manager_lock()

        if self.state not in (
            "draft",
            "ready",
            "production",
        ):
            raise UserError(
                _(
                    "Cette campagne ne peut "
                    "plus être annulée."
                )
            )

        if any(
            mo.state != "cancel"
            for mo in self.production_ids
        ):
            raise UserError(
                _(
                    "Annulez d'abord les OF "
                    "dans Fabrication. "
                    "Une production terminée "
                    "ne peut pas être annulée ici."
                )
            )

        self._set_state(
            "cancel"
        )

    # =========================================================
    # RETOUR BROUILLON
    # =========================================================

    def action_reset_draft(self):

        self._manager_lock()

        if (
            self.state
            not in (
                "ready",
                "cancel",
            )
            or self.production_ids
        ):
            raise UserError(
                _(
                    "Le retour en brouillon "
                    "est réservé aux campagnes "
                    "sans OF."
                )
            )

        self._set_state(
            "draft"
        )