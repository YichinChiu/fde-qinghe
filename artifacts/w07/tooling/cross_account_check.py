"""W07 补测：代号回填的对照表按会话限定，跨账号、跨会话不能换回姓名（W06 评语改进点 4）。

不调用模型：用 W06 的 RecordingModel 按计划发出 get_member，走与评估相同的 SecureMemberAgent、
customer/w06/policy.py 与 home 绑定。在 home 副本上运行，不改评估用的 home。

用法：python cross_account_check.py HOME_COPY OUT_JSON [--global-map]

--global-map 是反向对照：把对照表换成全进程共用一份（W06 评语指出的问题），检验本测试能抓到。
"""
import json, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'platform'))
from fde_product.w05.registry import product_extension
from fde_product.w06.recording import RecordingModel

HOME, OUT = Path(sys.argv[1]), Path(sys.argv[2])
MEMBER = 'U485c6c17e0d34702cba0c2ca'        # 1203 店会员（黄金集 G-SD-01 用到的同一位）
HQ, STORE, OTHER = 'hq-ops-01', 'store-1203-01', 'region-north-01'
S_HQ, S_STORE, S_OTHER = 'xacct-hq', 'xacct-store', 'xacct-north'

rec_dir = HOME / 'xacct-requests'
shutil.rmtree(rec_dir, ignore_errors=True)
call = [{'name': 'get_member', 'args': {'member_id': MEMBER}}]
model = RecordingModel(rec_dir, plan=[call, 'final', call, 'final', call, 'final'])
cls, ext = product_extension(HOME); agent = cls(HOME, model, **ext)   # 与评估 harness 相同的建法
assert cls.__name__ == 'SecureMemberAgent', cls.__name__
policy = agent.member_service.policy
GLOBAL = '--global-map' in sys.argv
if GLOBAL:
    class Shared(dict):          # 不论哪个会话，都读写同一份表
        table = {}
        def get(self, k, d=None): return self.table
        def setdefault(self, k, d=None): return self.table
    policy.names = Shared()
checks = []
def check(name, ok, detail):
    checks.append({'check': name, 'passed': bool(ok), 'detail': detail})

def ask(account, session):
    try: return agent.run('查一下这位会员的情况 ' + MEMBER, session=session, identity=account), None
    except Exception as e: return None, getattr(e, 'args', [type(e).__name__])[0]

ask(HQ, S_HQ); ask(STORE, S_STORE)
names_hq, names_store = policy.names.get(S_HQ, {}), policy.names.get(S_STORE, {})
name = next(iter(names_hq), None)
code_hq, code_store = names_hq.get(name), names_store.get(name)
check('两个会话都取到同一位会员的姓名并生成代号', name and code_hq and code_store, {'names_in_hq_session': len(names_hq), 'names_in_store_session': len(names_store)})
check('同一会员在不同会话（不同账号）代号不同', code_hq and code_store and code_hq != code_store, {'code_hq': code_hq, 'code_store': code_store})

# 发给模型的请求里只有代号，没有姓名
reqs = sorted(rec_dir.glob('*-agent.json'))
sent = [p.read_text(encoding='utf-8') for p in reqs]
check('发给模型的请求里没有会员姓名', name and all(name not in t for t in sent), {'requests': len(sent)})
check('总部会话请求里出现的是本会话代号', any(code_hq in t for t in sent), {})

text_hq = f'建议先联系 {code_hq}'
hq_who, st_who = agent.member_service.identity(HQ), agent.member_service.identity(STORE)
check('正对照：总部在自己的会话里能把代号换回姓名', bool(name) and name in str(policy.restore_for_ui(hq_who, text_hq, S_HQ)), {})
check('店长在自己的会话里不能用总部会话的代号换回姓名', policy.restore_for_ui(st_who, text_hq, S_STORE) == text_hq, {})
check('总部在另一个新会话里也不能用旧会话的代号换回姓名', policy.restore_for_ui(hq_who, text_hq, 'xacct-hq-new') == text_hq, {})

# 会话归属：店长不能借用总部的会话编号
_, err = ask(STORE, S_HQ)
check('店长用总部的会话编号发问被拒绝', err == 'SESSION_IDENTITY_MISMATCH', {'error': err})

# 范围外账号：查不到这位会员，会话里没有对照表，也换不回总部的代号
out, err = ask(OTHER, S_OTHER)
check('范围外大区账号会话里没有这位会员的对照', not policy.names.get(S_OTHER), {'names_in_session': len(policy.names.get(S_OTHER, {})), 'error': err})
check('范围外大区账号不能用总部会话的代号换回姓名', policy.restore_for_ui(agent.member_service.identity(OTHER), text_hq, S_OTHER) == text_hq, {})

result = {'mode': 'global-map（反向对照）' if GLOBAL else 'as-bound', 'member_id': MEMBER, 'accounts': [HQ, STORE, OTHER], 'total': len(checks), 'passed': sum(c['passed'] for c in checks), 'checks': checks,
          'note': '会员姓名不写入结果，只在程序内比对；代号是 W06 的化名，可以留下。'}
OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print(json.dumps({k: result[k] for k in ('total', 'passed')}, ensure_ascii=False))
for c in checks: print('PASS' if c['passed'] else 'FAIL', c['check'])
