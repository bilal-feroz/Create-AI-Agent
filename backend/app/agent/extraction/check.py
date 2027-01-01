"""Ask the real model to read the example messages and compare the answers. Uses LLM_API_KEY and costs money.

python -m app.agent.extraction.check
"""

import sys
import time

from app.agent.extraction import live
from app.agent.extraction.draft import Day
from app.config import get_settings
from app.fixtures import canonical as fx
from app.fixtures.examples import EXAMPLES

# US dollars per million tokens in and out, from the public price list in December 2026.
PRICES = {"claude-opus-5-6": (4.0, 20.0)}


def main() -> None:
    settings = get_settings()
    if not settings.llm_api_key:
        sys.exit("Set LLM_API_KEY first")
    day = Day(fx.START.date(), "Asia/Dubai")
    price_in, price_out = PRICES.get(settings.llm_model, (0.0, 0.0))
    right = asked = failed = 0
    for example, expected in EXAMPLES:
        provider = live.ClaudeProvider(settings)
        started = time.perf_counter()
        draft = live.read(example.kind, example.text, day, provider)
        took = time.perf_counter() - started
        wrong = [k for k, v in expected.items() if draft.fields[k]["value"] != v]
        failed += draft.parser.endswith(":failed")
        right, asked = right + len(expected) - len(wrong), asked + len(expected)
        cost = (provider.input_tokens * price_in + provider.output_tokens * price_out) / 1e6
        parts = [
            f"{example.kind} {example.language}: {len(expected) - len(wrong)} of {len(expected)} facts",
            f"{took:.1f} s",
            f"{provider.input_tokens} tokens in and {provider.output_tokens} out",
            f"USD {cost:.4f}" if price_in else "price not known",
            draft.parser,
        ]
        if wrong:
            parts.append(f"missing or different: {' '.join(wrong)}")
        print(", ".join(parts))
    print(f"{right} of {asked} facts match, {failed} of {len(EXAMPLES)} messages could not be read")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
