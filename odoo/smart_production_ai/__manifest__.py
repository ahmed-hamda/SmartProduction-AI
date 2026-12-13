{
    "name": "SmartProduction AI",
    "version": "19.0.2.2.0",
    "summary": "Event-driven manufacturing campaigns and n8n integration",
    "description": """
Production campaigns, stock requirements, purchase and manufacturing links,
and event-driven integration with n8n for the SP-125 manufacturing workflow.
The final implementation does not include AI or forecasting.
    """,
    "author": "Ahmed Hamda",
    "license": "LGPL-3",
    "category": "Manufacturing",
    "depends": [
        "mail",
        "mrp",
        "purchase_stock",
        "sale_management",
    ],
    "data": [
        "security/smart_production_security.xml",
        "security/n8n_event_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence.xml",
        "views/campaign_views.xml",
        "views/mrp_production_views.xml",
        "views/purchase_order_views.xml",
        "views/menu_views.xml",
        "views/n8n_event_views.xml",
        "data/n8n_cron.xml",
        
    ],
    "application": True,
    "installable": True,
    "auto_install": False,
}