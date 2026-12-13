# SmartProduction AI — n8n workflows

Import orchestration-production.json first, then campaign-validated.json. In the Execute Workflow node, select the imported orchestration workflow. Configure HTTP Header Auth on the webhook to match the Odoo module settings.

Replace YOUR_ODOO_HOST, YOUR_ODOO_DATABASE, YOUR_ODOO_API_KEY and the placeholder user ID (0, immediately after the database argument) with local configuration. Prefer secure secret storage rather than hardcoding real API keys. The host can be host.docker.internal when n8n runs in Docker and Odoo runs on the host. Never commit configured exports containing secrets. Review instance-specific product and other record IDs before running. Activate only after configuration and testing.

These are sanitized templates; runtime execution has not been tested.
