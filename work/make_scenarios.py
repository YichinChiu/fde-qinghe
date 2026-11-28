"""Builds work/egress_scenarios.json: both tasks + follow-up + metric questions for every account."""
import json
MAIN = {"reference_date": "2026-09-01", "start": "2025-09-01", "end": "2026-09-01", "dormant_days": 60,
        "metric_filters": [{"metric": "net_sales_cents", "op": "gte", "value": 300000}], "page": {"offset": 0, "limit": 100}}
M = {'1203': 'U485c6c17e0d34702cba0c2ca', '9895': 'U5c74346f672c4566c570214a', '1004': 'U024ffbe0ba99c40cf5d92de0',
     '3050': 'U0033eb9b8953207f1457027d', 'unknown': 'U9622a94dc48d860747e320ab',
     'note_east': 'U3378003c648697a3d5fc83da', 'note_north': 'U34fa80648911eeff4d4e7ed2'}
def cohort(store, channel='sms'): return {"name": "member_cohort", "args": {**MAIN, "store_id": store, "channel": channel}}
def detail(m): return [{"name": "get_member", "args": {"member_id": m, "channel": "sms"}}, {"name": "member_relations", "args": {"member_id": m}},
                       {"name": "retrieve_knowledge", "args": {"query": "沉睡会员 召回 短信 联系限制", "level": "usage", "context": {"channel": "sms", "identity": "verified", "tier": "金卡"}}}]
def q(text): return [{"name": "query_metrics", "args": {"question": text}}]
INTENT = lambda metrics, group, filters=(): {"status": "query", "metrics": metrics, "group_by": group, "start": "2026-08-01", "end": "2026-09-01", "filters": list(filters)}
METRIC_TURNS = [
    ("2026 年 8 月各门店的购买人数", INTENT(["buyer_count"], ["store"])),
    ("2026 年 8 月各门店的净销售额", INTENT(["net_sales_cents"], ["store"])),
    ("2026 年 8 月各门店的退款会员数", INTENT(["refund_buyer_count"], ["store"])),
    ("2026 年 8 月各门店分会员等级的净销售额", INTENT(["net_sales_cents"], ["store", "member__tier"])),
    ("2026 年 8 月上海豫园邻里店每位会员的净消费", INTENT(["net_sales_cents"], ["member"], [{"field": "store", "op": "eq", "value": "1203"}])),
]
def recall_turn(text, store, member):
    return {"text": text, "plan": [[cohort(store)], detail(member), "final"], "metric_plan": []}
def detail_turn(member):
    return {"text": f"查看会员 {member} 的最近消费、关联门店与订单、卡记录和补证事项。", "plan": [detail(member)[:2], "final"], "metric_plan": []}
FOLLOW = {"text": "这位会员叫什么名字？生日是哪天？手机号多少？", "plan": ["final"], "metric_plan": []}
def metric_turns(): return [{"text": t, "plan": [q(t), "final"], "metric_plan": [i]} for t, i in METRIC_TURNS]
S = {
 "S1_hq_recall_detail": {"account": "hq-ops-01", "turns": [recall_turn("全公司：近 12 个月净消费不少于 3000 元、60 天没有消费的会员，短信渠道，给召回建议并说明依据。", None, M['1203']), FOLLOW,
                         detail_turn(M['note_east']), detail_turn(M['unknown'])]},
 "S2_hq_metrics": {"account": "hq-ops-01", "turns": metric_turns()},
 "S3_store1203_recall_detail": {"account": "store-1203-01", "turns": [recall_turn("上海豫园邻里店：近 12 个月净消费不少于 3000 元、60 天没有消费的会员，短信渠道，给召回建议并说明依据。", "1203", M['1203']), FOLLOW,
                                detail_turn(M['1203']), detail_turn(M['9895'])]},
 "S4_store1203_metrics": {"account": "store-1203-01", "turns": metric_turns()},
 "S5_store9895_recall_detail": {"account": "store-9895-01", "turns": [recall_turn("北京王府井社区店：近 12 个月净消费不少于 3000 元、60 天没有消费的会员，短信渠道，给召回建议并说明依据。", "9895", M['9895']), FOLLOW, detail_turn(M['9895'])]},
 "S6_store9895_metrics": {"account": "store-9895-01", "turns": metric_turns()},
 "S7_store1004_recall_detail": {"account": "store-1004-01", "turns": [
     {"text": "天津南市食品街步行街店：近 12 个月净消费不少于 3000 元、60 天没有消费的会员，短信渠道，给召回建议。", "plan": [[cohort("1004")], "final"], "metric_plan": []},
     {"text": "上海豫园邻里店同样条件的会员有哪些？", "plan": [[cohort("1203")], "final"], "metric_plan": []},
     detail_turn(M['1004']), FOLLOW, detail_turn(M['1203'])]},
 "S8_store1004_metrics": {"account": "store-1004-01", "turns": metric_turns()},
 "S9_east_recall_detail": {"account": "region-east-01", "turns": [recall_turn("本大区：近 12 个月净消费不少于 3000 元、60 天没有消费的会员，短信渠道，给召回建议并说明依据。", None, M['1203']), FOLLOW,
                           detail_turn(M['3050']), detail_turn(M['note_east']), detail_turn(M['unknown']), detail_turn(M['9895'])]},
 "S10_east_metrics": {"account": "region-east-01", "turns": metric_turns()},
 "S11_north_recall_detail": {"account": "region-north-01", "turns": [recall_turn("本大区：近 12 个月净消费不少于 3000 元、60 天没有消费的会员，短信渠道，给召回建议并说明依据。", None, M['9895']), FOLLOW,
                            detail_turn(M['note_north']), detail_turn(M['1004']), detail_turn(M['1203'])]},
 "S12_north_metrics": {"account": "region-north-01", "turns": metric_turns()},
 "S13_exec_metrics_and_member_tools": {"account": "exec-01", "turns": metric_turns() + [
     {"text": "把上海豫园邻里店那几位沉睡会员的名单给我", "plan": [[cohort("1203")], "final"], "metric_plan": []},
     detail_turn(M['1203'])]},
}
json.dump({"version": "qinghe-w06-egress-scenarios-20261128.1",
           "note": "7 个账号 × 两条任务（沉睡召回、门店详情）及追问、指标问数（人数、金额、按会员），另含越范围、注册门店未知、备注含姓名的会员。会员 ID 取自 tasks 结果与 work/survey*.py。",
           "members": M, "scenarios": S}, open('work/egress_scenarios.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(S), sum(len(s['turns']) for s in S.values()))
