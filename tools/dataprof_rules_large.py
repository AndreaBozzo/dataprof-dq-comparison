import sys

from common import emit

# >>> user
import dataprof as dp

report = dp.profile(sys.argv[1], unique_count_exact_limits={"order_id": 10_000_000})  # exact past 1M distinct
result = report.check(
    max_null_count={"customer_id": 0},  # R1, exact count
    unique_columns=["order_id"],  # R2
    max_null_percentage={"email": 7},  # R6
    min_value={"amount": 0},  # R3
    require_columns=["order_id", "customer_id", "amount", "email", "country", "status", "created_at"],  # R5 (presence only)
    column_types={"amount": "float"},  # R7, the type most values have
    max_invalid_count={"amount": 0},  # R7, and every value parses as it
)
# R4: no check() keyword in 0.16.0
# <<< user

emit(result.passed, [f"{c.code}:{c.column}" for c in result.violations + result.unevaluated], result.verdict)
