import json, sys, collections
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.w06.runtime import SecureMemberService
s = SecureMemberService(Path(sys.argv[1]) / 'member-binding.json')
t1 = json.load(open('work/tasks-01/T1_hq_main_company.json', encoding='utf-8'))
mids = set(t1['member_ids']) | set(t1.get('unknown_members', [])) | set(t1.get('blocked_members', []))
print('cohort keys', {k: type(v).__name__ for k, v in t1.items()})
print('members sample', json.dumps(t1['members'][:1], ensure_ascii=False)[:1500])
print('unknown', t1['unknown_members'][:5], 'blocked', t1['blocked_members'][:5], 'unresolved', json.dumps(t1['unresolved_sources'][:2], ensure_ascii=False)[:600])
impl = s.implementation
unk = [m for m, a in impl.members.items() if not a['registered_stores']]
print('registration unknown members', len(unk), unk[:3], 'total', len(impl.members))
mids |= set(unk[:30])
keys = collections.Counter(); fields = collections.Counter(); conf = collections.Counter(); restr = []; tags = collections.Counter(); knowledge=None
path_keys = collections.defaultdict(set)
def walk(v, p=()):
    if isinstance(v, dict):
        for k, x in v.items(): keys[k] += 1; path_keys[k].add('/'.join(p[-2:])); walk(x, p + (k,))
    elif isinstance(v, list):
        for x in v: walk(x, p)
for m in sorted(mids):
    for tool in ('get_member', 'member_relations'):
        r, _ = s.call_as('hq-ops-01', tool, {'member_id': m, 'channel': 'sms'} if tool == 'get_member' else {'member_id': m})
        walk(r)
        if tool == 'get_member':
            for src in r.get('attributes', {}).get('sources', []): fields[src['field']] += 1
            for c in r.get('attributes', {}).get('conflicts', []): conf[c['field']] += 1
            if r.get('policy', {}).get('restriction_evidence'): restr.append(r['policy']['restriction_evidence'])
        else:
            for a in r.get('accounts', []): 
                for t in str(a['raw'].get('tag', '')).split(';'): tags[t] += 1
print('source fields', fields); print('conflict fields', conf)
print('restriction examples', json.dumps(restr[:3], ensure_ascii=False)[:2500])
print('tags', tags.most_common(40))
print('keys', sorted(keys))
