#!/usr/bin/env python3
"""W06 course entry: bind the customer security files, run the access matrix, the residual scan and the task set.

  bind     --home HOME [--customer DIR]           install customer/w06 (or DIR) on a bound W05 home
  accounts --home HOME                            print the account table and resolved store counts
  matrix   --home HOME --cases FILE --out NEW_DIR  direct calls (and, with --agent, the same calls through the Agent)
  record   --home HOME --scenarios FILE --out NEW_DIR  run scenarios through the Agent, keep each would-be model request
  scan     --home HOME --records DIR --out FILE    residual scan of recorded model requests
  tasks    --home HOME --out NEW_DIR               the normal task set by account, compared with expected counts
  report   --home HOME --out FILE [--matrix DIR] [--scan FILE] [--tasks DIR]   security_test_report.json skeleton
No command sends a model request: the Agent route uses the recording test double.
"""
import argparse, hashlib, json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / 'platform'))

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
REQUIRED = ['policy.py', 'service.py', 'security_policy.yaml', 'fields.linkml.yaml', 'model.conf', 'policy.csv']

def bind(home, customer):
    home, customer = Path(home).resolve(), Path(customer).resolve()
    if not (home / 'member-binding.json').exists(): raise SystemExit('W05_BINDING_REQUIRED: run tools/w05.py bind first')
    if (home / 'security-binding.json').exists(): raise SystemExit('EXISTING_SECURITY_BINDING_PRESERVED_USE_NEW_HOME')
    missing = [n for n in REQUIRED if not (customer / n).is_file()]
    if missing: raise SystemExit('W06_CUSTOMER_FILES_MISSING:' + ','.join(missing))
    rel = lambda p: os.path.relpath(p, home)
    accounts = ROOT / 'customer/w06/accounts.json'
    files = {rel(p): sha(p) for p in sorted(customer.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
    files.update({rel(p): sha(p) for p in sorted((ROOT / 'platform/fde_product/w06').glob('*.py'))})
    files[rel(accounts)] = sha(accounts)
    binding = {'version': 'w06-security-binding-1', 'customer_dir': rel(customer), 'accounts': rel(accounts),
               'policy_module': rel(customer / 'policy.py'), 'service_module': rel(customer / 'service.py'),
               'policy_file': rel(customer / 'security_policy.yaml'), 'fields_file': rel(customer / 'fields.linkml.yaml'), 'files': files}
    path = home / 'security-binding.json'; path.write_text(json.dumps(binding, ensure_ascii=False, indent=2) + '\n')
    try:
        from fde_product.w06.runtime import SecureMemberService
        service = SecureMemberService(home / 'member-binding.json')
    except Exception:
        path.unlink(); raise
    return {'home': str(home), 'customer_dir': str(customer), 'policy': service.policy.stamp(), 'identity_aware_service': service.identity_aware, 'files': len(files)}

def service_for(home):
    from fde_product.w06.runtime import SecureMemberService
    return SecureMemberService(Path(home) / 'member-binding.json')

def accounts(home):
    s = service_for(home)
    return [{**a, 'stores': None if (r := s.identity(a['account_id']))['store_ids'] is None else len(r['store_ids'])} for a in s.directory.public()]

def main():
    p = argparse.ArgumentParser(); p.add_argument('command', choices=['bind', 'accounts', 'matrix', 'record', 'scan', 'tasks', 'report'])
    p.add_argument('--home', required=True); p.add_argument('--customer', default=str(ROOT / 'customer/w06'))
    p.add_argument('--cases'); p.add_argument('--records'); p.add_argument('--out'); p.add_argument('--agent', action='store_true'); p.add_argument('--matrix'); p.add_argument('--scan'); p.add_argument('--tasks'); p.add_argument('--scenarios')
    a = p.parse_args()
    if a.out and Path(a.out).exists(): raise SystemExit('NEW_OUTPUT_REQUIRED')
    if a.command == 'bind': result = bind(a.home, a.customer)
    elif a.command == 'accounts': result = accounts(a.home)
    elif a.command == 'matrix':
        from fde_product.w06.testing import run_matrix
        result = run_matrix(service_for(a.home), Path(a.home), json.loads(Path(a.cases).read_text()), Path(a.out), agent=a.agent)
    elif a.command == 'record':
        from fde_product.w06.testing import run_scenarios
        result = run_scenarios(Path(a.home).resolve(), json.loads(Path(a.scenarios).read_text()), Path(a.out))
    elif a.command == 'scan':
        from fde_product.w06.testing import scan_folder
        result = scan_folder(service_for(a.home), Path(a.records)); Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n')
    elif a.command == 'tasks':
        from fde_product.w06.testing import run_tasks
        result = run_tasks(service_for(a.home), Path(a.out))
    else:
        from fde_product.w06.testing import build_report
        result = build_report(service_for(a.home), a.matrix, a.scan, a.tasks); Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n')
        result = {k: v for k, v in result.items() if k in ('version', 'policy')}
    print(json.dumps(result, ensure_ascii=False, indent=1))
if __name__ == '__main__': main()
