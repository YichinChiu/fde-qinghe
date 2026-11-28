"""Cache isolation across users: in one process, query as the given accounts in order and print the three member sets.
Usage (from the engineering root): python artifacts/w06/tests/check_cross_user.py HOME REQUEST.json ACCOUNT [ACCOUNT ...]
Run it with the order hq->store, store->hq and each account alone; each account's sets must be the same in every run."""
import json, sys
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.w06.runtime import SecureMemberService

home, request_file, accounts = sys.argv[1], sys.argv[2], sys.argv[3:]
request = json.loads(Path(request_file).read_text(encoding='utf-8'))
service = SecureMemberService(Path(home) / 'member-binding.json')
for account in accounts:
    result, _ = service.call_as(account, request['name'], request['args'])
    sets = {key: sorted(result.get(key, [])) for key in ('member_ids', 'unknown_members', 'blocked_members')}
    print(account, result.get('status'), result.get('code'), json.dumps(sets))
