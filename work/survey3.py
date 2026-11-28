import json, sys
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.w06.runtime import SecureMemberService
s = SecureMemberService(Path(sys.argv[1]) / 'member-binding.json'); impl = s.implementation
m = next(iter(impl.cards)); print('card member', m, impl.members[m]['registered_stores'])
r, _ = s.call_as('hq-ops-01', 'member_relations', {'member_id': m}); print(json.dumps(r['cards'][:2], ensure_ascii=False))
# policies with restriction evidence / pending
rs = [(k, p) for k, p in impl.policies.items() if p.get('restriction_evidence')]
pv = [(k, p) for k, p in impl.policies.items() if p.get('pending_verifications') or p.get('confirmed_exclusions')]
print('restricted', len(rs), 'verif', len(pv))
for k, p in rs[:4]: print(k, impl.members[k]['registered_stores'], json.dumps(p['restriction_evidence'], ensure_ascii=False)[:700])
for k, p in pv[:3]: print(k, impl.members[k]['registered_stores'], json.dumps(p.get('pending_verifications') or p.get('confirmed_exclusions'), ensure_ascii=False)[:700])
import collections
c = collections.Counter(e['source_file'] for k, p in rs for e in p['restriction_evidence']); print(c)
json.dump({'restricted': [k for k, _ in rs], 'verif': [k for k, _ in pv], 'card': list(impl.cards)[:50]}, open('work/survey3.json', 'w'))
