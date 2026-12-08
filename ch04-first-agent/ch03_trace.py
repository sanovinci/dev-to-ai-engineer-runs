import anthropic, json

client = anthropic.Anthropic()
MODEL = "claude-opus-4-6"

INVENTORY = {
    "KB-01": {"name": "keyboard",  "on_hand": 12, "unit_price": 45.00},
    "MS-02": {"name": "mouse",     "on_hand": 0,  "unit_price": 19.50},
    "HS-03": {"name": "headset",   "on_hand": 7,  "unit_price": 89.00},
    "WC-04": {"name": "webcam",    "on_hand": 3,  "unit_price": 62.00},
}

TOOLS = [{
    "name": "lookup_stock",
    "description": "Return the stock record for one product. "
                   "Accepts a SKU or a product name.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "SKU or product name, e.g. KB-01 or keyboard",
            },
        },
        "required": ["query"],
    },
},
    {"name": "calculate",
     "description": "Evaluate an arithmetic expression. Use for any calculation "
                    "on numbers you have already retrieved.",
     "input_schema": {"type": "object",
        "properties": {"expression": {"type": "string"}},
        "required": ["expression"]}},
]


def lookup_stock(query: str) -> str:
    q = query.strip().upper()
    if q in INVENTORY:
        return json.dumps({"sku": q, **INVENTORY[q]})
    for sku, row in INVENTORY.items():
        if row["name"].upper() == q.rstrip("S"):
            return json.dumps({"sku": sku, **row})
    return f"no record for {query}"


def calculate(expression: str) -> str:
    allowed = set("0123456789+-*/(). ")
    if not set(expression) <= allowed:
        return "unsupported expression"
    # offline only, see Ch 11
    return str(eval(expression, {"__builtins__": {}}, {}))


TOOL_FNS = {"lookup_stock": lookup_stock, "calculate": calculate}

PROMPTS = [
    "How many headsets are in stock?",
    "What is 12 * 45?",
    "What is the total value of the webcams on hand?",
    "Do we have more keyboards or headsets?",
    "What would it cost to bring mice up to 10 units?",
    "What is a good reorder policy for slow-moving items?",
]

MAX_STEPS = 5

for i, q in enumerate(PROMPTS, 1):
    print(f"\n{'=' * 70}")
    print(f"{i}. {q}")
    print("=" * 70)

    messages = [{"role": "user", "content": q}]
    step_count = 0

    for step in range(MAX_STEPS):
        resp = client.messages.create(
            model=MODEL, max_tokens=1024, tools=TOOLS, messages=messages
        )
        step_count += 1
        blocks = [b for b in resp.content if b.type == "tool_use"]

        if blocks:
            for b in blocks:
                print(f"  step {step + 1}: CALL {b.name}({b.input})")
        else:
            print(f"  step {step + 1}: no tool call")

        if resp.stop_reason != "tool_use":
            break

        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for b in blocks:
            out = TOOL_FNS[b.name](**b.input)
            print(f"           -> {out}")
            results.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": out})
        messages.append({"role": "user", "content": results})

    final = "".join(b.text for b in resp.content if b.type == "text").strip()
    print(f"\n  steps: {step_count}   stop_reason: {resp.stop_reason}")
    print(f"  ANSWER: {final}")