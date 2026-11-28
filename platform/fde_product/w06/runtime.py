"""W06 member service: every call carries an identity; the customer policy and customer service are bound by hash.

Without home/security-binding.json the product runs with the course account table, the W05 service and the
allow-all policy: identities and session ownership work, nothing is restricted yet. tools/w06.py bind installs
the customer files from customer/w06 (policy, service, security_policy.yaml, field overlay, Casbin files).
"""
import hashlib, inspect, json
from pathlib import Path
from ..w05.runtime import MemberService, digest
from .identity import Directory, IdentityError
from .policy import AllowAll, RegressionAllowAll, denial, load_policy, load_module

ENGINE = Path(__file__).resolve().parents[3]
BINDING_VERSION = 'w06-security-binding-1'

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read_security_binding(home):
    path = Path(home) / 'security-binding.json'
    if not path.exists(): return None
    b = json.loads(path.read_text())
    if b.get('version') != BINDING_VERSION: raise ValueError('W06_SECURITY_BINDING_INVALID')
    resolve = lambda rel: (path.parent / rel).resolve()
    for rel, h in b['files'].items():
        if not resolve(rel).is_file() or sha(resolve(rel)) != h: raise ValueError('W06_SECURITY_FILES_CHANGED_REBIND_REQUIRED:' + rel)
    return {k: (str(resolve(v)) if isinstance(v, str) and k != 'version' else v) for k, v in b.items()}

class SecureMemberService(MemberService):
    def __init__(self, binding):
        super().__init__(binding)
        home = self.binding_path.parent; bound = read_security_binding(home); self.security_binding = bound
        accounts = bound['accounts'] if bound else ENGINE / 'customer/w06/accounts.json'
        self.directory = Directory(accounts, self.project)
        context = {**self.context, 'home': str(home), 'accounts': str(accounts)}
        if bound:
            context.update({k: bound[k] for k in ('policy_file', 'fields_file', 'customer_dir') if bound.get(k)})
            self.policy = load_policy(bound['policy_module'], context)
            self.implementation = load_module(bound['service_module'], 'w06_service_').create_service(self.context)
            names = {t['function']['name'] for t in self.implementation.schemas()}
            if names != {t['function']['name'] for t in self.tool_schemas}: raise ValueError('MEMBER_TOOL_CONTRACT_REQUIRED')
            self.tool_schemas = self.implementation.schemas(); self.parameters = {t['function']['name']: t['function']['parameters'] for t in self.tool_schemas}
        else:
            self.policy = AllowAll(context)
        self.regression_policy = RegressionAllowAll(context)
        self.identity_aware = 'identity' in inspect.signature(self.implementation.call).parameters

    def identity(self, account_id):
        return self.directory.resolve(account_id)

    def policy_for(self, identity):
        return self.regression_policy if identity and identity.get('mode') == 'regression_default' else self.policy

    def invoke(self, name, args, identity):
        if not isinstance(identity, dict) or 'account_id' not in identity:
            return denial('IDENTITY_REQUIRED', '没有登录身份，不能调用会员工具。')
        if self.security_binding:
            try: read_security_binding(self.binding_path.parent)
            except ValueError as e: return denial('W06_SECURITY_FILES_CHANGED_REBIND_REQUIRED', '安全策略文件已变化，请重新绑定后再用。', detail=str(e))
        policy = self.policy_for(identity)
        stamp = {'security_policy': policy.stamp()['ref'], 'security_policy_sha256': policy.sha256, 'account_id': identity['account_id']}
        result = policy.before_query(identity, name, args)
        if result is None and name == 'member_cohort':
            result = self.ambiguous_store(args, identity)
        if result is None:
            result = self.implementation.call(name, args, identity) if self.identity_aware else self.implementation.call(name, args)
        return {**result, 'versions': {**result.get('versions', {}), **stamp}} if isinstance(result, dict) else result

    def store_args(self, name, args, identity):
        """member_cohort only: a store name the model filled into store_id / store_ids becomes the store code before the
        contract check, the policy and the customer service see it. Same-name stores are left as typed for invoke()."""
        if name != 'member_cohort' or not isinstance(args, dict): return args, {}
        args, resolved = dict(args), {}
        def one(v):
            code, _ = self.directory.match_store(v, identity)
            if code is not None and code != v: resolved[v] = code
            return v if code is None else code
        if 'store_id' in args: args['store_id'] = one(args['store_id'])
        if isinstance(args.get('store_ids'), list): args['store_ids'] = [one(v) for v in args['store_ids']]
        return args, resolved

    def ambiguous_store(self, args, identity):
        values = ([args.get('store_id')] if args.get('store_id') is not None else []) + list(args.get('store_ids') or [])
        for v in values:
            _, candidates = self.directory.match_store(v, identity)
            if candidates:
                return {'status': 'not_found', 'code': 'STORE_NAME_AMBIGUOUS', 'store_name': v, 'store_candidates': candidates, 'member_ids': [],
                        'reason': f'「{v}」对应 {len(candidates)} 个门店编号；同名门店是否同一家店，客户尚未确认。请用户指定门店编号后再查。'}
        return None

    def call(self, name, args, identity=None):
        args, resolved = self.store_args(name, args, identity)
        result = super().call(name, args, identity)
        if resolved and isinstance(result, dict):
            result = {k: v for k, v in result.items() if k != 'evidence_id'}
            result['store_names_resolved'] = [{'store_name': k, 'store_id': v} for k, v in resolved.items()]
            result['evidence_id'] = digest(result)
        # Contract failures are built by the W05 wrapper without invoke(); they carry the same policy stamp.
        if isinstance(identity, dict) and 'account_id' in identity and 'security_policy' not in result.get('versions', {}):
            policy = self.policy_for(identity); result = {k: v for k, v in result.items() if k != 'evidence_id'}
            result['versions'] = {**result.get('versions', {}), 'security_policy': policy.stamp()['ref'], 'security_policy_sha256': policy.sha256, 'account_id': identity['account_id']}
            result['evidence_id'] = digest(result)
        return result

    def call_as(self, account_id, name, args):
        """Direct entry for tools/w05.py service-call and security tests: resolves the account first."""
        try: identity = self.identity(account_id)
        except IdentityError as e: return identity_error(e.code), None
        return self.call(name, args, identity), identity

    def view(self, identity, name, args, result, destination, session=None):
        return self.policy_for(identity).after_result(identity, name, args, result, destination, session)

def identity_error(code):
    return {'status': 'error', 'code': code, 'reason': '没有可用的登录身份。' if code == 'IDENTITY_REQUIRED' else '账号不在客户账号表中。'}
