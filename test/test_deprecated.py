"""The deprecated decorator leaves the warning filters of the caller alone."""

import warnings

import pytest

from pylsl.util import deprecated


@deprecated("use something else")
def _old_function():
    return 42


def test_error_filter_of_the_caller_applies():
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        with pytest.raises(DeprecationWarning, match="_old_function"):
            _old_function()


def test_calling_a_deprecated_function_keeps_the_filters():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        before = list(warnings.filters)
        assert _old_function() == 42
        assert warnings.filters == before


def test_warning_is_attributed_to_the_caller():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", DeprecationWarning)
        _old_function()
    assert len(caught) == 1
    assert caught[0].filename == __file__
