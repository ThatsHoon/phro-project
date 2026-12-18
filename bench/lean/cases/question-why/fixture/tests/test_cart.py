from shop.cart import Cart


def test_total_without_discount():
    assert Cart([(100, 1)]).total() == 110
