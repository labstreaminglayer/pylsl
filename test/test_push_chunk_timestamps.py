"""push_chunk takes one time stamp per sample when it is given a list."""

import time
import uuid

import numpy as np
import pytest

import pylsl

FORMATS = {
    "float32": (pylsl.cf_float32, lambda n: np.zeros((n, 2), dtype=np.float32)),
    "string": (pylsl.cf_string, lambda n: [["a", "b"]] * n),
}


def _outlet(fmt):
    sid = "ts_" + uuid.uuid4().hex[:8]
    info = pylsl.StreamInfo(sid, "Test", 2, 0, fmt, sid)
    return pylsl.StreamOutlet(info), sid


@pytest.mark.parametrize("name", FORMATS)
@pytest.mark.parametrize("delta", [-2, -1, 1, 5])
def test_timestamp_list_of_wrong_length_raises(name, delta):
    fmt, make = FORMATS[name]
    outlet, _ = _outlet(fmt)
    n = 4
    with pytest.raises(ValueError, match="one value per sample"):
        outlet.push_chunk(make(n), timestamp=[10.0 + i for i in range(n + delta)])


@pytest.mark.parametrize("name", FORMATS)
def test_timestamp_list_of_equal_length_is_delivered(name):
    fmt, make = FORMATS[name]
    outlet, sid = _outlet(fmt)
    found = pylsl.resolve_byprop("source_id", sid, timeout=5)
    assert found
    inlet = pylsl.StreamInlet(found[0])
    inlet.open_stream(timeout=5)
    time.sleep(0.3)
    stamps = [1000.0, 1001.0, 1002.5]
    outlet.push_chunk(make(3), timestamp=stamps)
    got = []
    deadline = time.time() + 5
    while len(got) < 3 and time.time() < deadline:
        _, ts = inlet.pull_chunk(timeout=1.0)
        got.extend(ts)
    assert np.allclose(np.diff(got), np.diff(stamps), atol=1e-3)
