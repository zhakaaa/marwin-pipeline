"""Copy Airflow task logs of the DAG into logs_proof/ as readable text."""
import json, os, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = os.path.join(ROOT, "airflow_home", "logs", "dag_id=marwin_products_pipeline")
dst = os.path.join(ROOT, "logs_proof")
os.makedirs(dst, exist_ok=True)

for run_dir in sorted(glob.glob(os.path.join(src, "run_id=*"))):
    run_id = os.path.basename(run_dir)[len("run_id="):]
    lines = [f"DAG marwin_products_pipeline | run {run_id}", "=" * 80]
    for task in ("scrape", "clean", "load"):
        for log_file in sorted(glob.glob(os.path.join(run_dir, f"task_id={task}", "attempt=*.log"))):
            lines += ["", f"----- task: {task} | {os.path.basename(log_file)} -----"]
            for raw in open(log_file, encoding="utf-8"):
                try:
                    r = json.loads(raw)
                except json.JSONDecodeError:
                    lines.append(raw.rstrip()); continue
                lines.append(f"{r.get('timestamp','')[:19]} {r.get('level','').upper():7} "
                             f"{r.get('logger','')}: {r.get('event','')}")
    name = run_id.replace(":", "-").replace("+", "_")
    text = "\n".join(lines) + "\n"
    # hide the local machine path (and user name) in the published logs
    text = text.replace(ROOT, "<project>").replace(os.path.expanduser("~"), "~")
    with open(os.path.join(dst, f"{name}.log"), "w", encoding="utf-8") as f:
        f.write(text)
    print("written", name)
