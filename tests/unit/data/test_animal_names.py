from bot.data.fun.animal import ANIMAL_EMOJIS, ANIMAL_NAMES, ANIMAL_WIKIPEDIA_TITLES


def test_every_animal_has_a_name_and_an_emoji():
    animals = set(ANIMAL_WIKIPEDIA_TITLES)

    assert set(ANIMAL_NAMES) == animals
    assert set(ANIMAL_EMOJIS) == animals
    assert all(ANIMAL_NAMES.values())
    assert all(ANIMAL_EMOJIS.values())
