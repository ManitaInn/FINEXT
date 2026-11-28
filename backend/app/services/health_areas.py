"""The five Financial Health areas. Every scored check belongs to exactly one.

Each area answers one everyday question. The score counts only the worst check in each
area (yellow 20, red 30), so two checks about the same problem never count twice.
"""

PROFIT = "Profit"                # Is the shop making a profit?
PAYING_BILLS = "Paying bills"    # Can the shop pay its bills?
MONEY_TIED_UP = "Money tied up"  # Are payments and stock on time?
BORROWING = "Borrowing"          # Is the shop's borrowing safe?
SALES_TREND = "Sales trend"      # Are sales steady?

AREAS = (PROFIT, PAYING_BILLS, MONEY_TIED_UP, BORROWING, SALES_TREND)

# A prompt to check data entry (for example an unusual jump in sales). Shown, never scored.
RECORD_CHECK = "Record check"
