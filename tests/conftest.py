import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ("common", "menu-api", "order-api", "kitchen-worker"):
    path = os.path.join(ROOT, "lambda", sub)
    if path not in sys.path:
        sys.path.insert(0, path)
