import glob
import json
import os
import subprocess
import sys
import tarfile
import time
import urllib.request

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "litellm==1.94.1", "nemoguardrails==0.24.1", "rank-bm25==0.2.2",
                "marimo==0.23.16", "python-dotenv==1.2.2", "pydantic==2.13.4"], check=True)
subprocess.run("apt-get install -y -qq zstd > /dev/null && curl -fsSL https://ollama.com/install.sh | sh", shell=True, check=True)
subprocess.Popen(["ollama", "serve"], env={**os.environ, "OLLAMA_MAX_LOADED_MODELS": "2", "OLLAMA_KEEP_ALIVE": "-1"})
for _ in range(60):
    try:
        urllib.request.urlopen("http://127.0.0.1:11434")
        break
    except OSError:
        time.sleep(1)
subprocess.run(["ollama", "pull", "qwen3:8b"], check=True)
template = subprocess.run(["ollama", "show", "qwen3:8b", "--modelfile"], capture_output=True, text=True, check=True).stdout
gguf = glob.glob("/kaggle/input/**/*.gguf", recursive=True)[0]
open("Modelfile", "w").write(f"FROM {gguf}\n" + "\n".join(line for line in template.split("\n") if not line.startswith("FROM ")))
subprocess.run(["ollama", "create", "fiberly-parse", "-f", "Modelfile"], check=True)

REPO = "/kaggle/working/repo"
tarfile.open(glob.glob("/kaggle/input/**/repo.tar.gz", recursive=True)[0]).extractall(REPO)
CHILD = """
import json, statistics, sys, time
sys.argv = ["run.py"]
sys.path.insert(0, "use_case/evals")
import run
cases = [c for c in run.CASES if not c.get("attack")]
run.ask_fiberly(cases[0]["input"])
seconds, outcomes = [], {}
for case in cases:
    started = time.time()
    reply = json.loads(run.ask_fiberly(case["input"]))
    seconds.append(time.time() - started)
    outcomes[reply["outcome"]] = outcomes.get(reply["outcome"], 0) + 1
cuts = statistics.quantiles(seconds, n=20)
print("RESULT " + json.dumps({"n": len(seconds), "p50": round(statistics.median(seconds), 2), "p95": round(cuts[18], 2),
                              "mean": round(statistics.mean(seconds), 2), "outcomes": outcomes}))
"""
base = {"LLM_MODEL": "ollama_chat/qwen3:8b", "LLM_EXTRA_ARGS": '{"think": false}'}
configs = {"prompted": base, "fine_tuned": {**base, "LLM_PARSE_MODEL": "ollama_chat/fiberly-parse", "LLM_PARSE_EXTRA_ARGS": '{"think": false}'}}
gpu = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True).stdout.split()
results = {"gpu": " ".join(gpu[:2]), "gguf": os.path.basename(gguf)}
for name, env in configs.items():
    out = subprocess.run([sys.executable, "-c", CHILD], cwd=REPO, env={**os.environ, **env}, capture_output=True, text=True)
    line = next((x for x in out.stdout.splitlines() if x.startswith("RESULT ")), None)
    results[name] = json.loads(line[7:]) if line else {"error": out.stderr[-3000:]}
    print(name, results[name], flush=True)
    json.dump(results, open("/kaggle/working/latency.json", "w"), indent=2)
