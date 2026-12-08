from importlib.metadata import version

for p in ["anthropic", "pydantic", "httpx", "fastembed", "onnxruntime",
          "numpy", "tokenizers", "huggingface_hub", "psycopg", "pgvector",
          "mcp"]:
    print(f"  {p:16} {version(p)}")
