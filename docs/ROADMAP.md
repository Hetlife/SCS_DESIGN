# Company operations roadmap

## Foundation now

- One canonical skill source, portable catalog, local metadata CLI, versioned disabled workflow recipes, LucyOS-compatible discovery.
- Keep entity registrations, client records, private artifacts and scheduling with LucyOS. Skills remain reusable across companies.

## Next releases — build in this order

| Priority | Feature | Reuse in LucyOS | First deliverable / proof |
|---|---|---|---|
| P0 | Company onboarding and scoped runtime artifact resolver | canonical state, approvals, privacy/DLP | Two mock companies; prove zero cross-company reads |
| P0 | Safe worker adapter for existing deterministic builders | task queue, sandbox, approvals, evidence | Started: schedule and BOQ run through LucyOS ([how](LUCYOS_AUTOMATION.md)). Left: sandbox and blocked network |
| P1 | Project and site dashboards | project management, workflow compiler, TaskCheck | Weekly schedule/delay/procurement report from evidence |
| P1 | Finance control and payment tracking | finance-read, collections, invoicing | Budget vs actual, receivable age, scoped GST snapshots |
| P1 | Client pipeline and proposals | CRM, client onboarding, proposal builder | Inquiry to approved scope and proposal draft |
| P1 | Vendor and materials | procurement, vendor onboarding, purchase order | Comparable quote and material lead-time review |
| P1 | Design assistant and drawing register | document management, knowledge SOP | Revision/RFI register, drawing coordination checklist |
| P2 | Architects' visualisation pipeline | image processing, design tokens | Render brief/quality checklist, verified assets |
| P2 | Team operations | HR, task queue, reporting | Timesheets, workload and action review, not payroll disbursement |
| P2 | Multi-jurisdiction accounting and prefab business pack | existing finance, compliance, approvals | Separate profiles, verified local rules, modular product BOQ |

Every release has synthetic fixtures, scoped inputs, draft outputs, review/evidence, a version pin and rollback. No new generic core services in SCS Design. Do not activate a capability merely because it appears in the roadmap.
