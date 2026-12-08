"""description_ref: the names an effect text shows (civics, origins, council seats, edicts,
agendas, buildings), each with the game's tooltip and the object it stands for."""

from .localisation import ref_object, ref_tooltip, shown_alone
from .writer import Writer

# common/game_concepts, read once per run (cli): each concept's tooltip_override, and the object
# it stands for (concept_overrides / concept_objects).
_CONCEPTS: dict[str, str] = {}
_OBJECTS: dict[str, str] = {}


def set_concepts(overrides: dict[str, str], objects: dict[str, str]) -> None:
    _CONCEPTS.clear()
    _CONCEPTS.update(overrides)
    _OBJECTS.clear()
    _OBJECTS.update(objects)


def write_description_refs(w: Writer, source: str, key: str, texts: list[str | None],
                           refs: list[tuple[str, str]], loc: dict[str, str],
                           variables: dict[str, float] | None = None) -> None:
    """description_ref rows: each name `refs` recorded (`_clean_loc(…, refs=…)`) that one of the
    cleaned `texts` shows, once, in order of appearance, with its tooltip and object. A name
    seen only inside a longer one is left out ("Executive" in "Executives")."""
    text = '\n'.join(t for t in texts if t)
    labels = [l for l, _ in refs]
    seen: set[str] = set()
    for label, ref in refs:
        if not label or label in seen or not shown_alone(label, labels, text):
            continue
        seen.add(label)
        w.execute("INSERT INTO description_ref (source, source_key, label, ref, object, tooltip, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?)",
                  (source, key, label, ref, ref_object(ref, _OBJECTS),
                   ref_tooltip(ref, loc, _CONCEPTS, variables), len(seen)))
