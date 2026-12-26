import sys

from common import emit

# >>> user
import dataprof as dp

baseline = dp.ProfileReport.load(sys.argv[2])  # saved by the accepted run: report.save("accepted.json")
result = dp.profile(sys.argv[1]).check(baseline=baseline, **baseline.starter_policy())
# <<< user

emit(result.passed, [f"{c.code}:{c.column}" for c in result.violations + result.unevaluated], result.verdict)
