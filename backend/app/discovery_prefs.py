"""Lo que el usuario dijo de sus sugerencias, leído de sus notas (#425).

No hay tabla de preferencias: el piloto de #425 comprueba si las notas del perfil
bastan (`docs/descubrimiento.md` §12). Dos líneas con forma fija, que el chat
escribe con `save_notes` sólo cuando el usuario lo dice:

    Sugerencias: habitual | híbrido | descubrimiento
    No sugerir: sardinas, kéfir

Cualquier otra forma no cuenta como elegida: una preferencia deducida o escrita
a medias no debe actuar como si el usuario la hubiera dicho. Si una línea se
repite, vale la última, que es la que se escribió después.
"""

import re
from dataclasses import dataclass, field

from .naming import fold_exercise_name as fold

MAX_AVOID = 10

_MODES = {"habitual": "habitual", "hibrido": "hibrido", "descubrimiento": "descubrimiento"}
_MODE_LINE = re.compile(r"^\s*sugerencias\s*:\s*(.*?)\s*\.?\s*$")
_AVOID_LINE = re.compile(r"^\s*no sugerir\s*:\s*(.+?)\s*\.?\s*$")


@dataclass
class Preferences:
    mode: str | None = None
    avoid: list[str] = field(default_factory=list)


def from_notes(notes: str | None) -> Preferences:
    prefs = Preferences()
    for raw in (notes or "").splitlines():
        line = fold(raw)
        if m := _MODE_LINE.match(line):
            prefs.mode = _MODES.get(m.group(1))
        elif m := _AVOID_LINE.match(line):
            # El término se guarda como lo escribió el usuario, para poder decírselo.
            terms = raw.split(":", 1)[1].strip().rstrip(".")
            prefs.avoid = [t.strip() for t in terms.split(",") if t.strip()][:MAX_AVOID]
    return prefs
