# Runbook: TypeError / decimal-float mismatches in checkout pricing

**Symptoms:** `TypeError: unsupported operand type(s) for *: 'decimal.Decimal' and 'float'`
or similar arithmetic exceptions raised from `services/checkout/pricing.py`.

**Likely cause:** A recent change mixed `Decimal` and `float` types when computing
cart totals or applying discounts. Python does not implicitly convert between
these types.

**Immediate mitigation:**
1. Roll back the most recent deploy touching `services/checkout/pricing.py`.
2. If rollback is not possible, hotfix by wrapping all monetary values in
   `Decimal(str(x))` before arithmetic.

**Root-cause fix:** Ensure all money values enter the pricing pipeline as
`Decimal` at the boundary (API deserialization), not just inside `compute_total`.

**Owner:** checkout-platform team
