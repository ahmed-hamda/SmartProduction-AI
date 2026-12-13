from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSmartProductionCampaign(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.finished = cls.env['product.product'].create({'name': 'TEST Moto SP', 'type': 'consu', 'is_storable': True})
        cls.component = cls.env['product.product'].create({'name': 'TEST Roue SP', 'type': 'consu', 'is_storable': True})
        cls.bom = cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.finished.product_tmpl_id.id,
            'product_qty': 1.0, 'type': 'normal', 'company_id': cls.company.id,
            'bom_line_ids': [Command.create({'product_id': cls.component.id, 'product_qty': 2.0})],
        })
        cls.reader = cls.env['res.users'].create({
            'name': 'SP Reader', 'login': 'sp_reader_test',
            'company_id': cls.company.id, 'company_ids': [Command.set(cls.company.ids)],
            'group_ids': [Command.set([cls.env.ref('smart_production_ai.group_smart_user').id])],
        })

    def campaign(self, **values):
        vals = {'title': 'Test campagne', 'product_id': self.finished.id, 'product_qty': 3.0,
                'bom_id': self.bom.id, 'warehouse_id': self.warehouse.id, 'company_id': self.company.id}
        vals.update(values)
        return self.env['smart.production.campaign'].create(vals)

    def test_positive_quantity_and_matching_bom(self):
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.campaign(product_qty=0)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.campaign(product_id=self.component.id)

    def test_requirements_aggregate_repeated_component(self):
        self.bom.write({'bom_line_ids': [Command.create({'product_id': self.component.id, 'product_qty': 1.0})]})
        rows = self.campaign()._requirements()
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]['required'], 9.0)
        self.assertAlmostEqual(rows[0]['missing'], 9.0)

    def test_create_mo_is_idempotent_and_draft(self):
        campaign = self.campaign()
        campaign.action_validate()
        campaign.action_create_production()
        campaign.action_create_production()
        self.assertEqual(len(campaign.production_ids), 1)
        self.assertEqual(campaign.production_ids.state, 'draft')
        self.assertEqual(campaign.production_ids.product_qty, 3.0)
        self.assertEqual(campaign.production_ids.company_id, campaign.company_id)
        self.assertEqual(campaign.state, 'production')

    def test_cannot_forge_state_or_edit_validated_quantity(self):
        campaign = self.campaign()
        with self.assertRaises(UserError):
            campaign.write({'state': 'done'})
        campaign.action_validate()
        with self.assertRaises(UserError):
            campaign.write({'product_qty': 25})
        campaign.action_reset_draft()
        campaign.write({'product_qty': 4})

    def test_reader_cannot_validate_or_create(self):
        campaign = self.campaign().with_user(self.reader)
        self.assertEqual(campaign.title, 'Test campagne')
        with self.assertRaises(AccessError):
            campaign.action_validate()
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.env['smart.production.campaign'].with_user(self.reader).create({
                'title': 'Interdit', 'product_id': self.finished.id, 'product_qty': 1,
                'bom_id': self.bom.id, 'warehouse_id': self.warehouse.id})

    def test_cannot_cancel_or_close_active_mo(self):
        campaign = self.campaign()
        campaign.action_validate()
        campaign.action_create_production()
        with self.assertRaises(UserError):
            campaign.action_cancel()
        with self.assertRaises(UserError):
            campaign.action_done()

    def test_copy_campaign_restarts_draft(self):
        campaign = self.campaign()
        campaign.action_validate()
        duplicate = campaign.copy({'title': 'Copie'})
        self.assertEqual(duplicate.state, 'draft')
        self.assertFalse(duplicate.production_ids)
        self.assertNotEqual(duplicate.name, campaign.name)

    def test_backorder_payload_keeps_link(self):
        campaign = self.campaign()
        campaign.action_validate()
        campaign.action_create_production()
        payload = campaign.production_ids.copy_data()[0]
        self.assertEqual(payload['smart_campaign_id'], campaign.id)

    def test_manual_mo_duplicate_is_independent(self):
        campaign = self.campaign()
        campaign.action_validate()
        campaign.action_create_production()
        duplicate = campaign.production_ids.copy()
        self.assertFalse(duplicate.smart_campaign_id)

    def test_company_rule(self):
        other_company = self.env['res.company'].create({'name': 'SP Société B'})
        other_wh = self.env['stock.warehouse'].search([('company_id', '=', other_company.id)], limit=1)
        if not other_wh:
            other_wh = self.env['stock.warehouse'].create({'name': 'SP Entrepôt B', 'code': 'SPB', 'company_id': other_company.id})
        other_bom = self.bom.copy({'company_id': other_company.id})
        campaign = self.with_company_campaign(other_company, other_wh, other_bom)
        with self.assertRaises(AccessError):
            campaign.with_user(self.reader).with_context(allowed_company_ids=[self.company.id]).read(['title'])

    def with_company_campaign(self, company, warehouse, bom):
        return self.env['smart.production.campaign'].with_company(company).create({
            'title': 'Autre société', 'company_id': company.id, 'warehouse_id': warehouse.id,
            'product_id': self.finished.id, 'product_qty': 1, 'bom_id': bom.id})
