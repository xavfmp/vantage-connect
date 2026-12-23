# SPDX-License-Identifier: 0BSD
import asyncio

from vantage_connect.state import LiveState


async def test_current_none_until_update():
    s = LiveState()
    assert s.current() is None
    s.update({"temp_out_c": 1.0}, at=100.0)
    obs, age = s.current(now=102.5)
    assert obs == {"temp_out_c": 1.0}
    assert age == 2.5


async def test_subscriber_receives_updates():
    s = LiveState()
    sub = s.subscribe()
    s.update({"a": 1}, at=1.0)
    assert await asyncio.wait_for(sub.__anext__(), 1) == {"a": 1}


async def test_slow_subscriber_does_not_block_updates():
    s = LiveState(queue_size=2)
    s.subscribe()
    for i in range(10):
        s.update({"i": i}, at=float(i))  # must not raise nor block
    assert s.current(now=9.0)[0] == {"i": 9}
