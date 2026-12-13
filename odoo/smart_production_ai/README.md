# SmartProduction AI — Odoo 19 Community

Module version: `19.0.2.2.0` | License: LGPL-3

Academic manufacturing automation project using Odoo 19 Community and n8n. Odoo is the system of record for production campaigns, inventory, purchases, receipts and manufacturing orders. n8n coordinates the business workflow through JSON-RPC. PostgreSQL is accessed through Odoo ORM, not directly by n8n.

The historical project name includes AI, but the final implementation does not include machine learning or forecasting.

## Features

- Production campaigns with product, quantity, bill of materials (BoM), warehouse, scheduling and priority.
- Stock requirements and availability checks; purchase requests for shortages, grouped by selected supplier.
- Supplier selection based on available price and lead-time criteria; human purchase approval in Odoo.
- Intermediate frame manufacturing and final SP-125 motorcycle manufacturing.
- Event-driven resumption after complete purchase receipts and subassembly completion.
- Campaign traceability, chatter notifications, event queue, retries and duplicate prevention.
- Automatic campaign closure when the required final quantity has been produced.

## Installation

1. Install Odoo 19 Community with PostgreSQL. Back up any existing database and custom module before changes. Use a separate test database for initial setup.
2. Copy this `smart_production_ai` directory into a configured custom addons directory. Ensure its parent directory is in `addons_path` and that `__manifest__.py` is directly inside the module directory.
3. Restart Odoo, enable developer mode, update the Apps list and install SmartProduction AI. Upgrade the module instead if already installed.
4. Dependencies declared in the manifest: `mail`, `mrp`, `purchase_stock`, `sale_management`.
5. Configure campaign access groups and a dedicated integration user with the necessary permissions for manufacturing, inventory, purchasing and the integration methods. Review actual permissions before use; do not use an administrator API key as a shortcut.
6. Configure products, stock locations, suppliers, prices, lead times and BoMs for the SP-125 scenario. The module does not provide a ready-to-run populated production database.

## n8n integration

See [workflow setup](../../n8n/README.md). Import the orchestration workflow first, then the webhook workflow; reconnect the Execute Workflow node to the imported orchestration workflow. Configure the local Odoo host, database, integration user, API key and instance-specific record IDs. Store secrets securely and never commit configured exports.

In Odoo developer mode, open Settings > Technical > Parameters > System Parameters and configure:

| Parameter | Purpose |
| --- | --- |
| `smart_production.n8n_webhook_url` | Published webhook URL for the campaign entry workflow (path `smartproduction/campaign/validated`) |
| `smart_production.n8n_webhook_token` | Secret matching the n8n HTTP Header Auth credential, header `X-SmartProduction-Token` |

The transport permits HTTPS or HTTP on localhost only. Use a reachable URL and HTTPS for non-loopback hosts. Configure the scheduled event dispatch action and verify it is active. The webhook must acknowledge the event with JSON containing `accepted: true` and the matching `event_id`.

## Workflow

1. Create and validate a production campaign in Odoo (`campaign.validated`).
2. n8n checks stock and the BoM. If stock is sufficient, it creates the final manufacturing order. Otherwise, it prepares draft RFQs for shortages.
3. A responsible user approves purchases and processes receipts in Odoo. `purchase.received` resumes the workflow after all campaign purchases are received.
4. If the frame is missing, the workflow checks raw materials, replenishes if necessary and creates an intermediate manufacturing order. `subassembly.completed` resumes final production.
5. Complete the final manufacturing order in Odoo. The campaign closes when its production target is met.

## Source layout

| Path | Responsibility |
| --- | --- |
| `models/campaign.py` | Campaign lifecycle, requirements and manufacturing links |
| `models/campaign_n8n.py` | Campaign integration and event payloads |
| `models/n8n_event.py` | Event queue, delivery and integration methods |
| `models/n8n_transport.py` | Authenticated HTTP delivery and acknowledgement checks |
| `models/mrp_production.py` | Manufacturing links and completion hooks |
| `models/purchase_order.py`, `models/stock_picking.py` | Purchase and receipt integration |
| `security/`, `views/`, `data/` | Access control, UI, sequences and scheduled action |
| `tests/` | Existing Odoo campaign test suite |
| `docs/` | Acceptance scenarios, validation and roadmap |

## Validation and limitations

The final project report documents ten successful functional scenarios in the original Odoo/n8n environment. The public workflow templates require configuration and have not been rerun after sanitization. See [validation](docs/VALIDATION.md) and [acceptance tests](docs/RECETTE.md). The current workflow is specialized to the SP-125 frame subassembly; it is not a generic recursive manufacturing engine. Purchase approval remains human-controlled.
