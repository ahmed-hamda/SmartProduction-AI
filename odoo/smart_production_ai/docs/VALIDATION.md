# Validation

## Original project environment

The final project report (December 2026, section 9) records all ten functional acceptance scenarios as validated. An end-to-end run covered multiple suppliers, replenishment, frame manufacturing, resumption on `subassembly.completed`, final manufacturing and automatic campaign closure. The report records successful corresponding n8n executions and Odoo chatter traceability.

## Reliability mechanisms

- Active RFQ lookup by campaign and supplier.
- Active intermediate manufacturing order lookup by source campaign and frame product.
- Active final manufacturing order lookup by campaign and final product.
- JSON-RPC response checks, event delivery states and retry tracking.
- Authenticated webhook transport with acknowledgement validation.

## Existing automated tests

`tests/test_campaign.py` contains ten campaign test methods covering quantities and BoMs, repeated components, draft order idempotency, state protection, reader permissions, active order constraints, campaign copying, backorder links, independent order duplication and company rules. Their presence does not establish that they pass on the current release. Run them on an Odoo test database and review compatibility with the final implementation.

## Public repository limitations

The sanitized n8n exports have not been executed again after anonymization. The documentation update does not change or retest business logic. No independent runtime security audit, performance benchmark or measured cost savings are claimed. Validate local configuration and permissions before deployment.
