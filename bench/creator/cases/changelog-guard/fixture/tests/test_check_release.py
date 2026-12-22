from scripts import check_release


def test_version_reads_pyproject():
    assert check_release.version()
