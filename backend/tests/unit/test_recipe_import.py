"""Las piezas puras de importar recetas: enlaces y JSON-LD, sin red."""

import json
import logging

import httpx
import pytest

from app import recipe_import
from app.recipe_import import (
    ImportFailed,
    has_ingredient_section,
    is_recipe_text,
    links_in,
    normalize,
)
from app.recipe_page import read_recipe_details

CANONICAL = "https://www.youtube.com/watch?v=PHUDLyNWtIA"


@pytest.mark.parametrize(
    "url",
    [
        "https://youtube.com/shorts/PHUDLyNWtIA?is=abc",
        "https://www.youtube.com/watch?v=PHUDLyNWtIA&t=12s",
        "https://youtu.be/PHUDLyNWtIA?si=Zx81kq",
        "https://m.youtube.com/shorts/PHUDLyNWtIA",
        "youtu.be/PHUDLyNWtIA",
        "https://www.youtube.com/embed/PHUDLyNWtIA",
        "https://music.youtube.com/watch?v=PHUDLyNWtIA&feature=share",
    ],
)
def test_every_link_of_a_video_is_the_same_video(url):
    source = normalize(url)
    assert (source.kind, source.video_id, source.canonical_url) == (
        "youtube",
        "PHUDLyNWtIA",
        CANONICAL,
    )


@pytest.mark.parametrize(
    "url", ["esto no es un enlace", "ftp://x.com/r", "https://www.youtube.com/@canal", ""]
)
def test_what_is_not_a_recipe_link(url):
    with pytest.raises(ImportFailed) as failed:
        normalize(url)
    assert failed.value.code == "INVALID_URL"


def test_a_web_page_loses_its_fragment_and_tracking():
    source = normalize("https://Blog.example.com/receta?utm_source=yt&p=2#comments")
    assert source.kind == "web"
    assert source.canonical_url == "https://blog.example.com/receta?p=2"
    assert source.url == "https://Blog.example.com/receta?utm_source=yt&p=2"


def test_links_skip_social_networks_shops_and_affiliates():
    description = (
        "Receta: https://blog.example.com/a. Sígueme https://www.instagram.com/x "
        "sartén https://amzn.to/3abc y https://blog.example.com/a otra vez "
        "(https://otra.example.org/b)"
    )
    assert links_in(description) == ["https://blog.example.com/a", "https://otra.example.org/b"]


def test_extra_domains_can_be_skipped_without_code(monkeypatch):
    monkeypatch.setenv("RECIPE_IMPORT_SKIP_DOMAINS", "otra.example.org")
    assert links_in("https://otra.example.org/b https://blog.example.com/a") == [
        "https://blog.example.com/a"
    ]


def test_an_ingredient_section():
    assert has_ingredient_section("INGREDIENTES\nArroz")
    assert has_ingredient_section("- arroz\n- pollo\n- caldo")
    assert not has_ingredient_section("Qué rico 😋 #shorts")


def test_hashtags_are_not_recipe_text():
    assert not is_recipe_text("#ramen #receta #shorts @canal https://x.com/a")


def test_recipe_details_from_a_graph_with_sections_and_a_yield_list():
    node = {
        "@type": ["Recipe", "NewsArticle"],
        "name": "Pollo &amp; curry",
        "recipeYield": ["4", "4 raciones"],
        "recipeIngredient": ["600 g de pollo", "1 cebolla"],
        "recipeInstructions": [
            {
                "@type": "HowToSection",
                "itemListElement": [
                    {"@type": "HowToStep", "text": "Dora <b>el pollo</b>."},
                    {"@type": "HowToStep", "text": "Añade la cebolla."},
                ],
            }
        ],
    }
    html = (
        '<script type="application/ld+json">'
        + json.dumps({"@graph": [{"@type": "WebSite"}, node]})
        + "</script>"
    )
    recipe = read_recipe_details(html)
    assert recipe.name == "Pollo & curry"
    assert recipe.yield_text == "4 raciones"
    assert recipe.ingredients == ["600 g de pollo", "1 cebolla"]
    assert recipe.instructions_summary == "Dora el pollo. Añade la cebolla."


def test_long_steps_are_summarised():
    html = (
        '<script type="application/ld+json">'
        + json.dumps({"@type": "Recipe", "recipeInstructions": "paso " * 300})
        + "</script>"
    )
    summary = read_recipe_details(html).instructions_summary
    assert len(summary) <= 500
    assert summary.endswith("…")


def test_no_recipe_no_details():
    assert read_recipe_details("<html></html>") is None


async def test_la_clave_de_youtube_no_sale_en_los_logs(monkeypatch, caplog):
    """httpx apunta la dirección entera de cada petición. Con la clave en la
    query, estuvo saliendo tal cual en los logs de Render (2026-12-30)."""
    asked = []

    def youtube(request):
        asked.append(request)
        return httpx.Response(200, json={"items": [{"snippet": {"description": ""}}]})

    monkeypatch.setattr(recipe_import, "YOUTUBE_TRANSPORT", httpx.MockTransport(youtube))
    with caplog.at_level(logging.INFO, logger="httpx"):
        await recipe_import.youtube_video("abcdefghijk", "clave-secreta", recipe_import.Trace())

    assert "HTTP Request" in caplog.text
    assert "clave-secreta" not in caplog.text
    assert asked[0].headers["x-goog-api-key"] == "clave-secreta"
