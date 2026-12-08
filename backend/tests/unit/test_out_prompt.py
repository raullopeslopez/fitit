"""El prompt de «Comer fuera» dice que lo frito ya trae su grasa (2026-12-08).

Decirlo no basta —lo hace cumplir `cooking.fat_left_out`—, pero un prompt que
pide aceite para todo lo frito hace que Fitit tenga que quitarlo cada vez."""

from app.gemini import ACEITE_NO, ACEITE_SI, OUT_PROMPT


def test_with_oil_the_prompt_says_fried_food_already_has_its_frying_fat():
    assert "frito" in ACEITE_SI
    assert "no añadas aceite" in ACEITE_SI


def test_the_prompt_carries_the_oil_rule():
    assert OUT_PROMPT.replace("{aceite}", ACEITE_SI).count(ACEITE_SI) == 1
    assert "no añadas" in ACEITE_NO
