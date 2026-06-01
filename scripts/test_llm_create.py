import time
import sys
from pathlib import Path

# Ensure project root is on sys.path so local modules can be imported
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import aider_bridge
from file_resolver import create_file

print('launching aider...')
aider_bridge.launch_aider()
# Give aider a moment
time.sleep(2)
print('requesting create...')
res = create_file('Create a simple temperature converter file')
print('create_file returned:', res)
# wait to allow aider to finish
time.sleep(2)
print('done')
