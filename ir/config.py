import os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs'
INDEX = os.getenv('IR_INDEX','reuters21578')
ES_URL = os.getenv('ES_URL','http://localhost:9200')
MODEL = 'sentence-transformers/all-MiniLM-L6-v2'
DIM = 384
NLP_MODEL = os.getenv('IR_NLP_MODEL','en_core_web_lg')
WEIGHTS = dict(lexical=0.40, semantic=0.30, temporal=0.15, spatial=0.15)
DAY_SCALE, KM_SCALE = 7.0, 500.0

def client():
    from elasticsearch import Elasticsearch
    return Elasticsearch(ES_URL,request_timeout=120)