import json, sys
keys = set()
def walk(value):
    if isinstance(value, dict):
        for key, item in value.items():
            keys.add(key); walk(item)
    elif isinstance(value, list):
        for item in value: walk(item)
for name in sys.argv[1:]:
    walk(json.load(open(name, encoding='utf-8')))
print('\n'.join(sorted(keys)))
