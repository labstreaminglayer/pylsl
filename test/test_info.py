import hashlib
import os
import socket
import subprocess
import sys

import numpy as np
import pytest

import pylsl

_has_reset_uid = hasattr(pylsl.info.lib, "lsl_reset_uid")


def test_get_channel_labels_skips_other_elements():
    info = pylsl.StreamInfo("T", "EEG", 2, 250, "float32", "src")
    channels = info.desc().append_child("channels")
    channels.append_child("channel").append_child_value("label", "Fp1")
    channels.append_child_value("reference", "Cz")
    channels.append_child("channel").append_child_value("label", "Fp2")

    assert info.get_channel_labels() == ["Fp1", "Fp2"]


def test_set_channel_labels_only_updates_and_prunes_channels():
    info = pylsl.StreamInfo("T", "EEG", 2, 250, "float32", "src")
    channels = info.desc().append_child("channels")
    channels.append_child("channel").append_child_value("type", "EEG")
    channels.append_child_value("reference", "Cz")
    channels.append_child("channel").append_child_value("type", "EOG")
    channels.append_child("channel").append_child_value("label", "extra")
    channels.append_child_value("montage", "10-20")

    info.set_channel_labels(["F3", "VEOG"])

    assert channels.child_value("reference") == "Cz"
    assert channels.child("reference").child("label").empty()
    assert channels.child_value("montage") == "10-20"
    assert info.get_channel_types() == ["EEG", "EOG"]
    assert info.get_channel_labels() == ["F3", "VEOG"]


def test_info_src_id():
    name = "TestName"
    strm_type = "TestType"
    chans = 32
    srate = 1000.0
    fmt = pylsl.cf_float32

    info = pylsl.StreamInfo(
        name=name,
        type=strm_type,
        channel_count=chans,
        nominal_srate=srate,
        channel_format=fmt,
        source_id=None,
    )
    key = repr((name, strm_type, chans, srate, int(fmt), socket.gethostname()))
    expected_src_id = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    assert info.source_id() == expected_src_id

    # Augment info with desc
    info.desc().append_child_value("manufacturer", "pytest")
    chns = info.desc().append_child("channels")
    for chan_ix in range(1, chans + 1):
        ch = chns.append_child("channel")
        ch.append_child_value("label", f"Ch{chan_ix}")

    outlet = pylsl.StreamOutlet(info)
    outlet_info = outlet.get_info()

    assert outlet_info.source_id() == expected_src_id
    out_desc = outlet_info.desc()
    assert out_desc.child_value("manufacturer") == "pytest"
    assert outlet_info.get_channel_labels() == [
        f"Ch{chan_ix}" for chan_ix in range(1, chans + 1)
    ]


@pytest.mark.parametrize("name", ["manufacturer", b"manufacturer"])
def test_remove_child_by_name(name):
    info = pylsl.StreamInfo("T", source_id="src")
    desc = info.desc()
    desc.append_child_value("manufacturer", "pytest")
    desc.append_child_value("model", "m1")
    desc.remove_child(name)
    assert desc.child("manufacturer").empty()
    assert desc.child_value("model") == "m1"


def _source_id_in_new_process(hash_seed):
    code = (
        "import pylsl;"
        "print(pylsl.StreamInfo('N', 'T', 4, 100, pylsl.cf_float32).source_id())"
    )
    env = dict(os.environ, PYTHONHASHSEED=str(hash_seed))
    out = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True
    )
    assert out.returncode == 0, out.stderr
    return out.stdout.splitlines()[-1]


def test_default_source_id_is_the_same_in_every_process_on_the_same_host():
    ids = {_source_id_in_new_process(seed) for seed in (1, 2)}
    assert len(ids) == 1


def test_default_source_id_distinguishes_hostnames(monkeypatch):
    monkeypatch.setattr(pylsl.info, "gethostname", lambda: "lab-host-a", raising=False)
    first = pylsl.StreamInfo("N", "T", 4, 100, pylsl.cf_float32).source_id()

    monkeypatch.setattr(pylsl.info, "gethostname", lambda: "lab-host-b", raising=False)
    second = pylsl.StreamInfo("N", "T", 4, 100, pylsl.cf_float32).source_id()

    assert first != second


@pytest.mark.parametrize("source_id", ["instrument-42", ""])
def test_explicit_source_id_does_not_use_hostname(monkeypatch, source_id):
    def unexpected_hostname_lookup():
        pytest.fail("Explicit source ids do not require a hostname")

    monkeypatch.setattr(
        pylsl.info, "gethostname", unexpected_hostname_lookup, raising=False
    )
    assert pylsl.StreamInfo(source_id=source_id).source_id() == source_id


def test_default_source_id_ignores_int_or_float_spelling_of_the_rate():
    a = pylsl.StreamInfo("N", "T", 4, 100, pylsl.cf_float32)
    b = pylsl.StreamInfo("N", "T", 4, 100.0, pylsl.cf_float32)
    assert a.source_id() == b.source_id()


def test_default_source_id_ignores_str_subclasses_and_numpy_values():
    a = pylsl.StreamInfo("N", "T", 4, 100, pylsl.cf_float32)
    b = pylsl.StreamInfo(
        np.str_("N"), np.str_("T"), 4, np.float64(100.0), pylsl.cf_float32
    )
    assert a.source_id() == b.source_id()


@pytest.mark.skipif(
    not _has_reset_uid, reason="requires liblsl >= 1.18.0 (lsl_reset_uid)"
)
def test_reset_uid_generates_new_uid():
    info = pylsl.StreamInfo("T", "EEG", 4, 100, pylsl.cf_float32, source_id="src")
    # A locally-constructed info has no UID until reset (or until bound to an outlet).
    assert info.uid() == ""
    new_uid = info.reset_uid()
    assert new_uid != ""
    assert info.uid() == new_uid
    # A second reset yields a different value.
    assert info.reset_uid() != new_uid


@pytest.mark.skipif(
    _has_reset_uid, reason="only relevant when liblsl lacks lsl_reset_uid"
)
def test_reset_uid_raises_when_unavailable():
    info = pylsl.StreamInfo("T", "EEG", 4, 100, pylsl.cf_float32, source_id="src")
    with pytest.raises(NotImplementedError):
        info.reset_uid()
