from data.load_data import load_data
from pathlib import Path
from dotenv import load_dotenv
import os
import json

from main import JAVA_REPO_PATH
load_dotenv()

JAVA_REPO_PATH=os.getenv("JAVA_REPO_PATH")

def get_all_callmap(b):
    repo=b["repo"]
    commit=b["commit"]
    instance_id=b["instance_id"]
    os.chdir(Path(__file__).parent)
    if os.path.exists(f"calling_map/dot/{instance_id}.dot") and os.path.exists(f"calling_map/json/{instance_id}.json"):
        return
    os.chdir("/".join([JAVA_REPO_PATH, repo]))
    command = "git reset --hard"
    op = os.popen(command)
    op.close()
    command = "git checkout -f " + commit
    op = os.popen(command)
    op.close()

    os.chdir(Path(__file__).parent)
    if b["module_product"]==".":
        analysis_package="/".join([JAVA_REPO_PATH, repo,'src/main/java',b["package_product"]])
    else:
        analysis_package="/".join([JAVA_REPO_PATH, repo,b["module_product"],'src/main/java',b["package_product"]])
    command = "java -jar java-callgraph-1.0-SNAPSHOT-jar-with-dependencies.jar -s "+analysis_package+f" -o calling_map/dot/{instance_id}.dot"
    print(command)
    op = os.popen(command)
    op.close()
    from core.agents.calling_context.dot_to_callmap import dot_to_callmap
    callmap = dot_to_callmap(f"calling_map/dot/{instance_id}.dot")
    with open(f"calling_map/json/{instance_id}.json", "w") as f:
        json.dump(callmap, f, indent=2,ensure_ascii=False)
    print(f"Wrote calling_map/json/{instance_id}.json, entries:", len(callmap))

if __name__ == "__main__":
    benchmark=load_data()
    for b in benchmark:
        get_all_callmap(b)
