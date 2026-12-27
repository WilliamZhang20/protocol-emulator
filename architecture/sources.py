"""Read the ordered RTL filenames from the Tiny Tapeout submission manifest."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
FILES = re.findall(r'^    - "(\w+\.v)"', (ROOT/'info.yaml').read_text(), re.M)
if not FILES or len(set(FILES)) != len(FILES) or any(not (ROOT/'src'/f).is_file() for f in FILES):
    raise ValueError('invalid RTL file list in info.yaml')

if __name__ == '__main__':
    print(*FILES)
