"""Ask the real model to read the made-up messages and compare the answers. This costs money.

Uses LLM_API_KEY, or the key or sign-in that the Anthropic SDK finds by itself.

python -m app.agent.extraction.check              messages that describe a lot or a need
python -m app.agent.extraction.check replies 3    answers to an offer, each read 3 times
"""

import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from app.agent import reply_reader
from app.agent.extraction import live
from app.agent.extraction.draft import Day
from app.agent.replies import Understanding
from app.config import get_settings
from app.fixtures import canonical as fx
from app.fixtures.examples import EXAMPLES
from app.fixtures.replies import REPLIES, SITUATIONS, Reply

# US dollars per million tokens in and out, from the public price list in December 2026.
PRICES = {"claude-sonnet-5-6": (2.0, 10.0), "claude-opus-5-6": (4.0, 20.0)}
AT_ONCE = 8


def cost(provider: live.ClaudeProvider) -> float:
    price_in, price_out = PRICES.get(get_settings().llm_model, (0.0, 0.0))
    return (provider.input_tokens * price_in + provider.output_tokens * price_out) / 1e6


def check_messages() -> int:
    settings = get_settings()
    day = Day(fx.START.date(), "Asia/Dubai")
    right = asked = failed = 0
    for example, expected in EXAMPLES:
        provider = live.ClaudeProvider(settings)
        started = time.perf_counter()
        draft = live.read(example.kind, example.text, day, provider)
        took = time.perf_counter() - started
        wrong = [k for k, v in expected.items() if draft.fields[k]["value"] != v]
        failed += draft.parser.endswith(":failed")
        right, asked = right + len(expected) - len(wrong), asked + len(expected)
        parts = [
            f"{example.kind} {example.language}: {len(expected) - len(wrong)} of {len(expected)} facts",
            f"{took:.1f} s",
            f"{provider.input_tokens} tokens in and {provider.output_tokens} out",
            f"USD {cost(provider):.4f}" if settings.llm_model in PRICES else "price not known",
            draft.parser,
        ]
        if wrong:
            parts.append(f"missing or different: {' '.join(wrong)}")
        print(", ".join(parts))
    print(f"{right} of {asked} facts match, {failed} of {len(EXAMPLES)} messages could not be read")
    return failed


def _wanted(reply: Reply) -> tuple:
    day = SITUATIONS[reply.role].day
    changes = {k: day.at(v) if isinstance(v, str) else v for k, v in reply.changes.items()}
    return (reply.intent, tuple(sorted(changes.items())), reply.topic)


def _got(reply: Reply, read: Understanding) -> tuple:
    changes = {k: r.value for k, r in read.changes.items()}
    return (read.intent, tuple(sorted(changes.items())), read.topic if reply.topic else None)


def check_replies(times: int) -> int:
    def ask(reply: Reply):
        provider = live.ClaudeProvider(get_settings())
        started = time.perf_counter()
        read = reply_reader.read(reply.text, SITUATIONS[reply.role], provider)
        return read and _got(reply, read), time.perf_counter() - started, cost(provider)

    with ThreadPoolExecutor(AT_ONCE) as pool:
        answers = list(pool.map(ask, [r for r in REPLIES for _ in range(times)]))
    right = failed = steady = 0
    for n, reply in enumerate(REPLIES):
        got = Counter(a[0] for a in answers[n * times : (n + 1) * times])
        failed += got.pop(None, 0)
        right += got[_wanted(reply)]
        steady += len([1 for count in got.values() if count]) == 1
        for other in got:
            if other != _wanted(reply) and got[other]:
                print(f"{got[other]}x different: {reply.role}: {reply.text}\n   {_plain(other)}")
    took, paid = [a[1] for a in answers], sum(a[2] for a in answers)
    print(f"{right} of {len(answers)} readings are right, {failed} could not be read")
    print(f"{steady} of {len(REPLIES)} replies were read the same way all {times} times")
    print(f"median {statistics.median(took):.1f} s, slowest {max(took):.1f} s, USD {paid:.2f} together")
    return failed


def _plain(answer: tuple) -> str:
    intent, changes, topic = answer
    return " ".join([str(intent), *(f"{k}={v}" for k, v in changes), *([str(topic)] if topic else [])])


def main(args: list[str]) -> None:
    failed = check_replies(int(args[1]) if len(args) > 1 else 1) if args[:1] == ["replies"] else check_messages()
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
