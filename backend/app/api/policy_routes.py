from fastapi import APIRouter

router = APIRouter(prefix="/platform-policy", tags=["platform policy"])


@router.get("/")
def get_platform_policy():
    return {
        "title": "FINEXT Platform Policy",
        "version": "0.1",
        "status": "Draft for operational review",
        "prepared_on": "2026-10-03",
        "notice": (
            "This is a product-governance baseline, not a privacy notice, contract, "
            "or legal advice. It describes intended rules and identifies controls "
            "that must be completed before production deployment."
        ),
        "sections": [
            {
                "title": "Purpose and scope",
                "summary": "This policy governs FINEXT bookkeeping, inventory, statements, financial-health analysis, AI forecasts, and loan-readiness indicators.",
                "controls": [
                    "FINEXT provides recordkeeping and decision-support tools; it is not a bank, lender, accounting firm, or source of regulated financial advice.",
                    "Users remain responsible for the accuracy and lawful use of information they enter or import.",
                ],
            },
            {
                "title": "Financial data and records",
                "summary": "Calculations and reports are derived from opening balances, transactions, and inventory records entered into the platform.",
                "controls": [
                    "Imported data should be reviewed before confirmation. Validation checks can catch format and accounting issues but cannot verify that source records are true.",
                    "Statements and metrics should be traceable to ledger data and treated as estimates when records are incomplete, unverified, or out of date.",
                    "Users should avoid entering passwords, payment-card details, or personal information that is not needed for business bookkeeping.",
                ],
            },
            {
                "title": "Risk and loan-readiness decisions",
                "summary": "Threshold-based financial rules are the primary source for current health signals and indicative readiness results.",
                "controls": [
                    "A FINEXT health label or readiness result is not a credit decision, loan offer, guarantee, or promise of approval.",
                    "Any real lending decision must be made by an authorized human using verified information, applicable lending criteria, and a review process outside this indicator.",
                    "Missing, conflicting, or insufficient records should lead to caution or review, not an assumption that a business is safe to lend to.",
                ],
            },
            {
                "title": "AI use and oversight",
                "summary": "AI output is supplementary to the transparent financial rules and must not become the sole basis for a consequential decision.",
                "controls": [
                    "Predictions are estimates based on available financial features; they can be wrong and may be unreliable when data is sparse or unrepresentative.",
                    "AI must not override accounting validation, hard risk controls, or a qualified human review.",
                    "Before operational use, model changes require documented testing, explainability, performance and drift review, and a fallback when a prediction is unavailable.",
                    "Business data must not be sent to an external model provider or used for unrelated model training without a separately disclosed and authorized basis.",
                ],
            },
            {
                "title": "Access, privacy, and security",
                "summary": "Business financial records are sensitive and should only be available to authenticated users authorized for that business.",
                "controls": [
                    "The current application authenticates accounts and checks business membership on protected business routes; users must keep their sign-in credentials private.",
                    "Before production, operators must configure HTTPS, restrict cross-origin access, protect secrets and backups, and test access controls and incident response.",
                    "The current product does not provide account-wide data export or deletion controls. A documented request, retention, and deletion process must be established before public launch.",
                    "No fixed retention period or encryption-at-rest guarantee is stated by this draft; operators must define and verify these controls for the actual hosting environment.",
                ],
            },
            {
                "title": "Corrections, review, and accountability",
                "summary": "Users should correct source records when results look wrong and should not rely on a score without reviewing its basis.",
                "controls": [
                    "Users should review imported rows, transaction history, accounting balances, and statement periods before sharing a report.",
                    "Material model, policy, or risk-rule changes should be documented, tested, and reviewed by an accountable operator before release.",
                    "A production operator must provide a clear channel for data correction, privacy requests, complaints, and security incidents.",
                ],
            },
            {
                "title": "Status and review",
                "summary": "This first version is a product baseline and is not evidence of regulatory compliance or completed production controls.",
                "controls": [
                    "The current code does not provide a dedicated audit-log or model-monitoring workflow; these remain production-readiness requirements.",
                    "The policy must be reviewed with qualified legal, privacy, security, and financial-services professionals before production use, and whenever product behavior or applicable requirements change.",
                ],
            },
        ],
    }