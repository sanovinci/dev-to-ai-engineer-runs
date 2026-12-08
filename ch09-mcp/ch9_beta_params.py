"""ch9_beta_params.py: which parameters client.beta.messages.create has that
client.messages.create does not, on the pinned SDK.

Written 2026-12-08 for Chapter 9's "alongside seven other parameters the stable
method does not carry" (number audit, D6). No API key, no API call: it reads the
two method signatures with inspect.

    python3 scripts/ch9_beta_params.py      (in a venv with anthropic==1.2.0)
"""
import inspect
import sys

import anthropic

client = anthropic.Anthropic(api_key="sk-ant-not-a-real-key")
stable = inspect.signature(client.messages.create).parameters
beta = inspect.signature(client.beta.messages.create).parameters
print(f"anthropic {anthropic.__version__}, Python {sys.version.split()[0]}")
print(f"messages.create: {len(stable)} parameters")
print(f"beta.messages.create: {len(beta)} parameters")
only_beta = sorted(set(beta) - set(stable))
only_stable = sorted(set(stable) - set(beta))
print(f"in beta.messages.create only ({len(only_beta)}): {', '.join(only_beta)}")
print(f"in messages.create only ({len(only_stable)}): {', '.join(only_stable) or '(none)'}")
print(f"mcp_servers in beta only: {'mcp_servers' in only_beta}")
