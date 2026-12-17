"""String streams carry length-delimited blobs. Outlets accept str or bytes-like
values; inlets return decoded str by default or raw bytes with as_numpy=True.
See issue #54."""

import time
import uuid

import numpy as np
import pytest

import pylsl

# Payloads that break C-string handling: embedded NULs, invalid UTF-8, empty.
BLOBS = [
    [b"\x00\x01\x02", b"plain"],
    [b"", b"\xff\xfe\xfd\x00\x00tail"],
    [bytes(range(256)), b"\x00"],
]


def _pair(channel_count=2, **inlet_kw):
    sid = "blob_" + uuid.uuid4().hex[:8]
    info = pylsl.StreamInfo(sid, "Blob", channel_count, 0, pylsl.cf_string, sid)
    outlet = pylsl.StreamOutlet(info)
    found = pylsl.resolve_byprop("source_id", sid, timeout=5)
    assert found
    inlet = pylsl.StreamInlet(found[0], **inlet_kw)
    inlet.open_stream(timeout=5)
    time.sleep(0.3)
    return outlet, inlet


def _one(inlet, **kw):
    deadline = time.time() + 5
    sample, ts = None, None
    while ts is None and time.time() < deadline:
        sample, ts = inlet.pull_sample(timeout=1.0, **kw)
    assert ts is not None
    return sample


def _collect(inlet, n, **kw):
    out, ts = [], []
    deadline = time.time() + 5
    while len(out) < n and time.time() < deadline:
        c, t = inlet.pull_chunk(timeout=1.0, **kw)
        out.extend(c)
        ts.extend(t)
    return out, ts


@pytest.mark.parametrize("blob", BLOBS, ids=["nul", "nonutf8", "allbytes"])
def test_sample_roundtrip_as_numpy_returns_raw_bytes(blob):
    outlet, inlet = _pair(as_numpy=True)
    outlet.push_sample(blob)
    sample = _one(inlet)
    assert isinstance(sample, np.ndarray) and sample.dtype == object
    assert sample.tolist() == blob


def test_sample_default_decodes_and_preserves_nul():
    outlet, inlet = _pair()
    outlet.push_sample(["ab\x00cd", "é"])
    assert _one(inlet) == ["ab\x00cd", "é"]
    outlet.push_sample([b"ab\x00cd", b"\xc3\xa9"])  # bytes in, str out
    assert _one(inlet) == ["ab\x00cd", "é"]


def test_push_sample_accepts_bytearray_and_memoryview():
    outlet, inlet = _pair(as_numpy=True)
    outlet.push_sample([bytearray(b"\x00ab"), memoryview(b"cd\x00")])
    assert _one(inlet).tolist() == [b"\x00ab", b"cd\x00"]


def test_chunk_roundtrip_nested_and_flat():
    outlet, inlet = _pair()
    outlet.push_chunk(BLOBS)
    got, ts = _collect(inlet, len(BLOBS), as_numpy=True)
    assert [list(r) for r in got] == BLOBS
    assert len(ts) == len(BLOBS)
    outlet.push_chunk([v for row in BLOBS for v in row])
    got, _ = _collect(inlet, len(BLOBS), as_numpy=True)
    assert [list(r) for r in got] == BLOBS


def test_chunk_mixed_str_and_bytes_with_per_sample_timestamps():
    outlet, inlet = _pair(as_numpy=True)
    rows = [["text", b"\x00\x00"], [b"", "é"], ["\x00", b"\xff"]]
    stamps = [1000.0, 1001.0, 1002.0]
    outlet.push_chunk(rows, timestamp=stamps)
    got, ts = _collect(inlet, len(rows))
    assert [list(r) for r in got] == [
        [b"text", b"\x00\x00"],
        [b"", b"\xc3\xa9"],
        [b"\x00", b"\xff"],
    ]
    assert np.allclose(np.diff(ts), np.diff(stamps), atol=1e-3)


def test_per_call_as_numpy_overrides_inlet_default():
    outlet, inlet = _pair(as_numpy=True)
    outlet.push_chunk([["x", "y"]])
    got, ts = _collect(inlet, 1, as_numpy=False)
    assert got == [["x", "y"]] and isinstance(ts, list)


def test_non_utf8_bytes_with_default_decoding_raises():
    outlet, inlet = _pair()
    outlet.push_sample([b"\xff", b"ok"])
    with pytest.raises(UnicodeDecodeError):
        _one(inlet)


def test_string_pull_frees_every_slot(monkeypatch):
    freed = []
    monkeypatch.setattr(pylsl.inlet, "_destroy_string_array", None)
    monkeypatch.setattr(pylsl.inlet.lib, "lsl_destroy_string", freed.append)
    outlet, inlet = _pair()
    outlet.push_sample(["\x00", "\x00\x00"])
    _one(inlet)
    assert len(freed) == 2 and all(freed)
    freed.clear()
    outlet.push_chunk(BLOBS)
    _collect(inlet, len(BLOBS), max_samples=4, as_numpy=True)
    assert freed and len(freed) % 2 == 0


ROWS = [["a", "b"], ["c", "d"], ["e", "f"], ["g", "h"]]


@pytest.mark.parametrize(
    "make",
    [
        lambda: ROWS,
        lambda: [tuple(r) for r in ROWS],
        lambda: np.array(ROWS),
        lambda: np.array(ROWS, dtype=object),
        lambda: [np.array(r) for r in ROWS],
        lambda: [np.array(r, dtype=object) for r in ROWS],
        lambda: np.array([[v.encode() for v in r] for r in ROWS]),
        lambda: [v for r in ROWS for v in r],
    ],
    ids=[
        "list_of_lists",
        "list_of_tuples",
        "str_array",
        "object_array",
        "list_of_str_arrays",
        "list_of_object_arrays",
        "bytes_array",
        "flat",
    ],
)
def test_push_chunk_row_containers_arrive_as_the_same_rows(make):
    outlet, inlet = _pair()
    outlet.push_chunk(make())
    got, _ = _collect(inlet, len(ROWS))
    assert got == ROWS


def test_push_chunk_object_array_of_bytes_keeps_blobs():
    outlet, inlet = _pair(as_numpy=True)
    outlet.push_chunk(np.array(BLOBS[:2], dtype=object))
    got, _ = _collect(inlet, 2)
    assert [list(r) for r in got] == BLOBS[:2]


def test_push_chunk_column_array_on_one_channel_stream():
    outlet, inlet = _pair(channel_count=1)
    outlet.push_chunk(np.array([["a"], ["b"], ["c"]]))
    got, _ = _collect(inlet, 3)
    assert got == [["a"], ["b"], ["c"]]


def test_push_chunk_relays_a_pulled_numpy_chunk():
    outlet, inlet = _pair(as_numpy=True)
    relay_outlet, relay_inlet = _pair()
    outlet.push_chunk(ROWS)
    chunk, _ = _collect(inlet, len(ROWS), as_numpy=True)
    relay_outlet.push_chunk(np.asarray(chunk))
    got, _ = _collect(relay_inlet, len(ROWS))
    assert got == ROWS


def test_push_chunk_uint8_rows_are_blobs_on_one_channel_stream():
    outlet, inlet = _pair(channel_count=1, as_numpy=True)
    frames = np.frombuffer(bytes(range(12)), np.uint8).reshape(3, 4)
    outlet.push_chunk(frames)
    got, _ = _collect(inlet, 3)
    assert [r[0] for r in got] == [bytes(f) for f in frames]


def test_push_chunk_empty_text_array_sends_nothing():
    outlet, _ = _pair()
    outlet.push_chunk(np.empty((0, 3), dtype=str))


@pytest.mark.parametrize("shape", [(2, 3), (3, 1), (2, 2, 2)])
def test_push_chunk_array_with_wrong_shape_raises(shape):
    outlet, _ = _pair()
    with pytest.raises(ValueError, match="number of channels"):
        outlet.push_chunk(np.full(shape, "a"))
