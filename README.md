# SmartProduction AI — ERP & Manufacturing Automation

Academic engineering project, ISIMS, 2026–2027.

SmartProduction AI automates the coordination of an SP-125 motorcycle manufacturing campaign using Odoo 19 Community and n8n. Despite its historical name, the final implementation does not include AI, machine learning or forecasting.

## Architecture

```mermaid
flowchart LR
    U[Production manager] --> O[Odoo 19 Community]
    O <--> P[(PostgreSQL via Odoo ORM)]
    O -->|Queued webhook events| N[n8n]
    N -->|JSON-RPC| O
```

Odoo remains the system of record. n8n orchestrates stock checks, purchasing and manufacturing decisions without writing directly to PostgreSQL.

## Features

- Production campaign management and bill of materials analysis.
- Stock availability checks and draft requests for quotation for missing components.
- Supplier selection using price and lead time, with human purchase approval.
- Intermediate frame manufacturing and final motorcycle assembly.
- Event-driven resumption using `campaign.validated`, `purchase.received` and `subassembly.completed`.
- Duplicate prevention, event retries, chatter notifications and automatic campaign closure.

## Technologies

Odoo 19 Community, Python, PostgreSQL, Odoo ORM, n8n, JSON-RPC, webhooks and event-driven architecture.

## Repository structure

```text
SmartProduction-AI/
├── odoo/smart_production_ai/  # Custom Odoo module
├── n8n/                      # Sanitized workflow templates
├── README.md
├── .gitignore
├── LICENSE
└── COPYING.GPL-3
```

## Getting started

1. Install Odoo 19 Community, PostgreSQL and n8n in a test environment.
2. Install the custom module following the [Odoo module guide](odoo/smart_production_ai/README.md).
3. Configure products, suppliers, stock and bills of materials for the SP-125 scenario.
4. Import and configure the workflows following the [n8n guide](n8n/README.md). Import the orchestration workflow first and reconnect the entry workflow to it.
5. Configure the Odoo webhook parameters, dedicated integration user and credentials. Keep real secrets outside the public repository.
6. Test the complete campaign lifecycle before using the integration.

No populated database or real credentials are distributed. The workflow templates require local configuration and have not been rerun after sanitization.

## Validation and limitations

The final academic report documents ten successful functional scenarios in the original environment, including stock availability, replenishment, partial receipts, subassembly production, supplier selection, duplicate prevention, notifications and campaign closure. See the [validation notes](odoo/smart_production_ai/docs/VALIDATION.md) and [acceptance scenarios](odoo/smart_production_ai/docs/RECETTE.md).

The implementation is specialized to the SP-125 scenario and one intermediate manufacturing level. Purchase approval remains human-controlled. No measured cost or time savings are claimed.

## Contributors

Ahmed Hamda and Yacine Dhouib — academic project team.

## License

The Odoo module declares LGPL-3 in its manifest. The corresponding license texts are provided in [LICENSE](LICENSE) and [COPYING.GPL-3](COPYING.GPL-3). Third-party components retain their own licenses. Distribution of other project materials is subject to their respective rights holders' permission.
