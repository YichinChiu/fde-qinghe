# usage: bash work/rebind.sh NN   -> binds work/home-NN with current customer/w06
set -e
H=$1; PY=.venv/Scripts/python.exe
$PY - "$H" <<'P'
import json,sys; p='work/bind.json'; d=json.load(open(p,encoding='utf-8')); d['home']=f'work/home-{sys.argv[1]}'; json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False)
P
$PY tools/w05.py bind --input work/bind.json --output work/bind-$H.json > /dev/null
$PY tools/w06.py bind --home work/home-$H | grep -E 'ref|identity_aware'
