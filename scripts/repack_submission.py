import os, zipfile
ROOT = os.path.dirname(os.path.dirname(__file__))
SUB = os.path.join(ROOT, 'submission')
OLD = os.path.join(ROOT, 'voice-aider-submission.zip')
NEW = os.path.join(ROOT, 'voice-aider-submission-clean.zip')
EXCLUDE_EXT = {'.pyc','.pyo','.so','.dll','.exe','.bin','.pt','.pth','.onnx','.data','.dat','.ckpt','.h5','.model','.wav','.mp3'}
if os.path.exists(NEW): os.remove(NEW)
with zipfile.ZipFile(NEW,'w',zipfile.ZIP_DEFLATED) as zf:
    for base,dirs,files in os.walk(SUB):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            absf = os.path.join(base,f)
            arc = os.path.relpath(absf,SUB)
            if ext in EXCLUDE_EXT:
                print('excluding',arc)
                continue
            # also exclude __pycache__ entries by path
            if '__pycache__' in base:
                print('excluding pycache',arc)
                continue
            zf.write(absf,arc)
print('created',NEW,os.path.getsize(NEW))
