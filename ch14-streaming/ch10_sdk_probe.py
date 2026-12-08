"""
ch10_sdk_probe.py

Gap 4 for Chapter 10. Records the streaming and async surface of the installed
anthropic SDK by inspection, not by documentation.

No API key. No network. No model call. It constructs clients with a dummy key
and reads signatures and attributes off them.

Run:
    python ch10_sdk_probe.py | tee runs/ch10-sdk-probe-$(date +%F).txt

Everything is probed by name lookup rather than assumed to exist. An absent
name prints as ABSENT and the script keeps going. That is the point: the
report should be able to say a thing is not there.
"""

import datetime
import inspect
import platform
import sys

SEP = "=" * 72
SUB = "-" * 72


def head(title):
    print()
    print(SEP)
    print(title)
    print(SEP)


def sub(title):
    print()
    print(SUB)
    print(title)
    print(SUB)


def show_sig(label, obj):
    """Print a callable's signature, or say why it could not be read."""
    if obj is None:
        print(f"{label}: ABSENT")
        return
    try:
        print(f"{label}: {inspect.signature(obj)}")
    except (TypeError, ValueError) as exc:
        print(f"{label}: signature unreadable ({type(exc).__name__}: {exc})")


def probe(label, owner, name):
    """Return getattr(owner, name) or None, printing presence either way."""
    obj = getattr(owner, name, None)
    print(f"{label}.{name}: {'present' if obj is not None else 'ABSENT'}")
    return obj


def class_mark(cls, attr):
    """Presence of attr on a class, without calling a bare annotation absent.

    A name declared as `name: T` in the class body and assigned in __init__
    creates no class attribute, so getattr(cls, name) misses it while every
    instance has it. That was erratum 33: text_stream read as ABSENT on all
    four stream classes. Report that case separately instead of as ABSENT.
    """
    if getattr(cls, attr, None) is not None:
        return "present"
    for k in inspect.getmro(cls):
        ann = vars(k).get("__annotations__", {})
        if attr in ann:
            return (f"not a class attribute; declared as an instance annotation "
                    f"`{attr}: {ann[attr]}` on {k.__name__}, so present on instances "
                    f"that assign it")
    return "ABSENT"


def public_names(obj):
    return sorted(n for n in dir(obj) if not n.startswith("_"))


# ---------------------------------------------------------------- environment

head("ENVIRONMENT")
print(f"date_utc          : {datetime.datetime.now(datetime.timezone.utc).isoformat()}")
print(f"python            : {sys.version.split()[0]}")
print(f"platform          : {platform.platform()}")
print(f"machine           : {platform.machine()}")

try:
    import anthropic
except ImportError as exc:
    print(f"anthropic         : NOT INSTALLED ({exc})")
    sys.exit(1)

print(f"anthropic.__file__: {getattr(anthropic, '__file__', 'unknown')}")
print(f"anthropic version : {getattr(anthropic, '__version__', 'no __version__ attribute')}")

try:
    from importlib.metadata import version as _pkg_version

    print(f"dist version      : {_pkg_version('anthropic')}")
except Exception as exc:  # noqa: BLE001
    print(f"dist version      : unreadable ({type(exc).__name__}: {exc})")

try:
    import httpx

    print(f"httpx version     : {httpx.__version__}")
except ImportError:
    print("httpx version     : ABSENT")


# ------------------------------------------------------------- top-level names

head("TOP-LEVEL NAMES ON `anthropic`")

for name in ("Anthropic", "AsyncAnthropic", "Client", "AsyncClient"):
    probe("anthropic", anthropic, name)

print()
print("all public names on `anthropic`:")
for n in public_names(anthropic):
    print(f"  {n}")


# ------------------------------------------------------------- sync client

head("SYNC: client.messages")

DUMMY = "sk-ant-not-a-real-key-probe-only"

Anthropic = getattr(anthropic, "Anthropic", None)
if Anthropic is None:
    print("anthropic.Anthropic ABSENT; cannot continue with the sync probe.")
    client = None
else:
    show_sig("Anthropic.__init__", Anthropic.__init__)
    client = Anthropic(api_key=DUMMY)
    messages = client.messages

    print()
    print("public names on client.messages:")
    for n in public_names(messages):
        print(f"  {n}")

    sub("create")
    create = probe("client.messages", messages, "create")
    show_sig("client.messages.create", create)
    if create is not None:
        params = inspect.signature(create).parameters
        print(f"has `stream` parameter: {'stream' in params}")
        if "stream" in params:
            print(f"  stream annotation : {params['stream'].annotation}")
            print(f"  stream default    : {params['stream'].default}")

    sub("stream")
    stream = probe("client.messages", messages, "stream")
    show_sig("client.messages.stream", stream)
    if stream is not None:
        print()
        print("return annotation:")
        try:
            print(f"  {inspect.signature(stream).return_annotation}")
        except Exception as exc:  # noqa: BLE001
            print(f"  unreadable ({type(exc).__name__}: {exc})")
        print()
        print("stream() source file and line:")
        try:
            print(f"  {inspect.getsourcefile(stream)}:{inspect.getsourcelines(stream)[1]}")
        except Exception as exc:  # noqa: BLE001
            print(f"  unreadable ({type(exc).__name__}: {exc})")

    sub("parse (Ch 7 baseline, re-recorded here for the same-version check)")
    parse = probe("client.messages", messages, "parse")
    show_sig("client.messages.parse", parse)

    sub("count_tokens (Ch 6 baseline, same reason)")
    count_tokens = probe("client.messages", messages, "count_tokens")
    show_sig("client.messages.count_tokens", count_tokens)


# ------------------------------------------------- the stream manager objects

head("THE OBJECTS STREAMING RETURNS")

# The manager and the stream are usually two different classes: one returned by
# .stream(), one yielded by its __enter__. Probe both without assuming names.

streaming_mod = None
for modname in ("anthropic.lib.streaming", "anthropic.lib.streaming._messages"):
    try:
        streaming_mod = __import__(modname, fromlist=["*"])
        print(f"imported: {modname}")
        break
    except ImportError as exc:
        print(f"{modname}: not importable ({exc})")

if streaming_mod is not None:
    print()
    print(f"public names on {streaming_mod.__name__}:")
    for n in public_names(streaming_mod):
        print(f"  {n}")

    for cls_name in (
        "MessageStream",
        "MessageStreamManager",
        "AsyncMessageStream",
        "AsyncMessageStreamManager",
    ):
        cls = getattr(streaming_mod, cls_name, None)
        sub(cls_name)
        if cls is None:
            print("ABSENT")
            continue
        print("public names:")
        for n in public_names(cls):
            print(f"  {n}")
        print()
        # The four questions the chapter actually needs answered.
        for attr in (
            "text_stream",
            "get_final_message",
            "until_done",
            "current_message_snapshot",
            "close",
            "__enter__",
            "__exit__",
            "__aenter__",
            "__aexit__",
            "__iter__",
            "__aiter__",
        ):
            member = getattr(cls, attr, None)
            mark = class_mark(cls, attr)
            print(f"  {cls_name}.{attr}: {mark}")
            if member is not None and callable(member):
                show_sig(f"    signature", member)


# ------------------------------------------------------------- event types

head("EVENT TYPES")

# Raw wire events, then any SDK-synthesized events layered on top. The chapter
# depends on knowing which of these two families the reader iterates.

try:
    import anthropic.types as atypes

    raw = [n for n in public_names(atypes) if n.startswith("Raw")]
    print("Raw* names on anthropic.types:")
    for n in raw:
        print(f"  {n}")
    if not raw:
        print("  none found")

    print()
    print("names on anthropic.types containing 'Event':")
    for n in public_names(atypes):
        if "Event" in n and not n.startswith("Raw"):
            print(f"  {n}")

    # stop_reason location. The whole chapter hinges on this.
    sub("where stop_reason lives")
    for tname in ("RawMessageDeltaEvent", "MessageDeltaEvent"):
        t = getattr(atypes, tname, None)
        if t is None:
            print(f"{tname}: ABSENT")
            continue
        fields = getattr(t, "model_fields", None)
        print(f"{tname} fields: {list(fields) if fields else 'no model_fields'}")
        delta = fields.get("delta") if fields else None
        if delta is not None:
            print(f"  delta annotation: {delta.annotation}")
            inner = getattr(delta.annotation, "model_fields", None)
            if inner:
                print(f"  delta fields    : {list(inner)}")

    sub("usage on the delta event, cumulative or not")
    t = getattr(atypes, "RawMessageDeltaEvent", None)
    if t is not None and getattr(t, "model_fields", None):
        print(f"RawMessageDeltaEvent has `usage` field: {'usage' in t.model_fields}")

    sub("input_json_delta")
    for tname in ("InputJSONDelta", "InputJsonDelta", "RawContentBlockDeltaEvent"):
        t = getattr(atypes, tname, None)
        if t is None:
            print(f"{tname}: ABSENT")
            continue
        fields = getattr(t, "model_fields", None)
        print(f"{tname} fields: {list(fields) if fields else 'no model_fields'}")

except ImportError as exc:
    print(f"anthropic.types not importable ({exc})")


# ------------------------------------------------------------- async client

head("ASYNC")

AsyncAnthropic = getattr(anthropic, "AsyncAnthropic", None)
if AsyncAnthropic is None:
    print("anthropic.AsyncAnthropic: ABSENT. The async half of the chapter has no API.")
else:
    show_sig("AsyncAnthropic.__init__", AsyncAnthropic.__init__)
    aclient = AsyncAnthropic(api_key=DUMMY)
    amessages = aclient.messages

    print()
    print("public names on AsyncAnthropic().messages:")
    for n in public_names(amessages):
        print(f"  {n}")

    sub("async create / stream")
    acreate = probe("async messages", amessages, "create")
    show_sig("async messages.create", acreate)
    astream = probe("async messages", amessages, "stream")
    show_sig("async messages.stream", astream)

    if astream is not None:
        print()
        print(f"stream is a coroutine function: {inspect.iscoroutinefunction(astream)}")
        try:
            print(f"return annotation: {inspect.signature(astream).return_annotation}")
        except Exception as exc:  # noqa: BLE001
            print(f"return annotation unreadable ({type(exc).__name__}: {exc})")

    sub("timeouts, because a streamed loop holds a connection")
    for attr in ("timeout", "max_retries"):
        print(f"AsyncAnthropic().{attr}: {getattr(aclient, attr, 'ABSENT')}")

if client is not None:
    for attr in ("timeout", "max_retries"):
        print(f"Anthropic().{attr}: {getattr(client, attr, 'ABSENT')}")


# ------------------------------------------------------------- cancellation

head("CANCELLATION SURFACE (Arm 3 depends on this existing)")

# Arm 3 abandons a stream mid-flight. Whether that is expressible depends on
# whether the stream object exposes a close, and whether leaving the context
# manager early is supported rather than merely tolerated.

if streaming_mod is not None:
    for cls_name in ("MessageStream", "AsyncMessageStream"):
        cls = getattr(streaming_mod, cls_name, None)
        if cls is None:
            print(f"{cls_name}: ABSENT")
            continue
        for attr in ("close", "aclose", "response"):
            print(f"{cls_name}.{attr}: {class_mark(cls, attr)}")

print()
print("Probe complete. Nothing above required a key or a call.")
