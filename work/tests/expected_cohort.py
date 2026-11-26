"""独立预期：不调用 member_cohort，直接用准备目录的清洗订单、来源映射和公开原始记录重算主条件名单。
用法：python work/tests/expected_cohort.py work/prepared-2 data/w05-v2
口径（需求说明第四节）：窗口 [2025-09-01,2026-09-01)；净消费=paid 订单实付-退款，取消不计；
有效购买=paid 且实付>退款；沉睡=距 2026-09-01 最近有效购买>=60 天；门店=来源账户注册门店（CRM reg_shop）。
限制与排除直接读公开原始记录（勿扰名单+补充确认、CRM tag、回访名单、运营核验），不读 policies.jsonl。"""
import sys,csv,json,re,unicodedata,collections as C
from datetime import date
sys.stdout.reconfigure(encoding='utf-8')
prep,raw=sys.argv[1],sys.argv[2]
def rd(p):
    with open(p,encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
norm=lambda x:unicodedata.normalize('NFKC',x).strip().upper()
mapping=json.load(open(prep+'/state/mapping.json',encoding='utf-8'))
verified={r['source_id']:r['member_id'] for r in mapping if r['member_id']}
members=C.defaultdict(set)
for s,mid in verified.items(): members[mid].add(s)
crm={'CRM:'+r['hy_id']:r for r in rd(raw+'/crm_member_export.csv')}
reg=C.defaultdict(set)
for mid,ss in members.items():
    for s in ss:
        if s in crm: reg[mid].add(norm(crm[s]['reg_shop']))
ref=date(2026,9,1); start=date(2025,9,1)
net=C.Counter(); last={}
for o in rd(prep+'/cleaned/orders.csv'):
    mid=o['member_id']
    if mid not in members or o['status']!='paid': continue
    d=date.fromisoformat(o['ordered_at'][:10]); paid,ref_c=int(o['paid_cents']),int(o['refund_cents'])
    if start<=d<ref: net[mid]+=paid-ref_c
    if paid>ref_c and d<ref and (mid not in last or d>last[mid]): last[mid]=d
hits_all=sorted(m for m in members if net[m]>=300000 and m in last and (ref-last[m]).days>=60)
# 独立读取限制
sms_block=C.defaultdict(set); unknown=C.defaultdict(set)
dnd=rd(raw+'/小林工作账_勿扰名单.csv'); conf={int(c['original_row']):c for c in rd(raw+'/contact_scope_confirmation.csv')}
for n,r in enumerate(dnd,1):
    c=conf.get(n); sid='CRM:'+r['会员号']
    if c and c['status']=='current' and c['channel_scope'] in ('all','sms'): sms_block[sid].add('dnd-%d'%n)
    elif not c or c['status']!='current' or c['channel_scope']=='unknown': unknown[sid].add('dnd-%d'%n)
for s,r in crm.items():
    if '勿发短信' in r['tag'] or '不再联系' in r['tag']: sms_block[s].add('tag')
for n,r in enumerate(rd(raw+'/小林工作账_回访名单.csv'),1):
    if '要求不再联系' in r['回访结果']: sms_block['CRM:'+r['会员号']].add('cb-%d'%n)
emp=set();abn=set()
for r in rd(raw+'/operational_verification.csv'):
    if r['status']=='current' and r['conclusion']=='confirmed': (emp if r['kind']=='employee' else abn).add(r['source_id'])
out={}
for store in sys.argv[3:] or ['1203','1004']:
    hits=[m for m in hits_all if store in reg[m]]
    excl=[m for m in hits if members[m]&emp or members[m]<=abn]
    rest=[m for m in hits if m not in excl]
    blocked=[m for m in rest if any(sms_block[s] for s in members[m])]
    unk=[m for m in rest if m not in blocked and any(unknown[s] for s in members[m])]
    elig=sorted(m for m in rest if m not in blocked and m not in unk)
    out[store]={'condition_hits':len(hits),'excluded':len(excl),'blocked_sms':len(blocked),'unknown_sms':len(unk),'eligible_sms':len(elig),'eligible_ids':elig,'hit_ids':sorted(hits)}
# E 组：全公司三种购买间隔
base=[m for m in members if net[m]>=300000]
dormant=sorted(m for m in base if m in last and (ref-last[m]).days>=60)
active=sorted(m for m in base if m in last and (ref-last[m]).days<60)
out['company']={'net_ge_3000':len(base),'dormant60':len(dormant),'active_lt60':len(active),'no_recency':len(base),'overlap':len(set(dormant)&set(active)),'union_eq_all':sorted(set(dormant)|set(active))==sorted(base)}
print(json.dumps({k:{kk:vv for kk,vv in v.items() if not kk.endswith('_ids')} for k,v in out.items()},ensure_ascii=False,indent=1))
json.dump(out,open(sys.argv[1]+'/../expected_cohort_'+sys.argv[1].rstrip('/').split('/')[-1]+'.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
