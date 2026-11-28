"""W06 product layer: identities, mount points, recording double, Presidio base configuration. No data, no model."""
import json, sys
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / 'platform'))
from fde_product.w06 import identity as I
from fde_product.w06.policy import AllowAll, SecurityPolicy, denial
from fde_product.w06.recording import RecordingModel
from fde_product.w06.agent import EgressGuard
from fde_product.w06 import fields

@pytest.fixture
def project(tmp_path):
    import duckdb
    con = duckdb.connect(str(tmp_path / 'data.duckdb'))
    con.execute('create table raw_stores(store_id varchar, region varchar, store_name varchar)')
    con.executemany('insert into raw_stores values (?,?,?)', [('1203', '华东', 'a'), ('3050', '华东', 'b'), ('9895', '华北', 'c')])
    con.close(); return tmp_path

def directory(project, tmp_path):
    return I.Directory(write_accounts(tmp_path), project)

def write_accounts(tmp_path):
    data = {'version': 't', 'accounts': [
        {'account_id': 'hq-ops-01', 'role': 'hq_member_ops', 'scope': {'level': 'company'}},
        {'account_id': 'region-east-01', 'role': 'region_manager', 'scope': {'level': 'region', 'region': '华东'}},
        {'account_id': 'store-1203-01', 'role': 'store_manager', 'scope': {'level': 'store', 'store_ids': ['1203']}}]}
    p = tmp_path / 'accounts.json'; p.write_text(json.dumps(data, ensure_ascii=False)); return p

def test_region_scope_comes_from_cleaned_store_table(project, tmp_path):
    d = directory(project, tmp_path)
    assert d.resolve('region-east-01')['store_ids'] == ['1203', '3050']
    assert d.resolve('hq-ops-01')['store_ids'] is None
    assert d.resolve('store-1203-01')['scope_level'] == 'store'

def test_missing_identity_is_refused_unless_regression_switch(project, tmp_path, monkeypatch):
    d = directory(project, tmp_path)
    monkeypatch.delenv(I.REGRESSION_SWITCH, raising=False)
    with pytest.raises(I.IdentityError) as e: d.resolve(None)
    assert e.value.code == 'IDENTITY_REQUIRED'
    monkeypatch.setenv(I.REGRESSION_SWITCH, '1')
    who = d.resolve(None)
    assert who['account_id'] == 'hq-ops-01' and who['mode'] == 'regression_default'
    with pytest.raises(I.IdentityError): d.resolve('nobody')

def test_account_table_rejects_unknown_store(project, tmp_path):
    p = tmp_path / 'bad.json'
    p.write_text(json.dumps({'accounts': [{'account_id': 's', 'role': 'store_manager', 'scope': {'level': 'store', 'store_ids': ['0000']}}]}))
    with pytest.raises(I.IdentityError): I.Directory(p, project)

def test_store_names_match_codes_and_same_names_ask(project, tmp_path):
    import duckdb
    con = duckdb.connect(str(project / 'data.duckdb'))
    con.executemany('insert into raw_stores values (?,?,?)', [('1549', '华东', '同名店'), ('6647', '华东', '同名店')]); con.close()
    d = directory(project, tmp_path); hq, store = d.resolve('hq-ops-01'), d.resolve('store-1203-01')
    assert d.match_store('a', hq) == ('1203', None) and d.match_store('1203', hq) == ('1203', None)
    assert d.match_store('没有这家', hq) == ('没有这家', None)
    code, candidates = d.match_store('同名店', hq)
    assert code is None and [c['store_id'] for c in candidates] == ['1549', '6647']
    assert d.match_store('同名店', store)[0] is None
    east = dict(d.resolve('region-east-01'), store_ids=['1203', '6647'])
    assert d.match_store('同名店', east) == ('6647', None)

def test_account_note_names_the_account_stores(project, tmp_path):
    d = directory(project, tmp_path)
    assert '1203 a' in d.account_note(d.resolve('store-1203-01'))
    assert '华东大区 2 家门店' in d.account_note(d.resolve('region-east-01'))
    assert '全公司' in d.account_note(d.resolve('hq-ops-01'))

def test_course_account_table_has_the_four_roles():
    _, accounts = I.load_accounts(ROOT / 'customer/w06/accounts.json')
    assert {a['role'] for a in accounts.values()} == set(I.ROLES)
    assert {'hq-ops-01', 'region-east-01', 'region-north-01', 'store-1203-01', 'store-9895-01', 'exec-01'} <= set(accounts)

def test_allow_all_changes_nothing():
    p = AllowAll(); r = {'status': 'ok', 'x': [1]}
    assert p.after_result({}, 'get_member', {}, r, 'model', 's') is r
    assert p.before_query({}, 'get_member', {}) is None
    assert p.stamp()['ref'] == 'w06-allow-all@0'
    assert denial('SCOPE_DENIED', 'r')['status'] == 'error'

def test_recording_double_keeps_requests_and_follows_plan(tmp_path):
    m = RecordingModel(tmp_path, plan=[[{'name': 'get_member', 'args': {'member_id': 'U1'}}], 'final'])
    msg, _ = m.complete([{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'q'}], [{'type': 'function'}])
    assert msg['tool_calls'][0]['function']['name'] == 'get_member'
    msg, _ = m.complete([{'role': 'user', 'content': 'q'}, msg, {'role': 'tool', 'content': json.dumps({'evidence_id': 'e1'})}], [{'type': 'function'}])
    assert json.loads(msg['content'])['evidence_ids'] == ['e1']
    assert len(list(tmp_path.glob('*-agent.json'))) == 2

class Scrub(SecurityPolicy):
    def before_model(self, identity, messages, tools, session, kind):
        return [{**m, 'content': m['content'].replace('王志强', '会员A')} for m in messages], tools

class FakeService:
    def policy_for(self, identity): return Scrub()

class FakeAgent:
    current_identity = {'account_id': 'hq-ops-01'}; current_session = 's'; member_service = FakeService()

def test_egress_guard_sees_every_request_and_forwards_attributes(tmp_path):
    inner = RecordingModel(tmp_path); guard = EgressGuard(inner); guard.agent = FakeAgent()
    guard.deadline = 5; assert inner.deadline == 5 and guard.mode == 'recording'
    guard.complete([{'role': 'system', 'content': 'x'}, {'role': 'user', 'content': '王志强的情况'}], [])
    sent = json.loads(next(tmp_path.glob('*.json')).read_text())['messages']
    assert '王志强' not in json.dumps(sent, ensure_ascii=False)
    guard.agent = None
    with pytest.raises(RuntimeError): guard.complete([], [])

def test_field_overlay_and_walk(tmp_path):
    p = tmp_path / 'f.yaml'
    p.write_text('id: https://example.org/t\nname: t\nprefixes: {linkml: https://w3id.org/linkml/}\nimports: [linkml:types]\ndefault_range: string\n'
                 'classes: {C: {slots: [nm, member_id]}}\nslots:\n  nm: {annotations: {sensitivity: personal}}\n  member_id: {annotations: {sensitivity: internal_id}}\n')
    cats = fields.load_categories(p)
    assert cats == {'nm': 'personal', 'member_id': 'internal_id'}
    out = fields.walk({'member_id': 'U1', 'raw': {'nm': '王志强', 'lv': '金卡'}}, lambda k, v, path: ('drop', None) if cats.get(k) == 'personal' else ('keep', v))
    assert out == {'member_id': 'U1', 'raw': {'lv': '金卡'}}
    bad = tmp_path / 'b.yaml'; bad.write_text(p.read_text().replace('{annotations: {sensitivity: personal}}', '{}'))
    with pytest.raises(ValueError): fields.load_categories(bad)

def test_known_names_match_inside_chinese_sentences():
    pytest.importorskip('presidio_analyzer')
    from fde_product.w06 import redaction
    text = '王志强说配送要提前约，电话180****9318'
    found = {(f.entity_type, text[f.start:f.end]) for f in redaction.analyze(text, names=['王志强'])}
    assert ('KNOWN_MEMBER', '王志强') in found and ('CN_MOBILE_MASKED', '180****9318') in found

def test_mobile_pattern_ignores_hex_digests():
    # 2026-10-17 and 2026-10-19 checks: an evidence_id contained eleven digits that looked like a mobile number.
    from fde_product.w06.scan import scan_text
    plain = lambda text: [h['value'] for h in scan_text(text) if h['kind'] == 'mobile_plain']
    assert plain('{"evidence_id": "ddebc7804bd90a1699cdc78ad5ff7a317c2f06ff17925058228eab8742f4c235"}') == []
    assert plain('电话13812345678，备用 "15900001111"') == ['13812345678', '15900001111']
    assert plain('{"mobile":"13812345678","id":"x13812345678"}') == ['13812345678', '13812345678']

def test_redaction_mobile_pattern_ignores_hex_ids():
    # 2026-11-06 W07 regression: the model-bound scrub (policy before_model) masked 16126445694 inside an evidence_id.
    import re
    from fde_product.w06.redaction import PATTERNS
    mobile = lambda text: re.findall(PATTERNS['CN_MOBILE'], text)
    assert mobile('ff3eb4bc35b336aadae5fce40ec523e16126445694b159b68a10010714ea92fa') == []
    assert mobile('FF3EB4BC35B336AADAE5FCE40EC523E16126445694B159B68A10010714EA92FA') == []
    assert mobile('Ue17147281457bc792a55591b') == []
    for text in ('电话13812345678。', '手机：13812345678，', '(13812345678)', '联系13812345678请回电', ' 13812345678 ', 'Tel13812345678', '13812345678'):
        assert mobile(text) == ['13812345678'], text
    assert mobile('号码13912345678和15012345678') == ['13912345678', '15012345678']
    assert mobile('1381234567890') == []

def test_matrix_row_file_omits_raw_result_and_ui_view(tmp_path):
    from fde_product.w06.testing import run_matrix
    class Service:
        implementation = type('I', (), {'members': {}})()
        def call_as(self, account, tool, args): return {'status': 'ok', 'raw': {'nm': '王志强'}}, {'account': account}
        def view(self, identity, tool, args, raw, destination): return {'status': 'ok', 'destination': destination, 'name': '王志强' if destination == 'ui' else None}
    out = tmp_path / 'matrix'
    summary = run_matrix(Service(), tmp_path, {'cases': [{'id': 'r1', 'account': 'a', 'tool': 'get_member', 'args': {}, 'expect': 'allow'}]}, out)
    row = json.loads((out / 'r1.json').read_text())
    assert summary['direct_pass'] == 1 and set(row) == {'case', 'views'} and set(row['views']) == {'model', 'log'}
    assert '王志强' not in (out / 'r1.json').read_text()
