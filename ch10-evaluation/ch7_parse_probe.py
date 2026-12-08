"""Ch 7 probe: client.messages.parse -- what output_format accepts, what
ParsedMessage exposes, and what a malformed response does.

Three parts:
  A. output_format acceptance. Local only: TypeAdapter + the SDK's own
     transform_schema, no network. Prints the schema actually sent.
  B. One real call per accepted type. Prints the ParsedMessage surface.
  C. Malformed responses. Two real ones (truncation via max_tokens, and a
     constraint the transform drops) and two local ones (parse_response
     driven directly on hand-built Messages).

Everything that touches the network is labelled REAL CALL.
"""
import dataclasses
import json
import os
import sys
from typing import Any, Optional

import anthropic
import pydantic
from anthropic.lib._parse._response import parse_response
from anthropic.lib._parse._transform import transform_schema
from anthropic.types import Message, TextBlock, Usage
from pydantic import BaseModel, Field, TypeAdapter
from typing_extensions import TypedDict

MODEL = os.environ.get("CH7_MODEL", "claude-opus-5")
PROMPT = "Extract vendor and total: ACME Corp, $412.50"

client = anthropic.Anthropic()


def rule(title):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


print("python           :", sys.version.split()[0])
print("anthropic        :", anthropic.__version__)
print("pydantic         :", pydantic.VERSION)
print("model            :", MODEL)
print("prompt           :", PROMPT)


# ---------------------------------------------------------------- A ----
class Invoice(BaseModel):
    vendor: str
    total: float


class InvoiceTD(TypedDict):
    vendor: str
    total: float


@dataclasses.dataclass
class InvoiceDC:
    vendor: str
    total: float


RAW_SCHEMA = {
    "type": "object",
    "properties": {"vendor": {"type": "string"}, "total": {"type": "number"}},
    "required": ["vendor", "total"],
}

CANDIDATES = [
    ("pydantic BaseModel", Invoice),
    ("TypedDict", InvoiceTD),
    ("dataclass", InvoiceDC),
    ("list[BaseModel]", list[Invoice]),
    ("bare str", str),
    ("dict schema (not a type)", RAW_SCHEMA),
]

rule("A. What output_format accepts (local: TypeAdapter + transform_schema)")
for label, candidate in CANDIDATES:
    print(f"\n--- {label} ---")
    # This mirrors messages.parse() exactly: Mapping is rejected up front,
    # everything else goes through TypeAdapter.json_schema().
    from collections.abc import Mapping

    if isinstance(candidate, Mapping):
        print("  REJECTED by parse(): TypeError, `output_format` must be a type;")
        print("  pass a schema dict as output_config={'format': ...} instead")
        continue
    try:
        schema = TypeAdapter(candidate).json_schema()
    except Exception as e:
        print(f"  TypeAdapter FAILED: {type(e).__name__}: {e}")
        continue
    try:
        sent = transform_schema(schema)
    except Exception as e:
        print(f"  transform_schema FAILED: {type(e).__name__}: {e}")
        continue
    print("  pydantic schema :", json.dumps(schema, sort_keys=True))
    print("  schema sent     :", json.dumps(sent, sort_keys=True))


# ---------------------------------------------------------------- B ----
rule("B. REAL CALLS: one per accepted type, and the ParsedMessage surface")
for label, candidate in [
    ("pydantic BaseModel", Invoice),
    ("TypedDict", InvoiceTD),
    ("list[BaseModel]", list[Invoice]),
]:
    print(f"\n--- REAL CALL, output_format={label} ---")
    try:
        r = client.messages.parse(
            model=MODEL,
            max_tokens=1024,
            thinking={"type": "disabled"},
            messages=[{"role": "user", "content": PROMPT}],
            output_format=candidate,
        )
    except Exception as e:
        print(f"  RAISED {type(e).__name__}: {e}")
        continue
    print("  type(r)                :", type(r).__name__)
    print("  r.stop_reason          :", r.stop_reason)
    print("  r.usage                :", r.usage.input_tokens, "in /",
          r.usage.output_tokens, "out")
    print("  [b.type for b in r.content]:", [b.type for b in r.content])
    print("  r.content[0].text      :", repr(r.content[0].text))
    print("  r.parsed_output        :", repr(r.parsed_output))
    print("  type(r.parsed_output)  :", type(r.parsed_output))
    print("  r.content[0].parsed_output is r.parsed_output:",
          r.content[0].parsed_output is r.parsed_output)

rule("B2. ParsedMessage vs Message: what the subclass adds")
print("  ParsedMessage bases    :", [b.__name__ for b in
                                     anthropic.types.ParsedMessage.__bases__])
print("  attrs on ParsedMessage not on Message:",
      sorted(set(dir(anthropic.types.ParsedMessage)) - set(dir(Message))))
print("  attrs on ParsedTextBlock not on TextBlock:",
      sorted(set(dir(anthropic.types.ParsedTextBlock)) - set(dir(TextBlock))))


# ---------------------------------------------------------------- C ----
rule("C1. REAL CALL: malformed by truncation (max_tokens=16)")
try:
    r = client.messages.parse(
        model=MODEL,
        max_tokens=16,
        thinking={"type": "disabled"},
        messages=[{"role": "user", "content": PROMPT +
                   " Include a one-paragraph note about the vendor."}],
        output_format=Invoice,
    )
    print("  NO RAISE. r.parsed_output =", repr(r.parsed_output))
    print("  stop_reason =", r.stop_reason)
except Exception as e:
    print(f"  RAISED {type(e).__name__}")
    print("  str(e):")
    for line in str(e).splitlines():
        print("   ", line)
    if isinstance(e, pydantic.ValidationError):
        print("  e.errors():", json.dumps(e.errors(), default=str))
    print("  has .response/.message attr:",
          hasattr(e, "response"), hasattr(e, "message"))

rule("C1b. REAL CALL: same request through create() + output_config, to see "
     "the bytes parse() choked on")
try:
    raw = client.messages.create(
        model=MODEL,
        max_tokens=16,
        thinking={"type": "disabled"},
        messages=[{"role": "user", "content": PROMPT +
                   " Include a one-paragraph note about the vendor."}],
        output_config={"format": {"type": "json_schema",
                                  "schema": transform_schema(Invoice)}},
    )
    print("  stop_reason :", raw.stop_reason)
    print("  usage       :", raw.usage.input_tokens, "in /",
          raw.usage.output_tokens, "out")
    print("  content     :", [(b.type, repr(getattr(b, 'text', None)))
                              for b in raw.content])
except Exception as e:
    print(f"  RAISED {type(e).__name__}: {e}")


class StrictInvoice(BaseModel):
    # `pattern` is not a keyword the API's schema accepts. transform_schema
    # drops it from the enforced schema and appends it to the description as
    # a hint. Pydantic still enforces it on the way back.
    vendor: str = Field(pattern=r"^ACME-[0-9]{4}$")
    total: float


rule("C2. REAL CALL: a constraint the transform drops (pattern)")
print("  schema sent:", json.dumps(transform_schema(StrictInvoice),
                                   sort_keys=True))
try:
    r = client.messages.parse(
        model=MODEL,
        max_tokens=1024,
        thinking={"type": "disabled"},
        messages=[{"role": "user", "content": PROMPT}],
        output_format=StrictInvoice,
    )
    print("  NO RAISE. r.parsed_output =", repr(r.parsed_output))
except Exception as e:
    print(f"  RAISED {type(e).__name__}")
    for line in str(e).splitlines():
        print("   ", line)


def fake_message(text: str) -> Message:
    return Message(
        id="msg_local", type="message", role="assistant", model=MODEL,
        content=[TextBlock(type="text", text=text, citations=None)],
        stop_reason="end_turn", stop_sequence=None,
        usage=Usage(input_tokens=0, output_tokens=0,
                    cache_creation_input_tokens=None,
                    cache_read_input_tokens=None,
                    server_tool_use=None, service_tier=None),
    )


rule("C3. LOCAL: parse_response() driven directly, no network")
for label, text in [
    ("truncated JSON", '{"vendor": "ACME Corp", "tot'),
    ("not JSON at all", "The vendor is ACME Corp and the total is $412.50."),
    ("valid JSON, wrong shape", '{"supplier": "ACME Corp"}'),
    ("valid JSON, right shape", '{"vendor": "ACME Corp", "total": 412.5}'),
]:
    print(f"\n--- {label}: {text!r} ---")
    try:
        out = parse_response(response=fake_message(text), output_format=Invoice)
        print("  returned:", type(out).__name__, "parsed_output =",
              repr(out.parsed_output))
    except Exception as e:
        print(f"  RAISED {type(e).__name__}")
        for line in str(e).splitlines():
            print("   ", line)

rule("C4. LOCAL: a response with no text block at all")
msg = Message(
    id="msg_local2", type="message", role="assistant", model=MODEL,
    content=[], stop_reason="max_tokens", stop_sequence=None,
    usage=Usage(input_tokens=0, output_tokens=0,
                cache_creation_input_tokens=None, cache_read_input_tokens=None,
                server_tool_use=None, service_tier=None),
)
out = parse_response(response=msg, output_format=Invoice)
print("  returned:", type(out).__name__, "parsed_output =",
      repr(out.parsed_output), "-- no raise")
