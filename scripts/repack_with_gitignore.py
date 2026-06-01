import os, zipfile
ROOT = os.path.dirname(os.path.dirname(__file__))
SUB = os.path.join(ROOT, 'submission')
OUT = os.path.join(ROOT, 'voice-aider-submission-final.zip')
IGNORE_FILES = {'transcription.log','clean.log'}
EXCLUDE_EXT = {'.pyc','.pyo','.so','.dll','.exe','.bin','.pt','.pth','.onnx','.data','.dat','.ckpt','.h5','.model','.wav','.mp3'}
if os.path.exists(OUT): os.remove(OUT)
with zipfile.ZipFile(OUT,'w',zipfile.ZIP_DEFLATED) as zf:
    for base,dirs,files in os.walk(SUB):
        relbase = os.path.relpath(base,SUB)
        if relbase == '.': relbase = ''
        parts = relbase.split(os.sep) if relbase else []
        # skip any path that contains workspace
        if 'workspace' in parts:
            print('skipping workspace dir', relbase)
            continue
        # remove __pycache__ and workspace from traversal
        for d in list(dirs):
            if d == '__pycache__' or d == 'workspace':
                dirs.remove(d)
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in EXCLUDE_EXT:
                print('excluding', os.path.join(relbase,f))
                continue
            if f in IGNORE_FILES:
                print('excluding', os.path.join(relbase,f))
                continue
            if '__pycache__' in base:
                print('excluding pycache', os.path.join(relbase,f))
                continue
            arc = os.path.join(relbase,f) if relbase else f
            arc = arc.replace('\\','/')
            zf.write(os.path.join(base,f), arc)
print('created', OUT, os.path.getsize(OUT))
