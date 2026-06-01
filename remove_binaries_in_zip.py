#!/usr/bin/env python3
import sys
import zipfile
import argparse
import tempfile
import shutil
from pathlib import Path

BINARY_EXTS = {
    '.exe', '.dll', '.so', '.dylib', '.bin', '.class', '.pyc', '.o', '.a', '.lib', '.pdb'
}

TEXT_EXTS = {
    '.py', '.md', '.txt', '.json', '.yaml', '.yml', '.csv', '.xml', '.html', '.htm', '.js', '.css', '.ini', '.cfg', '.rst', '.toml'
}


def is_binary(filename: str, data: bytes) -> bool:
    suffix = Path(filename).suffix.lower()
    if suffix in BINARY_EXTS:
        return True
    if suffix in TEXT_EXTS:
        return False
    # Heuristic: try utf-8 decode
    try:
        data.decode('utf-8')
        return False
    except Exception:
        return True


def remove_binaries(zip_path: Path, dry_run: bool = True, verbose: bool = False):
    removed = []
    kept = []
    with zipfile.ZipFile(zip_path, 'r') as zf:
        names = zf.namelist()
        # Create temp zip
        tmpfd, tmpname = tempfile.mkstemp(suffix='.zip')
        Path(tmpname).unlink()
        with zipfile.ZipFile(tmpname, 'w', compression=zipfile.ZIP_DEFLATED) as zout:
            for name in names:
                if name.endswith('/'):
                    # directory entry
                    zout.writestr(name, b'')
                    kept.append(name)
                    continue
                data = zf.read(name)
                if is_binary(name, data):
                    removed.append(name)
                    if verbose:
                        print(f"Removing binary: {name}")
                    continue
                zout.writestr(name, data)
                kept.append(name)

    if dry_run:
        Path(tmpname).unlink(missing_ok=True)
        return removed, kept

    # Replace original
    backup = zip_path.with_suffix(zip_path.suffix + '.bak')
    shutil.move(str(zip_path), str(backup))
    shutil.move(str(tmpname), str(zip_path))
    return removed, kept


def main():
    p = argparse.ArgumentParser(description='Remove binary files from a ZIP archive')
    p.add_argument('zipfile', help='Path to zip file')
    p.add_argument('--yes', '-y', action='store_true', help='Apply changes (not dry-run)')
    p.add_argument('--verbose', '-v', action='store_true')
    args = p.parse_args()
    zip_path = Path(args.zipfile)
    if not zip_path.exists():
        print('ZIP file not found:', zip_path)
        sys.exit(2)
    removed, kept = remove_binaries(zip_path, dry_run=not args.yes, verbose=args.verbose)
    print('Removed files:')
    for r in removed:
        print(' -', r)
    print('\nKept files:')
    for k in kept:
        print(' -', k)
    if args.yes:
        print(f'Updated {zip_path}; backup at {zip_path}.bak')


if __name__ == '__main__':
    main()
