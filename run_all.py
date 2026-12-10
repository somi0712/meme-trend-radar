"""00~08 노트북을 순서대로 실행한다 (커널 "l.l.m" = llm_env). 한 번의 실행은 한 번의 새 수집 세션이다.

사용: python run_all.py            # 새 세션으로 00 부터
      python run_all.py 04 <RUN_ID> # 같은 수집 세션을 이어서 04 부터 (재수집하지 않음)
"""
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError

ROOT = Path(__file__).resolve().parent
start = sys.argv[1] if len(sys.argv) > 1 else "00"
run_id = sys.argv[2] if len(sys.argv) > 2 else datetime.now().strftime("%Y%m%d-%H%M%S")
os.environ["MEMETA_RUN_ID"] = run_id
print("RUN_ID", run_id, flush=True)
for path in sorted(ROOT.glob("0*.ipynb")):
    if path.name[:2] < start:
        continue
    nb = nbformat.read(path, 4)
    t0 = time.time()
    print(f"▶ {path.name}", flush=True)

    def progress(cell, cell_index, **_):
        print(f"   [{path.name[:2]}] cell {cell_index} {time.time() - t0:.0f}s", flush=True)
        nbformat.write(nb, path)          # 중간에 끊겨도 지금까지의 출력은 남는다

    client = NotebookClient(nb, timeout=None, kernel_name="llm_env", resources={"metadata": {"path": str(ROOT)}},
                            on_cell_execute=progress)
    try:
        client.execute()
    except CellExecutionError as error:
        nbformat.write(nb, path)
        print(f"✖ {path.name} 실패\n{str(error)[-3000:]}", flush=True)
        sys.exit(1)
    nbformat.write(nb, path)
    print(f"✔ {path.name} {time.time() - t0:.0f}초", flush=True)
print("ALL DONE", flush=True)
