"""本机模型网关：只做 JSON Schema 方言转换，不改任何内容。

原因：Gemini 的 OpenAI 兼容层不支持工具参数 schema 中的 `const`，会直接丢弃该约束，
模型因此看不到课程契约要求原样提交的固定 summary／suggestion／critical_facts 值
（对照实验见 evidence/b/model-trials/const_vs_enum.txt）。
本网关把每个 `{"const": X}` 改写为语义等价的 `{"enum": [X]}`，其余请求与响应原样转发。

- 不读取、不保存、不记录密钥：Authorization 头原样转发；
- 不改课程 runtime、契约、提示词或客户代码；
- 只记录每次请求改写的 const 数量。
用法：python work/tools/schema_gateway.py --port 8787 --upstream https://generativelanguage.googleapis.com/v1beta/openai/chat/completions
然后 FDE_MODEL_URL=http://127.0.0.1:8787/v1/chat/completions（课程 models.py 允许 localhost http）。
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


TYPES = {str: 'string', bool: 'boolean', int: 'integer', float: 'number', list: 'array', dict: 'object'}


def const_to_enum(node, notes=None, path='$'):
    """Recursively rewrite const into a form Gemini keeps. Returns number of rewrites.

    - scalar const  -> single-value enum (same constraint);
    - object/array const (Gemini enum only takes scalars) -> keep the type, and record the exact
      value in `notes` so it is shown verbatim in the tool description;
    - const inside allOf if/then (Gemini drops conditional schemas) -> recorded in `notes` as
      "when <if> then <field> must equal <value>", and the allOf is removed.
    The course program still validates the original contract; nothing is relaxed there.
    """
    notes = [] if notes is None else notes
    count = 0
    if isinstance(node, dict):
        if 'allOf' in node and all(isinstance(x, dict) and 'if' in x and 'then' in x for x in node['allOf']):
            for rule in node.pop('allOf'):
                cond = {k: v.get('const') for k, v in rule['if'].get('properties', {}).items()}
                for field, sub in rule['then'].get('properties', {}).items():
                    if 'const' in sub:
                        notes.append({'path': f'{path}.{field}', 'when': cond, 'must_equal': sub['const']})
                        count += 1
        if 'const' in node:
            value = node.pop('const')
            if isinstance(value, (dict, list)):
                node['type'] = TYPES[type(value)]
                notes.append({'path': path, 'must_equal': value})
            else:
                node['enum'] = [value]
                node.setdefault('type', TYPES.get(type(value), 'string'))
            count += 1
        for k, v in list(node.items()):
            count += const_to_enum(v, notes, f'{path}.{k}' if k not in ('properties', 'items') else (path + '[]' if k == 'items' else path))
    elif isinstance(node, list):
        for v in node:
            count += const_to_enum(v, notes, path)
    return count


def rewrite_tool(tool):
    fn = tool.get('function', {})
    notes = []
    n = const_to_enum(fn.get('parameters', {}), notes)
    if notes:
        fn['description'] = (fn.get('description', '') + '\n\n[schema 方言转换] 以下字段在原契约中为固定值（const），'
                             '本模型接口不支持该写法，故在此原样列出；提交时必须逐字使用这些值，不得改写：\n'
                             + json.dumps(notes, ensure_ascii=False))
    return n


class Handler(BaseHTTPRequestHandler):
    upstream = None
    timeout = 600

    def log_message(self, fmt, *args):  # quiet default access log
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        rewrites = 0
        try:
            payload = json.loads(body)
            for tool in payload.get('tools', []) or []:
                rewrites += rewrite_tool(tool)
            rf = payload.get('response_format')
            if isinstance(rf, dict) and isinstance(rf.get('json_schema'), dict):
                rewrites += const_to_enum(rf['json_schema'].get('schema', {}))
            body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        except (ValueError, AttributeError):
            pass  # not JSON: forward untouched
        req = urllib.request.Request(self.upstream, data=body, method='POST', headers={
            'Content-Type': 'application/json',
            'Authorization': self.headers.get('Authorization', '')})
        started = time.time()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status, data = resp.status, resp.read()
        except urllib.error.HTTPError as e:
            status, data = e.code, e.read()
        except Exception as e:  # network failure -> 502 so the client reports MODEL_NETWORK_ERROR-like failure
            status, data = 502, json.dumps({'error': {'message': type(e).__name__}}).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        print(json.dumps({'time': time.strftime('%Y-%m-%dT%H:%M:%S'), 'status': status,
                          'const_rewritten': rewrites, 'seconds': round(time.time() - started, 1)}), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8787)
    ap.add_argument('--upstream', required=True)
    a = ap.parse_args()
    if not a.upstream.startswith('https://'):
        sys.exit('upstream must be https')
    Handler.upstream = a.upstream
    server = ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    print(json.dumps({'listening': f'http://127.0.0.1:{a.port}/v1/chat/completions', 'upstream': a.upstream}), flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
