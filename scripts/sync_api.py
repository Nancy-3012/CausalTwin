"""Copy the engine into site/cgt_engine so the Vercel project (root directory: site) is self-contained. Run after any change under src/cgt.
tests/test_service.py fails if the copy is stale.  Command: python scripts/sync_api.py"""
import os, shutil
SRC, DST = "src/cgt", "site/cgt_engine"
FILES = ["__init__.py", "config.py", "greybox.py", "engine.py", "oracle.py", "service.py", "sim/__init__.py", "sim/gearbox.py"]
DATA = ["model.json", "hist.npz", "static_grid.npz"]
shutil.rmtree(DST, ignore_errors=True)
for f in FILES: os.makedirs(os.path.dirname(f"{DST}/{f}") or DST, exist_ok=True); shutil.copy(f"{SRC}/{f}", f"{DST}/{f}")
os.makedirs(f"{DST}/service_data", exist_ok=True)
for f in DATA: shutil.copy(f"{SRC}/service_data/{f}", f"{DST}/service_data/{f}")
print("synced", len(FILES) + len(DATA), "files to", DST)
