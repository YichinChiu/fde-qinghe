import json, sys, time, collections
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.w06.runtime import SecureMemberService
s = SecureMemberService(Path(sys.argv[1]) / 'member-binding.json')
impl = s.implementation
found = collections.defaultdict(list); t=time.time()
for i, (m, a) in enumerate(impl.members.items()):
    if i > 6000: break
    r, _ = s.call_as('hq-ops-01', 'get_member', {'member_id': m, 'channel': 'sms'})
    p = r.get('policy', {})
    for k in ('restriction_evidence', 'confirmed_exclusions', 'pending_verifications'):
        if p.get(k): found[k].append((m, a['registered_stores'], p[k]))
    if r.get('status') != 'ok': found['status_'+str(r.get('status'))].append((m, a['registered_stores'], None))
print('time', time.time()-t)
for k, v in found.items():
    print(k, len(v)); 
    for x in v[:3]: print('  ', json.dumps(x, ensure_ascii=False)[:900])
json.dump({k: [x[0] for x in v] for k, v in found.items()}, open('work/survey2.json', 'w'), indent=1)
