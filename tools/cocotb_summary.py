"""Summarize completed cocotb suites, preserving failures and incomplete runs."""
import os
from pathlib import Path
import sys
from xml.etree import ElementTree


def summarize(paths, report):
    print('| Suite | Passed | Failed | Skipped |', file=report)
    print('|---|---:|---:|---:|', file=report)
    success = True
    for path in paths:
        if not path.is_file():
            print(f'| {path.stem} | no report | — | — |', file=report)
            success = False
            continue
        cases = ElementTree.parse(path).findall('.//testcase')
        failed = sum(any(c.find(tag) is not None for tag in ('failure', 'error')) for c in cases)
        skipped = sum(c.find('skipped') is not None for c in cases)
        passed = len(cases) - failed - skipped
        print(f'| {path.stem} | {passed} | {failed} | {skipped} |', file=report)
        success &= failed == 0 and passed > 0
    return success


if __name__ == '__main__':
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as output:
        ok = summarize(map(Path, sys.argv[1:]), output)
    # If a simulator step already failed, report what ran without adding
    # a second failure for suites that were never started.
    sys.exit(int(not ok and os.environ.get('JOB_STATUS') == 'success'))
