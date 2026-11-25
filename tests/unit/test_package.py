from copiloto_clinico_ia import __version__


def test_package__installed__exposes_version() -> None:
    assert __version__ == "0.1.0"
