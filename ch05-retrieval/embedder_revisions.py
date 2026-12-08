"""Record the upstream revision history of the book's embedding model.

The book requests `sentence-transformers/all-MiniLM-L6-v2` from fastembed,
which resolves to the Hugging Face repo qdrant/all-MiniLM-L6-v2-onnx and
downloads whatever `main` points at. This prints the repo's commit list and,
for each revision named on the command line, the sha256 of model.onnx and
the truncation and padding settings in tokenizer.json, so a reader can see
which files a given run actually embedded with.

Usage: python scripts/embedder_revisions.py REV [REV ...]
"""
import hashlib
import json
import sys
from datetime import datetime, timezone

from huggingface_hub import HfApi, hf_hub_download
import huggingface_hub

REPO = "qdrant/all-MiniLM-L6-v2-onnx"


def main(revs):
    api = HfApi()
    print(f"utc: {datetime.now(timezone.utc).isoformat()}")
    print(f"repo: {REPO}   huggingface_hub {huggingface_hub.__version__}")
    print()
    print("COMMITS (newest first)")
    for c in api.list_repo_commits(REPO):
        print(f"  {c.commit_id}  {c.created_at.isoformat()}  {c.title}")
    for rev in revs:
        print()
        print(f"REVISION {rev}")
        onnx = hf_hub_download(REPO, "model.onnx", revision=rev)
        print(f"  model.onnx sha256: {hashlib.sha256(open(onnx, 'rb').read()).hexdigest()}")
        tok = json.load(open(hf_hub_download(REPO, "tokenizer.json", revision=rev)))
        print(f"  tokenizer.json truncation: {json.dumps(tok.get('truncation'))}")
        print(f"  tokenizer.json padding:    {json.dumps(tok.get('padding'))}")
        cfg = json.load(open(hf_hub_download(REPO, "tokenizer_config.json", revision=rev)))
        print(f"  tokenizer_config model_max_length: {cfg.get('model_max_length')}")


if __name__ == "__main__":
    main(sys.argv[1:])
