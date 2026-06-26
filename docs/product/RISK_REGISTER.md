# Product Risk Register

| Risk ID | Severity | Likelihood | Area | Description | Mitigation | Owner |
| --- | --- | --- | --- | --- | --- | --- |
| PR-001 | High | Medium | Privacy | Lo private fields qua feed/detail/search/notification | Public/private schema boundary, privacy tests, code review gate | Backend |
| PR-002 | High | Medium | Scope | MVP bi troi scope sang AI/OCR/fine-tune | Khoa scope docs, ADR, phase audits | Product |
| PR-003 | High | Medium | Matching | Threshold sai tao false positive/false negative | Match policy, explainability, threshold tests | Backend |
| PR-004 | Medium | Medium | DX | Phase 1 scaffold lech stack docs | Tech decision record + review truoc implement | Engineering |
| PR-005 | Medium | Medium | Localization | UI shell hardcode text gay debt song ngu | i18n policy + smoke checks | Frontend |
| PR-006 | Medium | Low | Storage | Anh nhay cam bi public nham | Privacy scope, MIME/size validation, default private mode | Backend |
| PR-007 | Medium | Medium | Admin | Report moderation thieu audit trail | Audit log, admin guard, reported-conversation rule | Backend/Admin |
| PR-008 | High | Medium | Privacy | Image upload chua PII trong pixel (student card, CCCD, wallet photo) | Image privacy warning, redaction flow, post-check policy | Backend/Frontend |
| PR-009 | Medium | Medium | Image | OCR redaction box misaligned hoac bo sot vung nhay cam | User preview + confirm before publish; redaction la assist, khong phai source of truth | Backend |
