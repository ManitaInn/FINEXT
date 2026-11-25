# FINEXT production-readiness checklist (internal)

**Prepared:** 2026-10-03 · **Updated:** 2026-11-25

> For the team, not for users. Users see the short Terms & disclaimer page in the app
> (`frontend/src/pages/PlatformPolicyPage.tsx`). This file lists the rules FINEXT follows and
> the controls that still have to be in place before a real public launch. It is not legal advice.

## Purpose and scope

This policy governs FINEXT bookkeeping, statements, rule-based financial-health analysis, and loan-readiness indicators.

- FINEXT provides recordkeeping and decision-support tools; it is not a bank, lender, accounting firm, or source of regulated financial advice.
- Users remain responsible for the accuracy and lawful use of information they enter or import.

## Financial data and records

Calculations and reports are derived from opening balances and transactions entered into the platform.

- Imported data should be reviewed before confirmation. Validation checks can catch format and accounting issues but cannot verify that source records are true.
- Statements and metrics should be traceable to ledger data and treated as estimates when records are incomplete, unverified, or out of date.
- Users should avoid entering passwords, payment-card details, or personal information that is not needed for business bookkeeping.

## Risk and financing-readiness indicators

Threshold-based financial rules are the primary source for current health signals and indicative readiness results.

- A FINEXT health label or readiness result is not a credit decision, loan offer, guarantee, or promise of approval.
- Any real lending decision must be made by an authorized human using verified information, applicable lending criteria, and a review process outside this indicator.
- Missing, conflicting, or insufficient records should lead to caution or review, not an assumption that a business is safe to lend to.

## Access, privacy, and security

Business financial records are sensitive and should only be available to authenticated users authorized for that business.

- The current application authenticates accounts and checks business membership on protected business routes; users must keep their sign-in credentials private.
- Before production, operators must configure HTTPS, restrict cross-origin access, protect secrets and backups, and test access controls and incident response.
- The current product does not provide account-wide data export or deletion controls. A documented request, retention, and deletion process must be established before public launch.
- No fixed retention period or encryption-at-rest guarantee is stated by this draft; operators must define and verify these controls for the actual hosting environment.
- Business data must not be sent to an external model provider or used for unrelated model training without a separately disclosed and authorized basis.

## Corrections, review, and accountability

Users should correct source records when results look wrong and should not rely on a score without reviewing its basis.

- Users should review imported rows, transaction history, accounting balances, and statement periods before sharing a report.
- Material policy or risk-rule changes should be documented, tested, and reviewed by an accountable operator before release.
- A production operator must provide a clear channel for data correction, privacy requests, complaints, and security incidents.

## Status and review

This first version is a product baseline and is not evidence of regulatory compliance or completed production controls.

- The current code does not provide a dedicated audit-log workflow; these remain production-readiness requirements.
- The policy must be reviewed with qualified legal, privacy, security, and financial-services professionals before production use, and whenever product behavior or applicable requirements change.
