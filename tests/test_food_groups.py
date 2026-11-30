import pytest

from dispensa.domain.enums import FoodGroup, PantryLocation
from dispensa.domain.food_groups import guess_food_group, usual_location


@pytest.mark.parametrize(
    ("name", "group"),
    [
        ("Paprika affumicata", FoodGroup.SPICES),
        ("cumino", FoodGroup.SPICES),
        ("Sale grosso", FoodGroup.SPICES),
        ("Za'atar", FoodGroup.SPICES),
        ("Semi di finocchio", FoodGroup.SPICES),
        ("Spaghetti", FoodGroup.PASTA),
        ("Orzo", FoodGroup.PASTA),
        ("Orzo perlato", FoodGroup.GRAINS),
        ("Riso Carnaroli", FoodGroup.GRAINS),
        ("Ceci secchi", FoodGroup.LEGUMES),
        ("Farina di ceci", FoodGroup.BAKING),
        ("Passata di pomodoro", FoodGroup.OILS_SAUCES),
        ("Olio extravergine", FoodGroup.OILS_SAUCES),
        ("Tonno in scatola", FoodGroup.TINS_JARS),
        ("Uova", FoodGroup.DAIRY_EGGS),
        ("Parmigiano", FoodGroup.DAIRY_EGGS),
        ("Petto di pollo", FoodGroup.MEAT_FISH),
        ("Spinaci", FoodGroup.FRUIT_VEG),
        ("Peperoni", FoodGroup.FRUIT_VEG),
        ("Peperoncino", FoodGroup.SPICES),
        ("Caffè", FoodGroup.DRINKS),
        ("smoked paprika", FoodGroup.SPICES),
        ("chickpeas", FoodGroup.LEGUMES),
        ("Something odd", FoodGroup.UNKNOWN),
    ],
)
def test_guess_food_group(name: str, group: FoodGroup) -> None:
    """Names in either language land in the group a person would pick."""
    assert guess_food_group(name) is group


def test_usual_location_keeps_perishables_cold() -> None:
    """Perishables default to the fridge; the rest to the cupboard."""
    assert usual_location(FoodGroup.DAIRY_EGGS) is PantryLocation.FRIDGE
    assert usual_location(FoodGroup.FRUIT_VEG) is PantryLocation.FRIDGE
    assert usual_location(FoodGroup.SPICES) is PantryLocation.PANTRY
    assert usual_location(FoodGroup.UNKNOWN) is PantryLocation.UNKNOWN
