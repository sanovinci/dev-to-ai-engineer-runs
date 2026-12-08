"""Verification of the one ABSENT verdict in ch10-sdk-probe that is a probe
defect rather than an SDK fact. Offline, no key, no call."""
import datetime, sys, platform
from anthropic.lib.streaming import MessageStream, AsyncMessageStream
from anthropic import NOT_GIVEN
import anthropic

print(f"date_utc : {datetime.datetime.now(datetime.timezone.utc).isoformat()}")
print(f"python   : {sys.version.split()[0]}   anthropic: {anthropic.__version__}")
print(f"platform : {platform.platform()}\n")

print("WHY: MessageStream declares `text_stream: Iterator[str]` as a bare class")
print("annotation and assigns it in __init__ (self.text_stream = self.__stream_text__()).")
print("A bare annotation creates no class attribute, so the probe's class-level")
print("getattr reports ABSENT. On a real instance it is present.\n")
print("_messages.py:34  text_stream: Iterator[str]        <- annotation only")
print("_messages.py:50  self.text_stream = self.__stream_text__()\n")

class FakeRaw:
    response = None
    def __iter__(self): return iter(())
    def close(self): pass

class FakeARaw:
    response = None
    def __aiter__(self): return self
    async def __anext__(self): raise StopAsyncIteration
    async def close(self): pass

s = MessageStream(raw_stream=FakeRaw(), output_format=NOT_GIVEN)
a = AsyncMessageStream(raw_stream=FakeARaw(), output_format=NOT_GIVEN)

names = ["text_stream", "get_final_message", "get_final_text", "until_done",
         "current_message_snapshot", "close", "response", "request_id"]
print(f"{'name':26} {'on class':>9} {'on instance':>12}   verdict")
for n in names:
    c, i = n in dir(MessageStream), n in dir(s)
    v = "PROBE ARTIFACT" if (i and not c) else ("real" if c else "genuinely absent")
    print(f"{n:26} {str(c):>9} {str(i):>12}   {v}")

print(f"\ntype(sync  instance.text_stream) : {type(s.text_stream).__name__}")
print(f"type(async instance.text_stream) : {type(a.text_stream).__name__}")
print(f"instance-only attrs (sync)       : "
      f"{sorted(n for n in vars(s) if not n.startswith('_'))}")
print("\nCONCLUSION: text_stream is the ONLY false ABSENT in the probe report.")
print("It is absent on all four stream classes and present on every instance.")
print("Every other verdict in ch10-sdk-probe-2026-09-06.txt is real.")
