import argparse

from pyq_pipeline.cli import _parse_roots


def test_parse_roots_accepts_unquoted_path_with_spaces():
    args = argparse.Namespace(roots_raw="/B. E/AI AND APPLICATION", roots=None)

    assert _parse_roots(args) == ("/B. E/AI AND APPLICATION",)


def test_parse_roots_accepts_quoted_multiple_roots():
    args = argparse.Namespace(
        roots_raw='"/B. E/AI AND APPLICATION" "/B. E/OTHER"',
        roots=None,
    )

    assert _parse_roots(args) == ("/B. E/AI AND APPLICATION", "/B. E/OTHER")
