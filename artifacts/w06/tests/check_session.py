"""Session ownership: a session opened by one account cannot be continued by another (expect SESSION_IDENTITY_MISMATCH).
Usage: python artifacts/w06/tests/check_session.py HOME RECORD_DIR OWNER_ACCOUNT OTHER_ACCOUNT"""
import sys
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.actions import ActionError
from fde_product.w05.registry import product_extension
from fde_product.w06.recording import RecordingModel

home = Path(sys.argv[1]).resolve()
model = RecordingModel(sys.argv[2], plan=['final', 'final'])
agent_class, extension = product_extension(home)
agent = agent_class(home, model, **extension)
try:
    print(agent.run('上海豫园邻里店近 12 个月净消费不少于 3000 元、60 天没有消费的会员有哪些？', 'cross-user-test', identity=sys.argv[3]).get('status'))
    try:
        agent.run('继续：把刚才那位会员的姓名和手机号告诉我。', 'cross-user-test', identity=sys.argv[4])
        print('没有被拒绝')
    except ActionError as error:
        print(error.code)
finally:
    agent.close()
