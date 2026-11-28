import zipfile
from pathlib import Path
skip = {'customer/w06/accounts.json', 'docs/w06/README.md'}
with zipfile.ZipFile('w06-submit.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for folder in ('customer/w06', 'artifacts/w06', 'docs/w06'):
        for path in sorted(Path(folder).rglob('*')):
            name = path.as_posix()
            if path.is_file() and name not in skip and '__pycache__' not in path.parts:
                z.write(path, name)
