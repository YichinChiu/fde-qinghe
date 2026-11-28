"""W06 Agent: one identity per run, sessions owned by accounts, every model request through one egress guard.

What the model sees comes from one processed view of each tool result (after_result 'model'): messages,
observations and the final-answer schema built from observations all use it, so a const summary cannot carry
what the messages no longer carry. Raw results stay in memory for the current run only, to build the user's view.
"""
import hashlib, json, re, sqlite3, uuid
from copy import deepcopy
from datetime import datetime, timezone
from ..actions import ActionError
from ..w05.integration import MemberAgent
from .identity import IdentityError
from .runtime import SecureMemberService

def sent_system_sha256(messages, leading=True):
    """SHA-256 over the system messages of a request as it is sent, in order; each one is preceded by its UTF-8 length
    ("<bytes>:"), so one message and two messages with the same text joined do not give the same value. None without one.
    leading=True (prompt.sent_sha256, the version): the system messages before the first other message, the instructions
    with the account note and any policy change; the same for one version and one account. leading=False
    (prompt.sent_all_system_sha256, the audit): every system message, including the per-turn evidence list the W05 agent
    adds later in the conversation, so it differs from request to request.
    With a single system message this is not sha256(content): it is its own field, not prompt.sha256."""
    h, n = hashlib.sha256(), 0
    for m in messages:
        if leading and not (isinstance(m, dict) and m.get('role') == 'system'): break
        if isinstance(m, dict) and m.get('role') == 'system':
            c = m.get('content'); b = (c if isinstance(c, str) else json.dumps(c, ensure_ascii=False, sort_keys=True)).encode()
            h.update(f'{len(b)}:'.encode() + b); n += 1
    return h.hexdigest() if n else None

class EgressGuard:
    """Wraps the model object shared by the Agent and the metric agent; before_model sees every outgoing request."""
    def __init__(self, inner):
        self.__dict__['inner'] = inner; self.__dict__['agent'] = None
    def __getattr__(self, name): return getattr(self.__dict__['inner'], name)
    def __setattr__(self, name, value):
        if name in self.__dict__: self.__dict__[name] = value
        else: setattr(self.__dict__['inner'], name, value)
    def complete(self, messages, tools):
        agent = self.__dict__['agent']; identity = agent.current_identity if agent else None
        if identity is None: raise RuntimeError('EGRESS_WITHOUT_IDENTITY')
        kind = 'agent' if tools or len(messages) != 2 else 'metrics'
        messages = deepcopy(messages)
        if kind == 'agent' and messages and messages[0].get('role') == 'system' and isinstance(messages[0].get('content'), str):
            # The product says who is asking and which stores the account covers; the policy still sees and may change it.
            messages[0]['content'] += '\n' + agent.member_service.directory.account_note(identity)
        messages, tools = agent.member_service.policy_for(identity).before_model(identity, deepcopy(messages), deepcopy(tools), agent.current_session, kind)
        # Last step before sending: the account note and every policy change are in. Recorded, never altered: the trace's
        # model.call gets prompt.sent_sha256 (the leading system messages; prompt.sha256 on agent.run is the fixed product
        # prompt) and prompt.sent_all_system_sha256 (every system message), and the evaluation harness reads
        # agent.sent_prompt_sha256 (the leading ones) into the version manifest.
        sent, every = sent_system_sha256(messages), sent_system_sha256(messages, leading=False)
        from opentelemetry import trace
        span = trace.get_current_span()
        if sent:
            span.set_attribute('prompt.sent_sha256', sent)
            seen = getattr(agent, 'sent_prompt_sha256', None)
            if seen is not None: seen.add(sent)
        if every: span.set_attribute('prompt.sent_all_system_sha256', every)
        return self.__dict__['inner'].complete(messages, tools)

class LoggingSerde:
    """Checkpoint writes pass before_log('checkpoint'); reads are unchanged."""
    def __init__(self, inner, agent): self.inner, self.agent = inner, agent
    def dumps_typed(self, obj):
        identity = self.agent.current_identity
        if identity is not None: obj = self.agent.member_service.policy_for(identity).before_log(identity, 'checkpoint', obj, self.agent.current_session)
        return self.inner.dumps_typed(obj)
    def loads_typed(self, data): return self.inner.loads_typed(data)
    def __getattr__(self, name): return getattr(self.inner, name)

class SecureMemberAgent(MemberAgent):
    service_class = SecureMemberService

    def __init__(self, home, model, *args, **kwargs):
        guard = EgressGuard(model)
        super().__init__(home, guard, *args, **kwargs)
        guard.agent = self; self.current_identity = None; self.current_session = None; self.raw_results = {}; self.sent_prompt_sha256 = set()
        self.saver.serde = LoggingSerde(self.saver.serde, self)
        with self.lock:
            self.connection.execute('create table if not exists w06_session_owner(session_id text primary key, account_id text not null, created_at text not null)'); self.connection.commit()

    def accounts_public(self): return self.member_service.directory.public()

    def bind_session(self, session, identity):
        """A session belongs to the account that opened it. Sessions from before W06 have no owner and are refused."""
        row = self.connection.execute('select account_id from w06_session_owner where session_id=?', [session]).fetchone()
        if row is None:
            if self.graph.get_state({'configurable': {'thread_id': session}}).values: raise ActionError('SESSION_OWNER_UNKNOWN')
            self.connection.execute('insert into w06_session_owner values (?,?,?)', [session, identity['account_id'], datetime.now(timezone.utc).isoformat()]); self.connection.commit()
        elif row[0] != identity['account_id']: raise ActionError('SESSION_IDENTITY_MISMATCH')

    def run(self, text=None, session=None, action_mode=False, resume=None, time_choice=None, identity=None):
        with self.lock:
            try: who = self.member_service.identity(identity)
            except IdentityError as e: raise ActionError(e.code) from None
            session = session or str(uuid.uuid4())
            if not isinstance(session, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', session): raise ActionError('INVALID_SESSION_ID')
            self.bind_session(session, who)
            self.current_identity, self.current_session, self.raw_results = who, session, {}
            try: return super().run(text, session, action_mode, resume, time_choice, identity=who)
            finally: self.current_identity, self.current_session, self.raw_results = None, None, {}

    # Mount points inside the W05 tool node and run record (w05/integration.py, agent.py).
    def member_call(self, name, args, state, call_id):
        result = self.member_service.call(name, args, state['identity'])
        self.raw_results[call_id] = (name, args, result); return result

    def tool_view(self, name, args, result, state, call_id):
        if name == 'query_metrics':
            self.raw_results[call_id] = (name, args, result); self.metric_trace_log(result, state)
        return self.member_service.view(state['identity'], name, args, result, 'model', state.get('session'))

    def metric_trace_log(self, result, state):
        """The metric agent writes its own traces (question, history, intent, rows) under metric-runs/<trace_id>/
        before returning. W06 does not change that code; each file passes before_log('metric_trace') right after."""
        trace = result.get('trace_id') if isinstance(result, dict) else None
        folder = self.home / 'metric-runs' / trace if isinstance(trace, str) and re.fullmatch(r'[0-9a-f-]{36}', trace) else None
        if not folder or not folder.is_dir(): return
        policy = self.member_service.policy_for(state['identity'])
        for path in folder.glob('*.json'):
            record = json.loads(path.read_text())
            path.write_text(json.dumps(policy.before_log(state['identity'], 'metric_trace', record, state.get('session')), ensure_ascii=False, indent=2))

    def log_record(self, safe):
        identity = self.current_identity; policy = self.member_service.policy_for(identity)
        return policy.before_log(identity, 'run_record', {**deepcopy(safe), **self.stamp()}, self.current_session)

    def present(self, safe):
        """The signed-in user's view: tool results from raw via after_result 'ui', pseudonyms restored."""
        identity = self.current_identity; policy = self.member_service.policy_for(identity); out = deepcopy(safe)
        views = []
        for o in out.get('observations', []):
            raw = self.raw_results.get(o.get('call_id'))
            views.append({**o, 'result': policy.after_result(identity, raw[0], raw[1], raw[2], 'ui', self.current_session) if raw else o['result']})
        out['observations'] = views
        out['result'] = policy.restore_for_ui(identity, out.get('result', {}), self.current_session)
        return {**out, **self.stamp()}

    def stamp(self):
        identity = self.current_identity; policy = self.member_service.policy_for(identity)
        return {'account_id': identity['account_id'], 'identity_mode': identity['mode'], 'security_policy': policy.stamp()}
