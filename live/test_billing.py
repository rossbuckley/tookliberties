from billing import total


def test_total():
    assert total(100, 5) == 105
