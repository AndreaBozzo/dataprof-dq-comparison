# Findings, 2026-12-26

All six tools were rerun on the versions that were current on this day: dataprof 0.16.0, soda-duckdb 4.35.0,
pandera 0.37.1, great-expectations 1.25.0, databricks-labs-dqx 0.17.2 on pyspark 3.5.9 with Temurin 17, and
ydata-profiling 4.18.4. Python 3.12 on Windows. Raw numbers are in `results.json` and `scale.json`, and
`python run.py` and `scale.py` produce them again.

New in this run:

- Each defect is also tested alone (`work/only_D1.csv` to `only_D7.csv`), so a tool gets credit for a defect only
  when that defect makes it fail.
- dataprof uses the rules it gained in 0.15.0 for value bounds and column types, and its starter policy.
- Time and memory are measured at 10 thousand, 1 million and 5 million rows.

## Scenario A: the seven rules written by hand

One defect per file:

| defect | Soda v4 | pandera | GX | DQX | dataprof 0.16.0 |
|---|---|---|---|---|---|
| D1 duplicate order_id | yes | yes | yes | yes | yes, `unique_columns` |
| D2 customer_id nulls | yes | yes | yes | yes | yes, `max_null_count` |
| D3 negative amount | yes | yes | yes | yes | yes, `min_value` |
| D4 status 'shiped' | yes | yes | yes | yes | **no**, no allowed-values rule |
| D5 email nulls 2% to 15% | yes | yes | yes | yes | yes, `max_null_percentage` |
| D6 added column | yes | yes | yes | yes | **no**, needs a baseline |
| D7 '12,50' amounts | yes | yes | yes | yes | yes, `max_invalid_count` |
| fails on a clean file | no | no | no | no | no |
| user lines (code + config) | 41 | 20 | 26 | 37 | 11 |

All seven defects in one file (`today.csv`) change one result. For Soda, one text value makes `amount` a VARCHAR in
DuckDB, the batched query fails and five unrelated checks are NOT_EVALUATED. The verdict is still a failure, from
the schema check.

dataprof has no rule for a set of allowed values in 0.16.0. One is merged for the next release
(AndreaBozzo/dataprof#1067). `forbid_added_columns` works only against a saved report, so an exact column set cannot be
written by hand.

## Scenario B: learn from the accepted file, gate the next ones

A defect counts only when a rule fails that does not also fail on a clean day.

| | lines | clean day | defects caught alone |
|---|---|---|---|
| dataprof, chosen baseline rules | 10 | pass | D5, D6 |
| dataprof, `starter_policy()` | 3 | pass | D1 |
| pandera `infer_schema` | 8 | **fail**, order_id and created_at above the learned maximum | D2, D3, D7 |
| DQX profiler and generator | 11 | **fail**, 4 range rules | D2, D4 |

- Learned minimums and maximums break every new day on ids and timestamps. Only the two dataprof gates pass a clean
  day.
- DQX profiles a sample, and its rules fail the very file they were learned from.
- No learned gate comes close to the hand-written rules. dataprof's starter policy misses a column that gains
  nulls. That changes in the next release (AndreaBozzo/dataprof#1664).

## Scenario C: no rules at all

| | lines | flagged |
|---|---|---|
| dataprof `findings()` | 2 | D7 as `locale_numbers`, D6 as `null_heavy` on the new column |
| ydata-profiling alerts | 3 | D6 as MISSING on the new column, D1 only because the UNIQUE alert on order_id disappears |

Neither flags D2, D3, D4 or D5.

## What a failure tells you

For the four negative amounts in `only_D3.csv`:

| tool | rows that failed | how many | example value |
|---|---|---|---|
| pandera | row index of each one | yes | yes |
| GX | row index, first 20 | yes | yes |
| DQX | the failing rows, as a DataFrame | yes | yes |
| Soda | no | yes | no |
| dataprof | no | no | the lowest value |

dataprof gives a count for nulls, repeated keys and values that do not parse, but not for bounds, and it never names
rows.

## Time and memory by file size

Scenario A on a clean CSV, including interpreter start. Fastest of three runs, one run for DQX. Peak memory adds up
the process and its children.

| | 10k rows, 0.7 MB | 1M rows, 72 MB | 5M rows, 364 MB |
|---|---|---|---|
| dataprof | 0.2 s, 36 MB | 3.0 s, 82 MB | 12.5 s, 81 MB (inconclusive) |
| dataprof, exact key count | 0.2 s, 39 MB | 2.9 s, 107 MB | 13.2 s, 256 MB |
| Soda v4 + DuckDB | 1.1 s, 95 MB | 1.6 s, 246 MB | 3.0 s, 601 MB |
| pandera | 0.8 s, 92 MB | 1.3 s, 255 MB | 3.2 s, 1,031 MB |
| GX | 2.7 s, 205 MB | 4.2 s, 477 MB | 9.7 s, 1,352 MB |
| DQX | 11.4 s, 687 MB | 11.8 s, 992 MB | 19.4 s, 1,611 MB |

The DQX email rule is a row count, so `scale.py` sets it to 7% of each file.

- dataprof is the fastest on a small file and uses the least memory at every size.
- dataprof is slower than Soda, pandera and GX at 5 million rows. It computes the full profile, where the others
  compute only the rules.
- Past one million distinct values dataprof estimates a distinct count, so by default `unique_columns` on a 5 million
  row key is **inconclusive**. The message names the option that settles it (`unique_count_exact_limits`), shown in
  the second row.

## Footprint

| | packages | MB installed | prerequisites |
|---|---|---|---|
| dataprof 0.16.0 | 1 | 25 | none |
| Soda v4 + DuckDB | 30 | 71 | load the CSV into DuckDB first |
| pandera | 14 | 108 | pandas |
| GX | 36 | 276 | pandas |
| DQX | 31 | 607 | Java 17, Spark, mocked workspace |
| ydata-profiling | 55 | 518 | setuptools<80 (imports pkg_resources) |

`databricks-labs-dqx` 0.17.2 imports pandas without declaring it, so pandas and pyarrow are installed by hand.
`DQEngine` calls the workspace at construction, so outside Databricks it needs a mocked WorkspaceClient.

## dataprof issues found on the way

1. **Key column chosen by column order.** With no `identifier_columns` hint the
   first id-like name is the key. Putting `customer_id` before `order_id` in
   the accepted file moves the score 99.21 to 96.25 (uniqueness 100 to 80.24):
   a foreign key is scored as the table key. Filed as AndreaBozzo/dataprof#1065, fixed in 0.13.0.
2. **Raw accessor float noise**: `report["email"].null_percentage` is
   15.010000000000002 (serialized 15.01).

## Earlier runs

The tables of the 2026-10-24 run are in the git history. Until 2026-12-21 only dataprof was rerun.

**Recheck on the 0.16.0 wheel, 2026-12-21.** `envs/dataprof016` holds 0.16.0 from PyPI; all nine
dataprof cells give the verdicts and failed checks recorded below. The other tools were not rerun.

**Recheck on the 0.15.0 wheel, 2026-12-06.** `envs/dataprof015` holds 0.15.0; all nine
dataprof cells give the verdicts and failed checks recorded below (satellite sweep against the
PyPI wheel). The other tools were not rerun.

**Recheck on the 0.14.1 wheel, 2026-11-22.** `envs/dataprof014` now holds 0.14.1; all nine
dataprof cells give the verdicts and failed checks recorded below. The other tools were not rerun.

**Recheck on the 0.14.0 wheel, 2026-11-17.** `envs/dataprof014` holds 0.14.0, and
scenario A uses its new rules: `unique_columns` for R2 (AndreaBozzo/dataprof#904),
an exact `max_null_count` for R1, and `forbid_findings=["locale_numbers"]` for R7.
dataprof now catches D1, D2, D5 and D7 in scenario A, still with no false
positives; scenarios B and C give the verdicts recorded below. The other tools
were not rerun.

**Recheck on the 0.13.1 wheel, 2026-10-28.** `envs/dataprof013` now holds 0.13.1; all nine
dataprof cells give the verdicts and failed checks recorded below. The other tools were not rerun.

**Recheck on the 0.13.0 wheel, 2026-10-26.** `run.py` now runs dataprof from
`envs/dataprof013` (Python 3.12, PyPI wheel, 25 MB) instead of the dev build.
All nine dataprof cells give the same verdicts and failed checks as below.
Issue 1 at the end is fixed in 0.13.0 (AndreaBozzo/dataprof#1065): the reordered file now scores
key uniqueness 100. The other tools were not rerun.
