import json
from dotenv import load_dotenv
import os
load_dotenv()
DATASET_PATH = os.getenv("DATASET_PATH")

def load_data():
    with open(DATASET_PATH,'r') as f:
        benchmark=json.load(f)
    return benchmark