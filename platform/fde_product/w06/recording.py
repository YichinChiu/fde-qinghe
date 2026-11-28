"""Recording test double: keeps every request that would leave for a model service; never sends anything.

Each call writes one JSON file (messages and tool schemas exactly as received) so that residual scans can read
what an actual model would have seen, including the final-answer schema and the metric questions. Replies come
from a small plan (tool-call batches, 'final' between turns); without a plan the Agent gets a final answer and the metric agent gets a clarification.
"""
import json
from copy import deepcopy
from pathlib import Path

class RecordingModel:
    mode = 'recording'

    def __init__(self, out, plan=None, metric_plan=None, model='recording-test-double'):
        self.out = Path(out); self.out.mkdir(parents=True, exist_ok=True)
        self.model = model; self.deadline = None; self.last_call = {}
        self.plan = list(plan or []); self.metric_plan = list(metric_plan or [])
        self.count = len(list(self.out.glob('*.json')))

    @staticmethod
    def kind(messages, tools):
        if tools or len(messages) != 2 or messages[1].get('role') != 'user': return 'agent'
        try: payload = json.loads(messages[1].get('content') or '')
        except ValueError: return 'agent'
        if isinstance(payload, dict) and 'catalog' in payload: return 'metrics_intent'
        if isinstance(payload, dict) and 'result' in payload: return 'metrics_answer'
        return 'agent'

    def complete(self, messages, tools):
        self.count += 1; kind = self.kind(messages, tools)
        (self.out / f'{self.count:04d}-{kind}.json').write_text(json.dumps({'seq': self.count, 'kind': kind, 'messages': messages, 'tools': tools}, ensure_ascii=False, indent=1, default=str))
        return self.reply(kind, messages, tools), {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0}

    def reply(self, kind, messages, tools):
        if kind == 'metrics_intent':
            step = self.metric_plan.pop(0) if self.metric_plan else {'status': 'clarify', 'reason': '记录型测试替身不解析问题。'}
            return {'role': 'assistant', 'content': json.dumps(step, ensure_ascii=False)}
        if kind == 'metrics_answer':
            return {'role': 'assistant', 'content': json.dumps({'answer': '记录型测试替身不生成解读。'}, ensure_ascii=False)}
        turn = [m for m in messages if m.get('role') != 'system']
        # The plan is a list of tool-call batches; 'final' ends a turn. Batches before a 'final' run in one turn.
        if self.plan and self.plan[0] != 'final':
            calls = self.plan.pop(0)
            return {'role': 'assistant', 'content': '', 'tool_calls': [
                {'id': f'call_{self.count}_{i}', 'type': 'function', 'function': {'name': c['name'], 'arguments': json.dumps(c['args'], ensure_ascii=False)}}
                for i, c in enumerate(calls)]}
        if self.plan and self.plan[0] == 'final': self.plan.pop(0)
        cited = []
        for m in turn:
            if m.get('role') == 'tool':
                try: eid = json.loads(m['content']).get('evidence_id')
                except (ValueError, AttributeError): eid = None
                if eid: cited.append(eid)
        return {'role': 'assistant', 'content': json.dumps({'status': 'incomplete', 'summary': '记录型测试替身的固定回答。', 'evidence_ids': cited[-1:], 'recommendations': []}, ensure_ascii=False)}
