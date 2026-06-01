import os
import shutil
import zipfile

ROOT = os.path.dirname(os.path.dirname(__file__))
DST = os.path.join(ROOT, 'submission')
if os.path.exists(DST):
    shutil.rmtree(DST)
os.makedirs(DST, exist_ok=True)

items = ['main.py','aider_bridge.py','file_resolver.py','cleaner.py','wake_word.py','README.md','REPORT.md','LICENSE','requirements.txt']
for i in items:
    src = os.path.join(ROOT, i)
    if os.path.exists(src):
        shutil.copy(src, DST)

# copy directories
for d in ('voice','commands'):
    src = os.path.join(ROOT, d)
    if os.path.exists(src):
        shutil.copytree(src, os.path.join(DST, d))

zip_path = os.path.join(ROOT, 'voice-aider-submission.zip')
if os.path.exists(zip_path):
    os.remove(zip_path)

with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
    for root, dirs, files in os.walk(DST):
        for f in files:
            absf = os.path.join(root, f)
            arcname = os.path.relpath(absf, DST)
            zf.write(absf, arcname)

print('created', zip_path)
print('size', os.path.getsize(zip_path))
