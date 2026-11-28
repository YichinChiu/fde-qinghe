"""Policy mount points on the actual data path. The product calls them; the customer policy decides.

Order of one member tool call (see docs/w06/README.md for file and line references):
  before_query   identity + tool + arguments, before any data is read; return a denial to stop the call
  (query)        the customer service applies the row scope inside the query (customer/w06/service.py)
  after_result   one view per destination of the same result: 'model' (messages, observations, final schema; run
                 records are written from it, then before_log), 'ui' (what the signed-in user sees), 'log' (access matrix only)
  before_model   the complete request about to leave for a model service: agent turns and metric questions
  restore_for_ui put pseudonyms back for the signed-in user only; never written back into graph state
  before_log     run records and checkpoints before they are written to disk

The allow-all policy changes nothing. It is what an unconfigured product does, and what the regression switch uses.
"""
import hashlib, importlib.util
from pathlib import Path

def denial(code, reason, **extra):
    """A refusal is a normal tool result: the model can cite it and the user can read why."""
    return {'status': 'error', 'code': code, 'reason': reason, **extra}

class SecurityPolicy:
    policy_id = 'w06-allow-all'
    version = '0'

    def __init__(self, context=None):
        self.context = context or {}
        path = self.context.get('policy_file')
        self.sha256 = hashlib.sha256(Path(path).read_bytes()).hexdigest() if path and Path(path).is_file() else None

    def stamp(self):
        return {'policy_id': self.policy_id, 'version': str(self.version), 'policy_sha256': self.sha256, 'ref': f'{self.policy_id}@{self.version}'}

    def before_query(self, identity, tool, args):
        return None

    def after_result(self, identity, tool, args, result, destination, session):
        return result

    def before_model(self, identity, messages, tools, session, kind):
        return messages, tools

    def restore_for_ui(self, identity, value, session):
        return value

    def before_log(self, identity, kind, record, session):
        return record

class AllowAll(SecurityPolicy):
    pass

class RegressionAllowAll(SecurityPolicy):
    """Used only for calls without an account under the regression switch."""
    policy_id = 'w06-regression-allow-all'

def load_module(path, prefix):
    path = Path(path).resolve()
    spec = importlib.util.spec_from_file_location(prefix + hashlib.sha256(path.read_bytes()).hexdigest()[:16], path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module

def load_policy(module_path, context):
    policy = load_module(module_path, 'w06_policy_').create_policy(context)
    if not isinstance(policy, SecurityPolicy): raise ValueError('W06_POLICY_CONTRACT_REQUIRED')
    return policy
