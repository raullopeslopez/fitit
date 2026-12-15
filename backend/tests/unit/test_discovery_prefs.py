"""Las dos líneas de preferencias de las notas (#425): sólo cuenta la forma fija."""

from app.discovery_prefs import MAX_AVOID, from_notes


def test_no_notes_no_preferences():
    assert from_notes(None).mode is None
    assert from_notes("").avoid == []


def test_mode_ignores_case_accents_and_a_final_dot():
    assert from_notes("SUGERENCIAS: Híbrido.").mode == "hibrido"


def test_the_last_line_wins_and_an_unknown_word_unsets_it():
    assert from_notes("Sugerencias: habitual\nSugerencias: descubrimiento").mode == "descubrimiento"
    assert from_notes("Sugerencias: habitual\nSugerencias: lo que sea").mode is None


def test_a_mode_inside_a_sentence_is_not_chosen():
    assert from_notes("Prefiere sugerencias: habitual, creo").mode is None


def test_avoid_keeps_the_words_as_written():
    assert from_notes("No sugerir: Sardinas, kéfir.").avoid == ["Sardinas", "kéfir"]


def test_avoid_is_capped():
    terms = ", ".join(f"t{i}" for i in range(MAX_AVOID + 5))
    assert len(from_notes(f"No sugerir: {terms}").avoid) == MAX_AVOID
