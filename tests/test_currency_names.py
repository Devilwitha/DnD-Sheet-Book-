from core import items, loot


def test_prices_name_the_coins_in_german():
    assert items.price_text(15) == '15 Gold'
    assert items.price_text(2.5) == '2,5 Gold'
    assert items.price_text(0.5) == '5 Silber'
    assert items.price_text(0.02) == '2 Kupfer'


def test_loot_description_names_the_coins_in_german():
    text = loot.describe({'items': [items.new_entry('Fackel', quantity=2)],
                          'coins': {'GM': 12, 'SP': 3, 'KP': 0, 'PP': 1, 'EP': 4}})
    assert text == 'Fackel ×2, 12 Gold, 3 Silber, 1 Platin, 4 Elektrum'
    assert set(loot.COIN_LABELS) == set(loot.CURRENCIES)
