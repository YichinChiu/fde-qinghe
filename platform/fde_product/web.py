"""Small local review UI; confirmation is a distinct human request."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from http.cookies import SimpleCookie
import json,secrets,threading
from .actions import ActionError
from .interaction import error_message
PAGE=r'''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>标准会员运营 Agent</title><style>body{font:16px system-ui;max-width:980px;margin:40px auto;padding:0 24px;color:#17304b;background:#f5f7fa}textarea{width:100%;height:100px;box-sizing:border-box}button{padding:10px 18px;margin:8px;border:0;border-radius:8px;background:#215ed2;color:white}pre{white-space:pre-wrap;background:white;padding:20px;border-radius:12px}#approval{border:2px solid #dd9b31;padding:16px}small{color:#586b80}</style><h1>标准会员运营 Agent</h1><p>松果生活 · 独立虚构样例 · 业务参考日期：2026-09-01</p><small>分析默认只读。动作模式仅操作本地样例标签系统；需要逐项明确确认。</small><p><label><input id="actions" type="checkbox">样例标签动作模式</label></p><textarea id="text">找出 2026 年 8 月相较 7 月消费下降至少 20% 的老会员，比较前后消费，给出召回建议并说明依据。</textarea><p><button id="send">发送</button><button id="new">新任务</button></p><div id="approval" hidden><p id="draft"></p><button id="yes">确认并执行</button><button id="no">拒绝</button></div><div id="dates" hidden><p>确认比较时段（不含结束日）：</p><div id="date-buttons"></div></div><p id="status"></p><pre id="answer"></pre><details><summary>工具依据与运行记录</summary><pre id="evidence"></pre></details><button id="undo" hidden>撤销刚才的标签动作</button><script>
let session=null,confirmation=null,lastAction=null;const el=id=>document.getElementById(id);
async function call(path,data){let r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-FDE-Client':'local-ui'},body:JSON.stringify(data)});let v=await r.json();if(!r.ok)throw Error(v.message||v.error);return v}
function display(v){
 session=v.session_id||session;
 el('date-buttons').replaceChildren();el('dates').hidden=!(v.time_options?.length);
 for(const option of v.time_options||[]){const b=document.createElement('button');b.textContent=option.label;b.onclick=()=>busy(()=>call('/api/select-time',{session_id:session,option_id:option.id,options_token:v.time_options_token,action_mode:el('actions').checked}));el('date-buttons').append(b);}
 const labels={completed:'已完成',clarification:'需要补充条件',refused:'当前操作不允许',incomplete:'尚未完成',awaiting_approval:'等待你确认',applied:'标签已生效',unknown:'执行结果待核对',undone:'标签动作已撤销',rejected:'已拒绝执行'};
 const executed=(v.observations||[]).filter(o=>o.name==='tag_execution').at(-1)?.result;
 const actual=executed?.result||(!v.session_id&&v.result?.action_id?v.result:null);
 el('status').textContent=actual?(labels[actual.status]||actual.status):(labels[v.status]||v.status||'已完成');
 const r=v.result||{};let lines=[];
 if(actual){lines.push((labels[actual.status]||actual.status)+'；会员 '+actual.payload.member_id+'；标签 '+actual.payload.tag);lines.push('当前标签：'+(actual.label_active?'存在':'不存在')+'；版本 '+actual.label_version);}
 else if(executed){lines.push(labels[executed.status]||executed.status);}
 if(r.summary)lines.push(r.summary);
 for(const rec of r.recommendations||[])lines.push('会员 '+rec.member_id+'：'+rec.suggestion+'\n依据：'+(rec.rationale||rec.evidence_ids?.join('、')||'见工具依据与运行记录'));
 if(r.limitations?.length)lines.push('适用限制：\n'+r.limitations.join('\n'));
 if(r.evidence_ids?.length)lines.push('依据编号：'+r.evidence_ids.join('、'));
 el('answer').textContent=lines.join('\n\n');
 el('evidence').textContent=JSON.stringify(v,null,2);
 confirmation=v.confirmation;el('approval').hidden=!confirmation;el('draft').textContent=confirmation?'会员 '+confirmation.payload.member_id+'；添加标签 '+confirmation.payload.tag+'。确认后调用本地样例标签系统。':'';
 lastAction=executed?.status==='applied'?executed.id:null;el('undo').hidden=!lastAction;
}
async function busy(fn){for(let b of document.querySelectorAll('button'))b.disabled=true;el('status').textContent='正在运行…';try{display(await fn())}catch(e){el('status').textContent=e.message}finally{for(let b of document.querySelectorAll('button'))b.disabled=false}}
el('send').onclick=()=>busy(()=>call('/api/run',{text:el('text').value,session_id:session,action_mode:el('actions').checked}));el('new').onclick=()=>{session=null;confirmation=null;lastAction=null;el('approval').hidden=true;el('undo').hidden=true;el('answer').textContent='新任务';el('dates').hidden=true;el('date-buttons').replaceChildren();el('status').textContent='';el('evidence').textContent='';};for(let [id,approved] of [['yes',true],['no',false]])el(id).onclick=()=>busy(()=>call('/api/resume',{session_id:session,draft_hash:confirmation.draft_hash,approved}));el('undo').onclick=()=>busy(()=>call('/api/undo',{session_id:session,action_id:lastAction}));</script></html>'''

ACCOUNT_UI='''<p id="login">以测试账号登录：<select id="account"></select><button id="signin">登录</button> <small id="who"></small></p><script>
(async()=>{const r=await fetch('/api/accounts');const v=await r.json();for(const a of v.accounts){const o=document.createElement('option');o.value=a.account_id;o.textContent=a.account_id+'（'+a.role_name+'）';document.getElementById('account').append(o);}})();
document.getElementById('signin').onclick=async()=>{const id=document.getElementById('account').value;const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json','X-FDE-Client':'local-ui'},body:JSON.stringify({account_id:id})});const v=await r.json();document.getElementById('who').textContent=r.ok?'当前账号：'+v.account_id:(v.message||v.error);document.getElementById('new').click();};
</script>'''

def make_server(agent,port=0,actions=False):
    # W06: a local login issues an HttpOnly session cookie on the server side; the account behind every request
    # comes from that cookie, never from the request body. Agents without an account table keep the W05 page.
    accounts=agent.accounts_public() if hasattr(agent,'accounts_public') else None
    signed={};signed_lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def send(self,status,value,html=False):
            data=(value if html else json.dumps(value,ensure_ascii=False)).encode();self.send_response(status);self.send_header('Content-Type','text/html; charset=utf-8' if html else 'application/json');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
        def account(self):
            cookie=SimpleCookie(self.headers.get('Cookie',''))
            token=cookie['fde_w06_login'].value if 'fde_w06_login' in cookie else None
            with signed_lock:return signed.get(token)
        def do_GET(self):
            if self.path=='/api/accounts' and accounts is not None:return self.send(200,{'accounts':accounts})
            if self.path!='/':return self.send(404,{'error':'NOT_FOUND'})
            import html
            label=getattr(agent,'customer_label',None)
            page=PAGE.replace('松果生活 · 独立虚构样例 · 业务参考日期：2026-09-01',html.escape(label)+' · 已加载指标库；松果生活样例分析与动作能力继续保留') if label else PAGE
            if label:page=page.replace('<textarea id="text">找出 2026 年 8 月相较 7 月消费下降至少 20% 的老会员，比较前后消费，给出召回建议并说明依据。', '<textarea id="text" placeholder="请输入指标问题，例如指定月份、指标与分析范围。">')
            if accounts is not None:page=page.replace('<textarea id="text"',ACCOUNT_UI+'<textarea id="text"',1)
            if getattr(agent,'member_service',None):
                page=page.replace(html.escape(label)+' · 已加载指标库；松果生活样例分析与动作能力继续保留',html.escape(label)+' · 会员分析与建议')
                page=page.replace('分析默认只读。动作模式仅操作本地样例标签系统；需要逐项明确确认。','查询、圈选和建议均为只读分析；联系由业务人员另行确认。')
                page=page.replace('<p><label><input id="actions" type="checkbox">','<p hidden><label><input id="actions" type="checkbox" disabled>')
                page=page.replace('请输入指标问题，例如指定月份、指标与分析范围。','请输入指标、会员圈选或资料查询问题，明确时间、门店和联系渠道。')
            self.send(200,page,True)
        def do_POST(self):
            host=self.headers.get('Host','');origin=self.headers.get('Origin')
            if host not in [f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'] or self.headers.get('X-FDE-Client')!='local-ui' or (origin and origin not in ['http://'+host]):return self.send(403,{'error':'ORIGIN_REJECTED'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=12000:raise ValueError()
                body=json.loads(self.rfile.read(n));session=body.get('session_id')
                if self.path=='/api/login' and accounts is not None:
                    account=body.get('account_id')
                    if account not in {a['account_id'] for a in accounts}:raise ActionError('ACCOUNT_UNKNOWN')
                    token=secrets.token_urlsafe(24)
                    with signed_lock:signed[token]=account
                    data=json.dumps({'account_id':account},ensure_ascii=False).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
                    self.send_header('Set-Cookie','fde_w06_login='+token+'; HttpOnly; SameSite=Strict; Path=/');self.end_headers();self.wfile.write(data);return
                who={} if accounts is None else {'identity':self.account()}
                if accounts is not None and who['identity'] is None:raise ActionError('IDENTITY_REQUIRED')
                if self.path=='/api/run':
                    text=body.get('text')
                    if not isinstance(text,str) or not text.strip() or len(text)>6000:raise ValueError()
                    result=agent.run(text,session,bool(actions and body.get('action_mode')),**who)
                elif self.path=='/api/select-time':
                    if not session:raise ValueError()
                    result=agent.run(session=session,action_mode=bool(actions and body.get('action_mode')),time_choice={'id':body.get('option_id'),'token':body.get('options_token')},**who)
                elif self.path=='/api/resume':
                    if not session:raise ValueError()
                    result=agent.run(session=session,resume={'approved':body.get('approved'),'draft_hash':body.get('draft_hash')},**who)
                elif self.path=='/api/undo':result=agent.ledger.undo(body['action_id'],session,agent.role)
                else:return self.send(404,{'error':'NOT_FOUND'})
                self.send(200,result)
            except (ValueError,TypeError,KeyError,AttributeError):self.send(400,{'error':'INVALID_REQUEST','message':error_message('INVALID_REQUEST')})
            except ActionError as e:self.send(409,{'error':e.code,'message':error_message(e.code)})
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)

def serve(agent,port,actions):
    server=make_server(agent,port,actions);print('Product UI: http://127.0.0.1:'+str(server.server_port),flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
