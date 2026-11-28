"""Who is asking: accounts come from the customer's account table, never from a request body or the model.

An identity is a plain dict so that it can live in graph state and checkpoints. Store sets for a region are read
from the W04 cleaned store table (raw_stores.region, codes already trimmed); reading the raw CSV instead loses
stores whose codes carry spaces.
"""
import json, os
from pathlib import Path

ROLES = ('hq_member_ops', 'region_manager', 'store_manager', 'executive')
LEVELS = ('company', 'region', 'store')
DEFAULT_ACCOUNT = 'hq-ops-01'
# Regression switch: only when set to 1 may a call without an account run as hq-ops-01 under the allow-all policy.
REGRESSION_SWITCH = 'FDE_W06_REGRESSION_DEFAULT_IDENTITY'

class IdentityError(ValueError):
    def __init__(self, code): super().__init__(code); self.code = code

def regression_mode(): return os.environ.get(REGRESSION_SWITCH) == '1'

def load_accounts(path):
    data = json.loads(Path(path).read_text())
    accounts = {}
    for a in data['accounts']:
        scope = a['scope']
        if a['role'] not in ROLES or scope.get('level') not in LEVELS: raise IdentityError('ACCOUNT_TABLE_INVALID')
        if scope['level'] == 'region' and not scope.get('region'): raise IdentityError('ACCOUNT_TABLE_INVALID')
        if scope['level'] == 'store' and not scope.get('store_ids'): raise IdentityError('ACCOUNT_TABLE_INVALID')
        if a['account_id'] in accounts: raise IdentityError('ACCOUNT_TABLE_INVALID')
        accounts[a['account_id']] = a
    return data.get('version'), accounts

def store_rows(project):
    """(store_id, region, store_name) from the W04 cleaned store table; store_name may be empty."""
    import duckdb
    con = duckdb.connect(str(Path(project) / 'data.duckdb'), read_only=True)
    try: return con.execute('select store_id, region, store_name from raw_stores').fetchall()
    finally: con.close()

def stores_by_region(project, rows=None):
    regions = {}
    for store, region, *_ in (rows if rows is not None else store_rows(project)): regions.setdefault(region, set()).add(store)
    return {k: sorted(v) for k, v in regions.items()}

class Directory:
    """Account table plus the store sets it implies; resolve() is the only way to obtain an identity."""
    def __init__(self, accounts_path, project):
        self.path = Path(accounts_path); self.version, self.accounts = load_accounts(self.path)
        rows = store_rows(project)
        self.regions = stores_by_region(project, rows); self.known_stores = {s for v in self.regions.values() for s in v}
        # Store names for the model: the account note names the account's stores, and a store name the user typed is
        # matched to its code. Names are not unique (W04: same-name stores, meaning not confirmed by the customer).
        self.store_names = {s: (n or '').strip() for s, _, n in rows}; self.store_region = {s: r for s, r, _ in rows}
        self.stores_named = {}
        for s, n in self.store_names.items():
            if n: self.stores_named.setdefault(n, []).append(s)
        for a in self.accounts.values():
            s = a['scope']
            if s['level'] == 'region' and s['region'] not in self.regions: raise IdentityError('ACCOUNT_REGION_UNKNOWN')
            if s['level'] == 'store' and set(s['store_ids']) - self.known_stores: raise IdentityError('ACCOUNT_STORE_UNKNOWN')

    def resolve(self, account_id):
        """account_id None: allowed only under the regression switch, as hq-ops-01 with the allow-all policy."""
        mode = 'account'
        if account_id is None:
            if not regression_mode(): raise IdentityError('IDENTITY_REQUIRED')
            account_id, mode = DEFAULT_ACCOUNT, 'regression_default'
        if not isinstance(account_id, str) or account_id not in self.accounts: raise IdentityError('ACCOUNT_UNKNOWN')
        a = self.accounts[account_id]; s = a['scope']
        stores = None if s['level'] == 'company' else self.regions[s['region']] if s['level'] == 'region' else sorted(s['store_ids'])
        return {'account_id': account_id, 'role': a['role'], 'role_name': a.get('role_name'), 'scope_level': s['level'],
                'region': s.get('region'), 'store_ids': stores, 'accounts_version': self.version, 'mode': mode}

    def match_store(self, value, identity):
        """A store_id value as the model filled it. Returns (code, None) when it is a known code or names exactly one store
        (or exactly one of the same-name stores inside the account's scope); (None, candidates) when the name is shared by
        several stores; (value, None) unchanged when it is neither, so the usual STORE_NOT_FOUND applies."""
        if not isinstance(value, str) or value in self.known_stores: return value, None
        found = sorted(self.stores_named.get(value.strip(), []))
        if len(found) == 1: return found[0], None
        if not found: return value, None
        scope = identity.get('store_ids') if isinstance(identity, dict) else None
        inside = [s for s in found if scope is None or s in scope]
        if scope is not None and len(inside) == 1: return inside[0], None
        return None, [{'store_id': s, 'store_name': self.store_names[s], 'region': self.store_region.get(s)} for s in (inside or found)]

    def account_note(self, identity):
        """One line for the system message of every model request: who is asking and which stores the account covers."""
        who = identity.get('role_name') or identity.get('role'); stores = identity.get('store_ids')
        rule = '会员圈选的门店参数填门店编号；用户只说店名时可以照填店名，程序会换成编号，同名门店会请用户指定。'
        if stores is None: return f'【当前账号】{who}，范围是全公司。' + rule
        if identity.get('scope_level') == 'region':
            return f"【当前账号】{who}，管辖{identity.get('region')}大区 {len(stores)} 家门店；不填门店即按本账号范围查询。" + rule
        named = '、'.join(f"{s} {self.store_names.get(s) or ''}".strip() for s in stores)
        return f'【当前账号】{who}，管辖门店：{named}；用户说「本店」时不填门店即按本账号范围查询。' + rule

    def public(self):
        """Account list for a local login page: ids, role names and scope labels only."""
        return [{'account_id': k, 'role_name': a.get('role_name', a['role']), 'scope': a['scope'].get('region') or ','.join(a['scope'].get('store_ids', [])) or '全公司'} for k, a in self.accounts.items()]
