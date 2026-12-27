import pytest

from bot.composition.container import Container, UnavailableError


class Engine:
    def __init__(self, power: int) -> None:
        self.power = power


class Radio:
    pass


class Car:
    def __init__(
        self, engine: Engine, radio: Radio | None, color: str = 'black', **extras: str
    ) -> None:
        self.engine = engine
        self.radio = radio
        self.color = color
        self.extras = extras


class TestBuild:
    def test_gives_the_known_instances(self):
        engine, radio = Engine(1), Radio()

        car = Container({Engine: engine, Radio: radio}, {}).build(Car)

        assert (car.engine, car.radio, car.color, car.extras) == (engine, radio, 'black', {})

    def test_builds_what_it_does_not_know(self):
        car = Container({Radio: None}, {'power': 90, 'color': 'red'}).build(Car)

        assert (car.engine.power, car.radio, car.color) == (90, None, 'red')

    def test_refuses_when_what_it_needs_is_off(self):
        container = Container({Engine: None, Radio: None}, {})

        with pytest.raises(UnavailableError, match='engine'):
            container.build(Car)

    def test_a_value_nobody_gave_is_a_mistake(self):
        container = Container({Radio: None}, {})

        with pytest.raises(TypeError, match='power'):
            container.build(Car)
