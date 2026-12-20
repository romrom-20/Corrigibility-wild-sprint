#!/usr/bin/env python3
"""Check relative Markdown link targets in tracked project documentation."""
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

root = Path(__file__).resolve().parents[1]
errors = []
for document in [*root.glob('*.md'), *root.glob('docs/**/*.md'),
                 *root.glob('studies/**/*.md'), *root.glob('.github/**/*.md')]:
    for target in re.findall(r'\]\(\s*<?([^\s)>]+)', document.read_text()):
        url = urlsplit(target)
        if url.scheme or url.netloc or not url.path:
            continue
        path = (document.parent / unquote(url.path)).resolve()
        if not path.is_relative_to(root) or not path.exists():
            errors.append(f'{document.relative_to(root)}: missing or outside repository: {target}')
if errors:
    print('\n'.join(errors), file=sys.stderr)
    sys.exit(1)
print('PASS: relative Markdown link paths exist (anchors and external URLs not checked)')
