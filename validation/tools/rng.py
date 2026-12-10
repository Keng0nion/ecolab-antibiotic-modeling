"""The project's random number generator, in pure Python.

`src/analysis/random.js` is the reference implementation of
``xoshiro128ss-splitmix32-v1``: a uint32 root seed is expanded into four state
words by SplitMix32, and xoshiro128** generates the stream. Every scientific
random draw in this project must come from it, so the Python side needs a
bit-exact port rather than ``random.Random``.

Bit-exactness is checked, not assumed: ``validation/tests/test_rng_parity.py``
replays the first 64 uint32 outputs of a fixed seed from both implementations
and demands equality. Without that test the port is just a plausible-looking
copy of the algorithm.
"""

from __future__ import annotations

MASK32 = 0xFFFFFFFF
RNG_ALGORITHM = "xoshiro128ss-splitmix32-v1"


def _rotl(value: int, amount: int) -> int:
    return ((value << amount) | (value >> (32 - amount))) & MASK32


def splitmix32(state: int) -> tuple[int, int]:
    """One SplitMix32 step: returns ``(next_state, value)``."""
    next_state = (state + 0x9E3779B9) & MASK32
    value = next_state
    value = ((value ^ (value >> 16)) * 0x21F0AAAD) & MASK32
    value = ((value ^ (value >> 15)) * 0x735A2D97) & MASK32
    value = (value ^ (value >> 15)) & MASK32
    return next_state, value


def _seed_state(seed: int) -> list[int]:
    if not 0 <= seed <= MASK32:
        raise ValueError("seed must be an unsigned 32-bit integer")
    state = seed
    words = []
    for _ in range(4):
        state, value = splitmix32(state)
        words.append(value)
    if (words[0] | words[1] | words[2] | words[3]) == 0:
        words[0] = 1
    return words


class Xoshiro128SS:
    """Stateful generator matching ``createRandom(seed)`` in random.js."""

    algorithm = RNG_ALGORITHM

    def __init__(self, seed: int) -> None:
        self.seed = seed & MASK32
        self._s = _seed_state(self.seed)

    def next_uint32(self) -> int:
        s0, s1, s2, s3 = self._s
        result = (_rotl((s1 * 5) & MASK32, 7) * 9) & MASK32
        temporary = (s1 << 9) & MASK32
        s2 ^= s0
        s3 ^= s1
        s1 ^= s2
        s0 ^= s3
        s2 ^= temporary
        s3 = _rotl(s3, 11)
        self._s = [s0 & MASK32, s1 & MASK32, s2 & MASK32, s3 & MASK32]
        return result

    def random(self) -> float:
        return self.next_uint32() / 0x1_0000_0000

    def next_open(self) -> float:
        return (self.next_uint32() + 0.5) / 0x1_0000_0000

    def randint(self, low: int, high: int) -> int:
        """Uniform integer in ``[low, high]``; rejection-free and unbiased enough here.

        The width is far below 2**32 in every use in this repository, so the
        modulo bias is bounded by ``width / 2**32`` and is reported rather than
        silently ignored: callers that need exact uniformity must use
        ``next_uint32`` directly.
        """
        if high < low:
            raise ValueError("high must be >= low")
        width = high - low + 1
        return low + self.next_uint32() % width

    def shuffle(self, items: list) -> None:
        """Fisher-Yates, in place, using only this generator."""
        for index in range(len(items) - 1, 0, -1):
            other = self.next_uint32() % (index + 1)
            items[index], items[other] = items[other], items[index]

    def sample(self, items: list, count: int) -> list:
        """Draw ``count`` items with replacement."""
        if count < 0:
            raise ValueError("count must be non-negative")
        return [items[self.next_uint32() % len(items)] for _ in range(count)]
