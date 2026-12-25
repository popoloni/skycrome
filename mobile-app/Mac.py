"""Force Safari mode if Pythonista cannot identify this Mac automatically."""
from pathlib import Path
import runpy


if __name__ == '__main__':
    launcher = runpy.run_path(str(Path(__file__).with_name('main.py')))
    launcher['run'](['--mac'])
