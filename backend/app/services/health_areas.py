"""The five Financial Health areas. Every scored check belongs to exactly one.

Each area answers one everyday question. The score counts only the worst check in each
area (yellow 20, red 30), so two checks about the same problem never count twice.
"""

PROFIT = "Profit"                # Is money left over?
PAYING_BILLS = "Paying bills"    # Can the shop pay its bills?
MONEY_TIED_UP = "Money tied up"  # Is money moving, not stuck?
BORROWING = "Borrowing"          # Are loans at a safe level?
SALES_TREND = "Sales trend"      # Are sales holding up?

AREAS = (PROFIT, PAYING_BILLS, MONEY_TIED_UP, BORROWING, SALES_TREND)

# A prompt to check data entry (for example an unusual jump in sales). Shown, never scored.
RECORD_CHECK = "Record check"
