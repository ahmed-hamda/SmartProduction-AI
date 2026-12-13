# Functional acceptance scenarios

Based on section 9 of the final project report (December 2026). Use a test database, configured workflows, SP-125 products, frame BoM, suppliers and inventory. Reset or isolate campaigns between scenarios. Confirm purchases and complete manufacturing operations in Odoo where required.

| Scenario | Expected result |
| --- | --- |
| Full stock | Final manufacturing order created without RFQ or frame order |
| Partial stock | RFQs cover missing components only |
| Partial receipt | No resumption until all campaign receipts are complete |
| Frame available | Intermediate frame manufacturing branch skipped |
| Frame missing | Replenish tubes if required, then create intermediate order |
| Multiple suppliers | Draft RFQs grouped by selected supplier |
| Alternative supplier | More advantageous available offer selected for battery/brakes in the reference scenario |
| Duplicate prevention | Replayed events do not create duplicate active RFQs or manufacturing orders |
| Notifications | Chatter tracks shortage, receipt, subassembly and final progress |
| Automatic closure | Campaign completes after the final production target is met |

For each scenario, inspect campaign state, linked orders, quantities, chatter, event queue and n8n execution history. Record actual results and failures. These scenarios are a manual acceptance checklist, not an automated test suite.
