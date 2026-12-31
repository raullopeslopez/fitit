"""Pasos de `mcp_recipe_import.feature`: importar recetas desde el chat.

El arnés es el de `test_mcp_food.py` (el chat habla con `/mcp` por la app de
verdad). Lo que sale a internet se sustituye: YouTube por un `MockTransport`
que contesta como la Data API v3 y oEmbed, y las webs por un `fetch_page` falso
que sirve páginas de un diccionario y apunta cuáles se pidieron.

Los vídeos son fixtures escritas a mano. La del caso real (`PHUDLyNWtIA`) copia
la forma de su descripción —ingredientes sin cantidades, sin enlaces— no su
texto exacto, que sólo se lee con la clave de producción.
"""

import json
import uuid
from datetime import UTC, datetime
from unittest.mock import patch

import httpx
import pytest
from pydantic import SecretStr
from pytest_bdd import given, scenarios, then, when
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import gemini, recipe_import
from app.config import settings
from app.models import (
    Dish,
    ExternalIdentity,
    LlmUsage,
    McpFeedback,
    Plan,
    PlanEntry,
    RecipeImportAttempt,
)
from app.nutrition import food_log_date
from app.recipe_page import PageUnreachable
from test_mcp_food import (  # noqa: F401 — `chat` y `signing_key` son fixtures
    ISSUER,
    SUBJECT,
    P,
    chat,
    signing_key,
)

scenarios("../features/mcp_recipe_import.feature")

GOOD_KEY = "good-key"
BAD_KEY = "bad-key"
INGREDIENTS = """Mi receta favorita.

Ingredients:
- A good beef ribeye
- Butter
- Instant ramen
"""


class FakeWeb:
    """YouTube y las webs, como contestan de verdad pero sin red."""

    def __init__(self):
        self.videos: dict[str, dict] = {
            recipe_import.SELFTEST_VIDEO_ID: {
                "title": "Me at the zoo",
                "channelTitle": "jawed",
                "description": "",
            }
        }
        self.private: set[str] = set()
        self.quota_spent = False
        self.pages: dict[str, tuple[int, str]] = {}
        self.fetched: list[str] = []
        # Lo que dura cada vídeo (`contentDetails`), el JSON que da el modelo
        # que lo mira, qué modelos contestan 503 y qué se le ha pedido.
        self.durations: dict[str, str] = {}
        self.video_reading: dict = {"servings": None, "ingredients": [], "steps": []}
        self.saturated: set[str] = set()
        self.asked: list[str] = []

    def gemini(self, request: httpx.Request) -> httpx.Response:
        model = request.url.path.rsplit("/", 1)[-1].removesuffix(":generateContent")
        if model in self.saturated:
            return httpx.Response(503, json={"error": {"code": 503, "status": "UNAVAILABLE"}})
        parts = json.loads(request.content)["contents"][0]["parts"]
        self.asked.append(parts[0]["file_data"]["file_uri"])
        text = json.dumps(self.video_reading)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    def youtube(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if request.url.path.endswith("/oembed"):
            video_id = params["url"].rsplit("=", 1)[-1]
            return httpx.Response(401 if video_id in self.private else 404, text="Unauthorized")
        if request.headers.get("x-goog-api-key") == BAD_KEY:
            return httpx.Response(
                400,
                json={
                    "error": {
                        "code": 400,
                        "message": "API key not valid. Please pass a valid API key.",
                        "errors": [{"reason": "badRequest"}],
                        "details": [{"reason": "API_KEY_INVALID"}],
                    }
                },
            )
        if self.quota_spent:
            return httpx.Response(
                403,
                json={"error": {"code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]}},
            )
        video_id = params["id"]
        snippet = self.videos.get(video_id)
        if snippet is None or video_id in self.private:
            return httpx.Response(200, json={"kind": "youtube#videoListResponse", "items": []})
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": video_id,
                        "snippet": snippet,
                        "status": {"privacyStatus": "public"},
                        "contentDetails": {"duration": self.durations.get(video_id, "PT49S")},
                    }
                ]
            },
        )

    async def fetch(self, url, *, timeout=None, meta=None, **_):
        self.fetched.append(url)
        status, html = self.pages.get(url, (404, ""))
        if meta is not None:
            meta.update(status=status, url=url, headers={"content-type": "text/html"})
        if status != 200:
            raise PageUnreachable(f"HTTP {status}")
        return html


@pytest.fixture()
def web():
    fake = FakeWeb()
    with (
        patch.object(recipe_import, "YOUTUBE_TRANSPORT", httpx.MockTransport(fake.youtube)),
        patch.object(recipe_import, "fetch_page", fake.fetch),
        patch.object(settings, "youtube_api_key", SecretStr(GOOD_KEY)),
        patch.object(gemini, "TRANSPORT", httpx.MockTransport(fake.gemini)),
        patch.object(settings, "gemini_api_key", SecretStr(GOOD_KEY)),
        patch.object(settings, "gemini_video_model", "main-model"),
        patch.object(settings, "gemini_video_fallback_model", "other-model"),
        patch.object(settings, "llm_daily_limit", 60),
    ):
        yield fake


# --- Background -----------------------------------------------------------------


@given("my chat account is linked to my Fitit diary")
def given_linked(chat):
    async def add(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(add)


@given(P('the chat calls as client "{client_id:Q}"'))
def given_client(chat, client_id):
    chat.client_id = client_id


@given(P('writing is granted to client "{client_id:Q}"'))
def given_write_grant(chat, client_id):
    chat.grant(client_id)


@given("the YouTube key is set")
def given_key(web):
    settings.youtube_api_key = SecretStr(GOOD_KEY)


@given("the YouTube key is not set")
def given_no_key(web):
    settings.youtube_api_key = SecretStr("")


@given("the YouTube key is not valid")
def given_bad_key(web):
    settings.youtube_api_key = SecretStr(BAD_KEY)


@given("YouTube's daily quota is spent")
def given_quota(web):
    web.quota_spent = True


# --- Ayudas -----------------------------------------------------------------------


def _import(chat, url, request_id=None):
    chat.call("import_recipe", request_id=request_id or uuid.uuid4().hex, url=url)
    out = chat.content()
    chat.attempt_id = out["attempt_id"]
    return out


def _rows(datatable):
    header, *rows = [[c.strip() for c in row] for row in datatable]
    return [dict(zip(header, row, strict=True)) for row in rows]


def _ingredients(datatable):
    return [
        {
            "name": row["ingredient"],
            "grams": float(row["grams"]),
            "estimated": row["estimated"] == "yes",
            "source_text": row["source_text"],
        }
        for row in _rows(datatable)
    ]


def _save(chat, name, ingredients, **extra):
    return chat.call(
        "save_dish", request_id=uuid.uuid4().hex, name=name, ingredients=ingredients, **extra
    )


def _dishes(chat):
    async def read(session):
        rows = await session.scalars(
            select(Dish).options(selectinload(Dish.ingredients)).where(Dish.user_id == chat.user_id)
        )
        return list(rows)

    return chat.db(read)


def _attempts(chat):
    async def read(session):
        return list(await session.scalars(select(RecipeImportAttempt)))

    return chat.db(read)


def _attempt(chat):
    return next(a for a in _attempts(chat) if a.id == chat.attempt_id)


def _attempt_steps(chat):
    """Los pasos del último intento abierto."""
    return json.loads(max(_attempts(chat), key=lambda a: a.created_at).steps_json)


def _recipe_page(fields):
    node = {
        "@type": ["Recipe", "NewsArticle"],
        "name": fields["name"],
        "recipeYield": fields["recipeYield"],
        "recipeIngredient": [i.strip() for i in fields["ingredients"].split(";")],
        "recipeInstructions": [
            {"@type": "HowToStep", "text": s.strip() + "."}
            for s in fields["instructions"].split(".")
            if s.strip()
        ],
    }
    ld = {"@context": "https://schema.org", "@graph": [{"@type": "WebPage"}, node]}
    return f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head></html>'


# --- Given: YouTube y webs ----------------------------------------------------------


@given(P('the video "{video_id:Q}" is titled "{title:Q}" by "{channel:Q}" with the description:'))
def given_video_full(web, video_id, title, channel, docstring):
    web.videos[video_id] = {
        "title": title,
        "channelTitle": channel,
        "description": docstring,
        "defaultAudioLanguage": "es",
    }


@given(P('the video "{video_id:Q}" has the description:'))
def given_video(web, video_id, docstring):
    web.videos[video_id] = {"title": "Receta", "channelTitle": "Canal", "description": docstring}


@given(P('the video "{video_id:Q}" has a description listing its ingredients'))
def given_video_ingredients(web, video_id):
    web.videos[video_id] = {"title": "Receta", "channelTitle": "Canal", "description": INGREDIENTS}


@given(P('the video "{video_id:Q}" lasts "{duration:Q}" and has no description'))
def given_video_silent(web, video_id, duration):
    web.videos[video_id] = {"title": "Brochetas", "channelTitle": "Canal", "description": ""}
    web.durations[video_id] = duration


@given(P("the model reads in the video for {servings:d} servings:"))
def given_video_reading(web, servings, datatable):
    web.video_reading = {
        "servings": servings,
        "ingredients": [
            {**row, "amount_given": row["amount_given"] == "yes"} for row in _rows(datatable)
        ],
        "steps": ["Mezcla la carne con las especias"],
    }


@given("the model finds no recipe in the video")
def given_video_without_recipe(web):
    web.video_reading = {"servings": None, "ingredients": [], "steps": []}


@given("the Gemini key is not set")
def given_no_gemini(web):
    settings.gemini_api_key = SecretStr("")


@given("today's model calls are spent")
def given_llm_spent(web):
    settings.llm_daily_limit = 0


@given("the main video model is saturated")
def given_main_saturated(web):
    web.saturated = {"main-model"}


@given("every video model is saturated")
def given_all_saturated(web):
    web.saturated = {"main-model", "other-model"}


@given(P('the video "{video_id:Q}" is private'))
def given_private(web, video_id):
    web.private.add(video_id)


@given(
    P('the page "{url:Q}" publishes its recipe in a @graph with @type ["Recipe", "NewsArticle"]:')
)
def given_page_recipe(web, url, datatable):
    fields = {row[0].strip(): row[1].strip() for row in datatable}
    web.pages[url] = (200, _recipe_page(fields))


@given(P('the page "{url:Q}" has no JSON-LD'))
def given_page_plain(web, url):
    web.pages[url] = (200, "<html><body><h1>Arroz</h1><p>Mucho texto.</p></body></html>")


@given(P('the page "{url:Q}" answers HTTP {status:d}'))
def given_page_status(web, url, status):
    web.pages[url] = (status, "")


@given(P('a food "{name:Q}" with {kcal:g} kcal per 100 g'))
def given_food(chat, name, kcal):
    chat.create_food(name, kcal)


@given(P('the chat imported "{url:Q}"'))
def given_imported(chat, web, url):
    _import(chat, url)


@given(P('the chat imported "{url:Q}" and saved it as "{name:Q}" with {grams:g} g of "{food:Q}"'))
def given_imported_saved(chat, web, url, name, grams, food):
    _import(chat, url)
    _save(
        chat,
        name,
        [{"name": food, "grams": grams}],
        import_attempt_id=chat.attempt_id,
        user_confirmed=True,
    )
    chat.content()


@given(P('the chat previewed the import as "{name:Q}" with:'))
@given(P('the chat previewed the import again as "{name:Q}" with:'))
def given_previewed(chat, name, datatable):
    chat.call(
        "preview_dish",
        name=name,
        ingredients=_ingredients(datatable),
        import_attempt_id=chat.attempt_id,
    )
    chat.content()


# --- When ---------------------------------------------------------------------------


@when("the chat lists the tools")
def when_list_tools(chat):
    chat.tools = {t["name"]: t for t in chat.rpc("tools/list", {})["tools"]}


@when(P('the chat imports "{url:Q}"'))
def when_import(chat, web, url):
    chat.call("import_recipe", request_id=uuid.uuid4().hex, url=url)


@when(P('the chat imports "{url:Q}" twice with the same request id'))
def when_import_twice(chat, web, url):
    request_id = uuid.uuid4().hex
    chat.answers = [_import(chat, url, request_id), _import(chat, url, request_id)]


@when(P('the chat previews the dish "{name:Q}" with:'))
def when_preview(chat, name, datatable):
    chat.call("preview_dish", name=name, ingredients=_ingredients(datatable))


@when(P('the chat saves the dish "{name:Q}" with {grams:g} g of "{food:Q}" without the user\'s yes'))
def when_save_no(chat, name, grams, food):
    _save(chat, name, [{"name": food, "grams": grams}])


@when(P('the chat saves the dish "{name:Q}" with {grams:g} g of "{food:Q}" with the user\'s yes'))
def when_save_yes(chat, name, grams, food):
    _save(chat, name, [{"name": food, "grams": grams}], user_confirmed=True)


@when(P('the chat saves the import as "{name:Q}" with the user\'s yes:'))
def when_save_import(chat, name, datatable):
    _save(
        chat,
        name,
        _ingredients(datatable),
        import_attempt_id=chat.attempt_id,
        user_confirmed=True,
    )


@when(P('the chat saves "{url:Q}" again as "{name:Q}" with {grams:g} g of "{food:Q}"'))
def when_save_again(chat, url, name, grams, food):
    _save(chat, name, [{"name": food, "grams": grams}], source_url=url, user_confirmed=True)


@when(
    P('the chat saves "{url:Q}" again as "{name:Q}" with {grams:g} g of "{food:Q}", replacing it')
)
def when_save_replace(chat, url, name, grams, food):
    _save(
        chat,
        name,
        [{"name": food, "grams": grams}],
        source_url=url,
        user_confirmed=True,
        replace=True,
    )


@when("the chat diagnoses that attempt")
def when_diagnose(chat):
    chat.call("diagnose_import", attempt_id=chat.attempt_id)


@when(P('the chat diagnoses "{url:Q}" with rerun'))
def when_diagnose_url(chat, web, url):
    chat.call("diagnose_import", url=url, rerun=True)


@when("the chat asks for the import summary")
def when_summary(chat):
    chat.call("diagnose_import", summary=True)


@when("the chat runs the import self-test")
def when_selftest(chat, web):
    chat.call("diagnose_import", selftest=True)


@when("the chat reports a gap about import_recipe for that attempt")
def when_report(chat):
    chat.call(
        "report_feedback",
        kind="gap",
        tool="import_recipe",
        intent="importar un Short",
        example="no trajo los ingredientes",
        attempt_id=chat.attempt_id,
    )
    chat.content()


# --- Then: herramientas ----------------------------------------------------------------


@then("import_recipe, preview_dish and diagnose_import are marked read-only")
def then_read_only(chat):
    for name in ("import_recipe", "preview_dish", "diagnose_import"):
        assert chat.tools[name]["annotations"]["readOnlyHint"] is True, name


@then("save_dish is marked as writing, not destructive")
def then_writes(chat):
    annotations = chat.tools["save_dish"]["annotations"]
    assert annotations["readOnlyHint"] is False
    assert annotations["destructiveHint"] is False


# --- Then: import_recipe ---------------------------------------------------------------


@then(P("the import is {result}"))
def then_result(chat, result):
    assert chat.content()["result"] == result, chat.content()


@then(P('its source is the YouTube video "{video_id:Q}" at "{canonical:Q}"'))
def then_youtube_source(chat, video_id, canonical):
    source = chat.content()["source"]
    assert source["kind"] == "youtube"
    assert source["video_id"] == video_id
    assert source["canonical_url"] == canonical


@then(P('its source is the web page "{canonical:Q}"'))
def then_web_source(chat, canonical):
    source = chat.content()["source"]
    assert source["kind"] == "web"
    assert source["canonical_url"] == canonical


@then("it says the description has an ingredient section")
def then_section(chat):
    assert chat.content()["has_ingredient_section"] is True


@then(P('it brings the description with "{text:Q}"'))
def then_description(chat, text):
    assert text in chat.content()["description"]


@then("it brings no linked recipe")
def then_no_linked(chat):
    assert chat.content()["linked_recipes"] == []


@then(P('it says it is already saved as "{name:Q}"'))
def then_already(chat, name):
    assert chat.content()["already_saved"]["name"] == name


@then(
    P(
        'it brings one linked recipe "{name:Q}" for "{yield_text:Q}" with {n:d} ingredients, '
        'the first "{first:Q}"'
    )
)
def then_linked(chat, name, yield_text, n, first):
    (recipe,) = chat.content()["linked_recipes"]
    assert recipe["name"] == name
    assert recipe["yield_text"] == yield_text
    assert len(recipe["ingredients"]) == n
    assert recipe["ingredients"][0] == first


@then(P('the linked recipe summarises its steps starting "{start:Q}"'))
def then_steps(chat, start):
    assert chat.content()["linked_recipes"][0]["instructions_summary"].startswith(start)


@then(P('the page "{url:Q}" was never fetched'))
def then_not_fetched(web, url):
    assert url not in web.fetched


@then(P('it warns "{code:Q}" for "{url:Q}"'))
def then_warns(chat, code, url):
    assert {"code": code, "url": url} in [
        {"code": w["code"], "url": w["url"]} for w in chat.content()["warnings"]
    ]


def _from_video(chat, text):
    return next(i for i in chat.content()["video_recipe"]["ingredients"] if i["text"] == text)


@then(P('the recipe comes from the video, for {servings:d} servings, with "{text:Q}"'))
def then_from_video(chat, servings, text):
    recipe = chat.content()["video_recipe"]
    assert recipe["servings"] == servings
    assert recipe["steps"] == ["Mezcla la carne con las especias"]
    assert _from_video(chat, text)["amount_given"] is True


@then(P('"{text:Q}" comes from the video without an amount'))
def then_without_amount(chat, text):
    line = _from_video(chat, text)
    assert line["amount_given"] is False
    assert line["seen_in"] == "screen"


@then("no recipe comes from the video")
def then_no_video_recipe(chat):
    assert chat.content()["video_recipe"] is None


@then("the model was not asked")
def then_not_asked(web):
    assert web.asked == []


@then(P('the model was asked once, for "{url:Q}"'))
def then_asked_once(web, url):
    assert web.asked == [url]


@then(P("that import used {n:d} of today's model calls"))
def then_llm_calls(chat, n):
    async def read(session):
        return list(await session.scalars(select(LlmUsage.calls)))

    assert chat.db(read) == [n]


@then(P('it warns "{code:Q}" about the video'))
def then_warns_video(chat, code):
    assert [w["code"] for w in chat.content()["warnings"]] == [code]
    assert _attempt_steps(chat)[-1]["code"] == code


@then(P("the summary counts {n:d} recipe read from the video"))
def then_summary_video(chat, n):
    assert chat.content()["summary"]["video_reads"] == {"ok": n}


@then(P('the import fails with "{code:Q}" and a hint "{word:Q}"'))
def then_fails(chat, code, word):
    out = chat.content()
    assert out["result"] == "error"
    assert out["error"]["code"] == code, out["error"]
    assert word.lower() in out["error"]["hint"].lower()


@then("both answers have the same attempt id")
def then_same_attempt(chat):
    first, second = chat.answers
    assert first["attempt_id"] == second["attempt_id"]


@then(P("there is {n:d} import attempt"))
def then_attempts(chat, n):
    assert len(_attempts(chat)) == n


# --- Then: preview_dish / save_dish ------------------------------------------------------


def _line(chat, food):
    return next(i for i in chat.content()["ingredients"] if i["food"] == food)


@then(
    P(
        'the preview has "{food:Q}" at {grams:g} g, {kcal:g} kcal, {estimated}, '
        'from "{source:Q}"'
    )
)
def then_preview_line(chat, food, grams, kcal, estimated, source):
    line = _line(chat, food)
    assert line["grams"] == grams
    assert line["kcal"] == pytest.approx(kcal)
    assert line["estimated"] is (estimated == "estimated")
    assert line["source_text"] == source


@then(P("the preview totals {kcal:g} kcal for one serving"))
def then_total(chat, kcal):
    assert chat.content()["per_serving"]["kcal"] == pytest.approx(kcal)


@then("no dish was saved")
def then_no_dish(chat):
    assert _dishes(chat) == []


# --- Recetas (#530): guardar a la primera y corregir sobre la misma --------------------


def _save_recipe(chat, name, servings, steps, ingredients, **extra):
    _save(
        chat, name, ingredients, servings=servings, notes=steps, user_confirmed=True, **extra
    )
    out = chat.content()
    chat.dish_id = out["dish_id"]
    return out


@when(P('the chat saves a recipe "{name:Q}" for {servings:d} servings with the steps "{steps:Q}":'))
def when_save_recipe(chat, name, servings, steps, datatable):
    _save_recipe(chat, name, servings, steps, _ingredients(datatable))


@given(P('the chat saved "{name:Q}" with {grams:g} g of "{food:Q}" and the steps "{steps:Q}"'))
def given_recipe(chat, name, grams, food, steps):
    _save_recipe(chat, name, 1, steps, [{"name": food, "grams": grams}])


@given(P('the chat saved a recipe with "{name:Q}" unresolved'))
def given_unresolved(chat, name):
    _save_recipe(
        chat,
        "Pollo al yuzu",
        1,
        None,
        [
            {"name": "Pechuga de pollo", "grams": 150},
            {
                "name": name,
                "grams": 10,
                "estimated": True,
                "source_text": f"un poco de {name}",
            },
        ],
    )


@when(P('the chat saves the dish "{name:Q}" with {count:g} "{measure:Q}" of "{food:Q}"'))
def when_save_measure(chat, name, count, measure, food):
    _save(chat, name, [{"name": food, "measure": measure, "count": count}], user_confirmed=True)


@when(P('the chat saves "{name:Q}" with {grams:g} g of "{food:Q}" and steps of {n:d} characters'))
def when_save_long(chat, name, grams, food, n):
    _save_recipe(chat, name, 1, "x" * n, [{"name": food, "grams": grams}])


@when(P('the chat corrects that recipe to {grams:g} g of "{food:Q}"'))
def when_correct(chat, grams, food):
    chat.call(
        "save_dish",
        request_id=uuid.uuid4().hex,
        dish_id=chat.dish_id,
        ingredients=[{"name": food, "grams": grams}],
        user_confirmed=True,
    )


@when(P("the chat corrects that recipe's steps to \"{steps:Q}\""))
def when_correct_steps(chat, steps):
    chat.call(
        "save_dish",
        request_id=uuid.uuid4().hex,
        dish_id=chat.dish_id,
        notes=steps,
        user_confirmed=True,
    )
    chat.content()


@when(P('the chat saves the import as "{name:Q}" with {grams:g} g of "{food:Q}"'))
def when_save_import_line(chat, name, grams, food):
    _save(
        chat,
        name,
        [{"name": food, "grams": grams}],
        import_attempt_id=chat.attempt_id,
        user_confirmed=True,
    )


@given(P('the chat saved "{name:Q}" with {grams:g} g of "{food:Q}", cooked:'))
@when(P('the chat saves "{name:Q}" with {grams:g} g of "{food:Q}", cooked:'))
def save_cooked(chat, name, grams, food, datatable):
    _save_recipe(chat, name, 1, None, [{"name": food, "grams": grams}], cooking=_rows(datatable))


@when(P('the chat previews the import as "{name:Q}" with {grams:g} g of "{food:Q}", cooked:'))
def preview_cooked(chat, name, grams, food, datatable):
    chat.call(
        "preview_dish",
        name=name,
        ingredients=[{"name": food, "grams": grams}],
        import_attempt_id=chat.attempt_id,
        cooking=_rows(datatable),
    )


def _cooked(recipe):
    return "; ".join(f"{c['how']}, {c['heat']}, {c['time']}" for c in recipe["cooking"])


@then(P('the saved recipe says "{cooked:Q}"'))
def then_cooked(chat, cooked):
    assert _cooked(chat.content()) == cooked


@then(P('the app shows "{name:Q}" cooked "{cooked:Q}"'))
def then_app_cooked(chat, name, cooked):
    assert _cooked(_in_app(chat, name)) == cooked


@then(P('the app does not say how "{name:Q}" is cooked'))
def then_app_not_cooked(chat, name):
    assert _in_app(chat, name)["cooking"] == []


@then("reading it says the same")
def then_read_cooked(chat):
    assert _cooked(chat.content()) == _cooked(_recipe(chat))


@then("the saved recipe says it comes from the video")
def then_from_video(chat):
    out = chat.content()
    assert out["from_video"] is True
    assert out["source_url"] == "https://www.youtube.com/watch?v=OJIuSDgylfs"


@then("the saved recipe does not say it comes from the video")
def then_not_from_video(chat):
    assert chat.content()["from_video"] is False


def _recipe(chat):
    chat.call("get_dish", dish_id=chat.dish_id)
    return chat.content()["recipe"]


@when(P('the card sets "{food:Q}" to {grams:g} g'))
def when_card_sets(chat, food, grams):
    """Lo que hace la tarjeta: lee la receta de ahora y la devuelve con esa cantidad."""
    chat.before = _recipe(chat)
    lines = [
        {k: line[k] for k in ("food_id", "grams", "estimated", "source_text")}
        | ({"grams": grams, "estimated": False} if line["food"] == food else {})
        for line in chat.before["ingredients"]
    ]
    chat.call(
        "save_dish",
        request_id=uuid.uuid4().hex,
        dish_id=chat.dish_id,
        ingredients=lines + chat.before["unresolved"],
        user_confirmed=True,
    )
    chat.content()


@then(P('the recipe has "{food:Q}" at {grams:g} g, not estimated'))
def then_recipe_line(chat, food, grams):
    (line,) = [i for i in _recipe(chat)["ingredients"] if i["food"] == food]
    assert (line["grams"], line["estimated"]) == (grams, False)


@then(P('the recipe still has "{name:Q}" as it was, with its own line'))
def then_pending_kept(chat, name):
    now = _recipe(chat)["unresolved"]
    assert now == chat.before["unresolved"]
    assert [(p["name"], p["source_text"]) for p in now] == [(name, f"un poco de {name}")]


@when(P('the chat reads the recipe "{name:Q}"'))
def when_read(chat, name):
    chat.call("get_dish", name=name)


@given("I logged that recipe")
def given_logged(chat):
    resp = chat.web.post(f"/api/dishes/{chat.dish_id}/log", json={"servings": 1, "meal_slot": "cena"})
    assert resp.status_code == 201, resp.text


@given("that recipe is planned for today, not answered yet")
def given_planned(chat):
    today = food_log_date(datetime.now(UTC))

    async def add(session):
        plan = Plan(user_id=chat.user_id, week_start=today, seed=1)
        session.add(plan)
        await session.flush()
        session.add(
            PlanEntry(
                plan_id=plan.id, log_date=today, slot="cena", dish_id=chat.dish_id, grams_json="[150]"
            )
        )

    chat.db(add)


@then("the chat is told it is planned")
def then_planned(chat):
    assert "is planned for" in chat.error()


@when("the chat logs that recipe")
def when_chat_logs(chat):
    chat.call("log_food", request_id=uuid.uuid4().hex, items=[], dish={"dish_id": chat.dish_id})


@when("I log that recipe in the app, delete the meal and undo it")
def when_log_delete_undo(chat):
    given_logged(chat)
    day = chat.web.get("/api/food-log").json()
    entries = day["entries"]
    resp = chat.web.delete(f"/api/food-log/meals?date={day['date']}&meal_slot=cena")
    assert resp.status_code == 204, resp.text
    resp = chat.web.post("/api/food-log/restore", json={"entries": entries})
    assert resp.status_code == 201, resp.text


@when("the plan looks at which dishes it can use")
def when_plan_looks(chat):
    from app.routers.plans import _candidatos

    async def read(session):
        return await _candidatos(session, chat.user_id)

    chat.candidates = chat.db(read)


@then("that recipe is not one of them")
def then_not_candidate(chat):
    assert "Pollo al yuzu" not in repr(chat.candidates)


@then(P('the recipe is saved with "{text:Q}" unresolved, "{candidate:Q}" among its candidates'))
def then_saved_unresolved(chat, text, candidate):
    out = chat.content()
    assert out["saved"] is True
    (left,) = out["unresolved"]
    assert left["text"] == text
    assert candidate in [c["name"] for c in left["candidates"]]


@then("its kcal per serving are unknown")
def then_kcal_unknown(chat):
    assert chat.content()["per_serving"]["kcal"] is None


def _in_app(chat, name):
    (dish,) = [d for d in chat.web.get("/api/dishes").json() if d["name"] == name]
    return dish


@then(P('the app shows "{name:Q}" with "{food:Q}" at {grams:g} g without figures, estimated'))
def then_app_pending(chat, name, food, grams):
    assert _in_app(chat, name)["pending"] == [{"name": food, "grams": grams, "estimated": True}]


@then(P('the app shows "{name:Q}" with unknown kcal per serving'))
def then_app_unknown(chat, name):
    assert _in_app(chat, name)["per_serving"]["kcal"] is None


@then("the chat is told to send the grams")
def then_needs_grams(chat):
    assert "grams" in chat.error()


@then(P("the saved recipe is for {servings:d} servings at {kcal:g} kcal each"))
def then_servings(chat, servings, kcal):
    out = chat.content()
    assert (out["servings"], out["per_serving"]["kcal"]) == (servings, kcal)


@then(P('the app shows the {n:d} characters of "{name:Q}"'))
def then_long(chat, n, name):
    assert len(_in_app(chat, name)["notes"]) == n


@then(P('its steps are still "{steps:Q}"'))
def then_steps_kept(chat, steps):
    (dish,) = _dishes(chat)
    assert dish.notes == steps


@then(P("the diary still says {grams:g} g and {kcal:g} kcal"))
def then_diary_still(chat, grams, kcal):
    chat.content()
    assert [(e.grams, e.kcal) for e in chat.entries()] == [(grams, kcal)]


@then("the chat is told the dish_id to correct")
def then_told_dish_id(chat):
    assert f"dish_id {chat.dish_id}" in chat.error()


@then(P('it gets "{name:Q}" with its ingredients and the steps "{steps:Q}"'))
def then_reads(chat, name, steps):
    recipe = chat.content()["recipe"]
    assert (recipe["name"], recipe["notes"]) == (name, steps)
    assert [(i["food"], i["grams"]) for i in recipe["ingredients"]] == [("Pechuga de pollo", 150)]


@then(P("it gets {n:d} recipes to choose from"))
def then_choose(chat, n):
    out = chat.content()
    assert out["recipe"] is None
    assert len(out["candidates"]) == n


@then(P('the chat is told "{name:Q}" is unresolved'))
def then_told_unresolved(chat, name):
    message = chat.error()
    assert name in message and "save_dish" in message
    assert chat.entries() == []


@then(P('the diary has "{name:Q}" at {grams:g} g without figures, estimated'))
def then_diary_pending(chat, name, grams):
    (entry,) = [e for e in chat.entries() if e.food_name_snapshot == name]
    assert (entry.food_id, entry.grams, entry.kcal) == (None, grams, None)
    assert entry.quantity_estimated is True
    assert entry.group_name == "Pollo al yuzu"


@then(P('the diary has "{name:Q}" at {grams:g} g, not estimated'))
def then_diary_exact(chat, name, grams):
    (entry,) = [e for e in chat.entries() if e.food_name_snapshot == name]
    assert (entry.grams, entry.entry_source) == (grams, "dish")


@then("the chat is told it needs the user's yes")
def then_needs_yes(chat):
    assert "user's yes" in chat.error()


@then(P('the dish "{name:Q}" is saved from "{url:Q}"'))
def then_saved_from(chat, name, url):
    out = chat.content()
    assert out["saved"] is True
    (dish,) = [d for d in _dishes(chat) if d.name == name]
    assert dish.source_url == url
    chat.dish = dish


@then(P('its "{food:Q}" is {estimated} and comes from "{source:Q}"'))
def then_dish_line(chat, food, estimated, source):
    food_id = chat.foods[food]["id"]
    (line,) = [i for i in chat.dish.ingredients if i.food_id == food_id]
    assert line.estimated is (estimated == "estimated")
    assert line.source_text == source


@then(P('the profile lists "{name:Q}" among my dishes'))
def then_profile(chat, name):
    chat.call("get_profile")
    assert name in [d["name"] for d in chat.content()["dishes"]]


@then(
    P(
        "the import attempt is closed as saved, with {n:d} ingredients, {estimated:d} "
        "estimated and {source:d} from the source"
    )
)
def then_closed(chat, n, estimated, source):
    attempt = _attempt(chat)
    assert attempt.saved is True
    assert attempt.dish_id == chat.dish.id
    assert (attempt.n_ingredients, attempt.n_estimated, attempt.n_from_source) == (
        n,
        estimated,
        source,
    )


@then(P('the answer is the dish "{name:Q}", {how}'))
def then_answer(chat, name, how):
    out = chat.content()
    assert out["name"] == name
    if how == "not replaced":
        assert out["already_saved"] is True
        assert out["saved"] is False
    else:
        assert out["replaced"] is True


@then(P("I have {n:d} dish"))
def then_n_dishes(chat, n):
    assert len(_dishes(chat)) == n


@then(P('the dish "{name:Q}" has {grams:g} g of "{food:Q}"'))
def then_dish_has(chat, name, grams, food):
    (dish,) = [d for d in _dishes(chat) if d.name == name]
    assert [(i.food_id, i.grams) for i in dish.ingredients] == [(chat.foods[food]["id"], grams)]


@then(P("the import attempt counts {n:d} ingredient changed by the user"))
def then_changed(chat, n):
    chat.content()
    attempt = _attempt(chat)
    assert attempt.n_changed_by_user == n
    assert attempt.n_unresolved_first_try == 0


# --- Then: diagnose_import -----------------------------------------------------------------


@then(P("the trace has the steps {names}"))
def then_steps_names(chat, names):
    steps = [s["name"] for s in chat.content()["attempt"]["steps"]]
    assert steps[: len(names.split(", "))] == names.split(", ")


@then(P('the step {name} is an error "{code:Q}" with HTTP status {status:d}'))
def then_step_error(chat, name, code, status):
    (step,) = [s for s in chat.content()["attempt"]["steps"] if s["name"] == name]
    assert (step["status"], step["code"], step["http_status"]) == ("error", code, status)
    assert step["domain"] == "blog.example.com"


@then(P("the trace says {found:d} link found and {tried:d} tried"))
def then_links(chat, found, tried):
    attempt = chat.content()["attempt"]
    assert (attempt["links_found"], attempt["links_tried"]) == (found, tried)


@then(P("it gets {n:d} earlier attempt for that link"))
def then_earlier(chat, n):
    assert len(chat.content()["attempts"]) == n


@then("the rerun shows the first characters of the description")
def then_rerun(chat):
    rerun = chat.content()["rerun"]
    assert rerun["description_preview"].startswith("Ingredientes: arroz")
    parse = [s for s in rerun["steps"] if s["name"] == "jsonld_parse"]
    assert parse and "types" in parse[0]["verbose"]


@then(P('the summary counts {n:d} attempts, {ok:d} ok and {errors:d} error "{code:Q}"'))
def then_summary(chat, n, ok, errors, code):
    summary = chat.content()["summary"]
    assert summary["attempts"] == n
    assert summary["by_result"]["ok"] == ok
    assert summary["by_result"]["error"] == errors
    assert summary["errors_by_code"] == {code: errors}


@then(P("the summary counts {n:d} attempt never saved"))
def then_never_saved(chat, n):
    assert chat.content()["summary"]["never_saved"] == n


@then(P('a finding mentions "{text:Q}"'))
def then_finding(chat, text):
    assert any(text in f for f in chat.content()["findings"]), chat.content()["findings"]


@then("the self-test says the key is missing")
def then_selftest_missing(chat):
    test = chat.content()["selftest"]
    assert test["key_present"] is False
    assert test["code"] == "API_KEY_MISSING"


@then("the self-test says the key is not valid")
def then_selftest_invalid(chat):
    test = chat.content()["selftest"]
    assert test["key_present"] is True
    assert test["key_valid"] is False
    assert test["code"] == "API_KEY_INVALID"


@then("the self-test says the key works")
def then_selftest_ok(chat):
    test = chat.content()["selftest"]
    assert (test["key_valid"], test["internet"], test["code"]) == (True, True, None)


# --- Then: report_feedback -------------------------------------------------------------------


@then("the note is about import_recipe and points at that attempt")
def then_note(chat):
    async def read(session):
        return list(await session.scalars(select(McpFeedback)))

    (note,) = chat.db(read)
    assert note.tool == "import_recipe"
    assert note.attempt_id == chat.attempt_id
