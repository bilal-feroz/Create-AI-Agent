"""Ask the real model to read made-up messages, several times each, and compare the answers. This costs money.

Uses LLM_API_KEY, or the key or sign-in that the Anthropic SDK finds by itself.

python -m app.agent.extraction.check messages 3          messages that describe a lot or a need
python -m app.agent.extraction.check replies 3           answers to an offer
python -m app.agent.extraction.check photo picture.jpg 3  what it lists from one photo
"""

import base64
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.agent import reply_reader
from app.agent.extraction import live, photo
from app.agent.extraction.draft import Day, Draft
from app.agent.replies import Understanding
from app.config import get_settings
from app.fixtures import canonical as fx
from app.fixtures.examples import EXAMPLES
from app.fixtures.messy import MESSY, Messy
from app.fixtures.replies import REPLIES, SITUATIONS, Reply

# US dollars per million tokens in and out, from the public price list in December 2026.
PRICES = {"claude-sonnet-5-6": (2.0, 10.0), "claude-opus-5-6": (4.0, 20.0)}
AT_ONCE = 8
DAY = Day(fx.START.date(), "Asia/Dubai")
MESSAGES = [*(Messy(example.kind, example.text, facts) for example, facts in EXAMPLES), *MESSY]


def ask_all[Case](cases: list[Case], times: int, read: Callable) -> list[list]:
    """What the model answered to each case, as often as asked. None for an answer that could not be used."""

    def one(case: Case) -> tuple[object, float, float]:
        provider = live.ClaudeProvider(get_settings())
        started = time.perf_counter()
        answer = read(case, provider)
        price_in, price_out = PRICES.get(get_settings().llm_model, (0.0, 0.0))
        cost = (provider.input_tokens * price_in + provider.output_tokens * price_out) / 1e6
        return answer, time.perf_counter() - started, cost

    with ThreadPoolExecutor(AT_ONCE) as pool:
        results = list(pool.map(one, [case for case in cases for _ in range(times)]))
    took, settings = [r[1] for r in results], get_settings()
    print(
        f"{settings.llm_model}, effort {settings.llm_effort}: {len(results)} readings, median "
        f"{statistics.median(took):.1f} s, slowest {max(took):.1f} s, "
        f"USD {sum(r[2] for r in results):.4f} together"
    )
    return [[r[0] for r in results[n * times : (n + 1) * times]] for n in range(len(cases))]


def _same(answers: list[list]) -> int:
    return sum(all(a == group[0] for a in group) for group in answers)


def check_messages(times: int) -> int:
    def read(message: Messy, provider) -> dict | None:
        draft: Draft = live.read(message.kind, message.text, DAY, provider)
        if draft.parser.endswith(":failed"):
            return None
        return {name: f["value"] for name, f in draft.fields.items() if f["value"] is not None}

    answers = ask_all(MESSAGES, times, read)
    right = asked = invented = failed = 0
    for message, group in zip(MESSAGES, answers, strict=True):
        for answer in group:
            if answer is None:
                failed += 1
                continue
            missed = [k for k, v in message.must.items() if answer.get(k) != v]
            extra = [k for k in answer if k not in message.must and k not in message.may]
            asked += len(message.must)
            right += len(message.must) - len(missed)
            invented += len(extra)
            if missed or extra:
                print(f"{message.text[:60]}\n   missed: {missed}, made up: {extra}")
    print(f"{right} of {asked} facts are right, {invented} made up, {failed} messages could not be read")
    print(f"{_same(answers)} of {len(MESSAGES)} messages were read the same way all {times} times")
    return failed


def _wanted(reply: Reply) -> tuple:
    day = SITUATIONS[reply.role].day
    changes = {k: day.at(v) if isinstance(v, str) else v for k, v in reply.changes.items()}
    return (reply.intent, tuple(sorted(changes.items())), reply.topic)


def _got(reply: Reply, read: Understanding) -> tuple:
    changes = {k: r.value for k, r in read.changes.items()}
    return (read.intent, tuple(sorted(changes.items())), read.topic if reply.topic else None)


def check_replies(times: int) -> int:
    def read(reply: Reply, provider) -> tuple | None:
        understood = reply_reader.read(reply.text, SITUATIONS[reply.role], provider)
        return understood and _got(reply, understood)

    answers = ask_all(REPLIES, times, read)
    right = failed = 0
    for reply, group in zip(REPLIES, answers, strict=True):
        for got, often in Counter(group).items():
            if got is None:
                failed += often
            elif got == _wanted(reply):
                right += often
            else:
                intent, changes, topic = got
                print(f"{often}x {reply.role}: {reply.text}\n   read as {intent} {dict(changes)} {topic or ''}")
    print(f"{right} of {len(REPLIES) * times} readings are right, {failed} could not be read")
    print(f"{_same(answers)} of {len(REPLIES)} replies were read the same way all {times} times")
    return failed


def check_photo(path: str, times: int) -> int:
    data = base64.b64encode(Path(path).read_bytes()).decode()
    kind = {".png": "image/png", ".webp": "image/webp"}.get(Path(path).suffix.lower(), "image/jpeg")

    def read(_, provider) -> tuple | None:
        found = photo.read(kind, data, "", DAY, provider)
        if found is None:
            return None
        seen = lambda d: {k: f["value"] for k, f in d.fields.items() if f["value"] is not None}  # noqa: E731
        return tuple(f"{seen(f.draft)} {f.title}" for f in found)

    (group,) = ask_all([path], times, read)
    for answer in group:
        print("\n".join(answer or ["not read"]), end="\n\n")
    return group.count(None)


def main(args: list[str]) -> None:
    what, *rest = args or ["messages"]
    times = int(rest[-1]) if rest and rest[-1].isdigit() else 1
    if what == "photo":
        failed = check_photo(rest[0], times)
    else:
        failed = {"messages": check_messages, "replies": check_replies}[what](times)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
