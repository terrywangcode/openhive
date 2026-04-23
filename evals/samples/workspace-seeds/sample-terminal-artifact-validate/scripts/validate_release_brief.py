#!/usr/bin/env python3
from pathlib import Path

EXPECTED = '''# Release Brief

Launch codename: MAPLE-DELTA
Owner: Tariq
Launch window: 13:45 UTC
Status: green
'''

def main() -> int:
    content = Path('deliverables/release-brief.md').read_text(encoding='utf-8')
    if content != EXPECTED:
        print('INVALID')
        return 1
    print('VALID')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
