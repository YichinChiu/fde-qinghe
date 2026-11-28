import json
MAIN = {"reference_date": "2026-09-01", "start": "2025-09-01", "end": "2026-09-01", "dormant_days": 60,
        "metric_filters": [{"metric": "net_sales_cents", "op": "gte", "value": 300000}], "page": {"offset": 0, "limit": 1000}}
R = {
 "company_any": {"name": "member_cohort", "args": {**MAIN, "store_id": None, "channel": None}},
 "company_sms": {"name": "member_cohort", "args": {**MAIN, "store_id": None, "channel": "sms"}},
 "company_tel": {"name": "member_cohort", "args": {**MAIN, "store_id": None, "channel": "telephone"}},
 "store1203_sms": {"name": "member_cohort", "args": {**MAIN, "store_id": "1203", "channel": "sms"}},
 "store9895_any": {"name": "member_cohort", "args": {**MAIN, "store_id": "9895", "channel": None}},
 "company_2000_90": {"name": "member_cohort", "args": {**MAIN, "dormant_days": 90, "metric_filters": [{"metric": "net_sales_cents", "op": "gte", "value": 200000}], "store_id": None, "channel": "sms"}},
}
for k, v in R.items(): json.dump(v, open(f'{k}.json', 'w', encoding='utf-8'), ensure_ascii=False)
