import pytest

from scholar_crawler.cli import parse_args


def test_cli_requires_query_and_limit_arguments() -> None:
    with pytest.raises(SystemExit):
        parse_args([])


def test_cli_accepts_documented_arguments() -> None:
    config = parse_args([
        "--query",
        '"digital learning materials"',
        "--limit",
        "25",
        "--format",
        "both",
        "--output-dir",
        "runs/demo",
        "--log-level",
        "debug",
    ])
    assert config.limit == 25
    assert config.results_format == "both"
    assert str(config.output_dir) == "runs/demo"
    assert config.log_level == "DEBUG"


def test_cli_rejects_invalid_limit() -> None:
    with pytest.raises(ValueError):
        parse_args(["--query", '"education"', "--limit", "0"])


def test_cli_supports_repeated_query_arguments() -> None:
    config = parse_args([
        "--query",
        '"education"',
        "--query",
        '"giáo dục"',
        "--limit",
        "5",
    ])
    assert config.queries == ['"education"', '"giáo dục"']
def test_cli_supports_manual_observe_flag() -> None:
    config = parse_args([
        "--query",
        '"education"',
        "--limit",
        "5",
        "--manual-observe",
    ])
    assert config.manual_observe is True


def test_cli_supports_skip_flag() -> None:
    config = parse_args([
        "--query",
        '"education"',
        "--limit",
        "5",
        "--skip",
        "10",
    ])
    assert config.skip == 10
