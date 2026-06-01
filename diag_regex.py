import re
text = 'Edit file.py to print updated text.'
print('TEXT:', text)
patterns = {
    'm': r"to print\s+[\'\"]([^\'\"]+)[\'\"]",
    'm2': r"print\s*(?:['\"])?([^\n]+?)(?:['\"])?",
    'm3': r"to print\s+(.+)",
}
for name, pat in patterns.items():
    m = re.search(pat, text, re.IGNORECASE)
    print(name, '->', m.group(1) if m else None)
