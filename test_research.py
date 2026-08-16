import time
import requests
import sys
import json

with open("scratch.txt", "w", encoding="utf-8") as f:
    f.write("Starting...\n")

for _ in range(30):
    try:
        if requests.get("http://localhost:8010/health").status_code == 200:
            break
    except:
        time.sleep(1)
else:
    with open("scratch.txt", "a", encoding="utf-8") as f:
        f.write("Backend failed to start.\n")
    sys.exit(1)

with open("scratch.txt", "a", encoding="utf-8") as f:
    f.write("Backend is up! Starting research request...\n")

try:
    res = requests.post("http://localhost:8010/api/research", json={"topic": "Compare LangGraph, CrewAI and AutoGen for building production multi-agent systems."}, timeout=300)
    with open("scratch.txt", "a", encoding="utf-8") as f:
        if res.ok:
            f.write("\n--- FINAL REPORT ---\n")
            f.write(res.json()["state"]["report"])
        else:
            f.write("FAILED!\n")
            f.write(res.text)
except Exception as e:
    with open("scratch.txt", "a", encoding="utf-8") as f:
        f.write(f"ERROR: {str(e)}\n")
