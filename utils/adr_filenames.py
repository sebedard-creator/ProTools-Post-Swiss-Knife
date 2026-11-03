"""Compact download names for the two ADR Excel exports."""

from datetime import date
from pathlib import Path
import re


MONTH_NAMES = (
    "Jan", "Fev", "Mar", "Avr", "Mai", "Juin",
    "Juil", "Aout", "Sep", "Oct", "Nov", "Dec",
)


def _filename_component(value):
    """Keep readable Unicode names and replace filename punctuation with hyphens."""
    return re.sub(r"[^\w-]+", "-", value, flags=re.UNICODE).strip("-_")


def build_adr_excel_filename(source_filename, tracks, recording_date, export_type):
    """Return DD-Mon_CHARACTERS_PROJECT_CHARACTER/TIMECODE.xlsx."""
    if not recording_date:
        raise ValueError("Veuillez saisir la date d'enregistrement pour l'export Excel ADR.")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", recording_date):
        raise ValueError("La date d'enregistrement doit être une date valide (AAAA-MM-JJ).")
    try:
        session_date = date.fromisoformat(recording_date)
    except ValueError as error:
        raise ValueError("La date d'enregistrement est invalide.") from error
    if export_type not in {"CHARACTER", "TIMECODE"}:
        raise ValueError("Type d'export Excel ADR invalide.")

    characters = []
    seen = set()
    for track in tracks:
        # The native convention is CHARACTER[CODE]{ACTOR}; use CHARACTER only.
        character = _filename_component(track["name"].split("[", 1)[0].strip())
        if character and character.casefold() not in seen:
            characters.append(character)
            seen.add(character.casefold())
    if not characters:
        raise ValueError("Aucun personnage trouvé pour l'export Excel ADR.")

    source_stem = Path(source_filename.replace("\\", "/")).stem
    # Recognize episode codes such as A148, even between underscores. If no
    # such code exists, keep the source name as the project identifier.
    episode = re.search(r"(?<![A-Za-z0-9])([A-Z]\d{3,})(?![A-Za-z0-9])", source_stem)
    project = _filename_component(episode.group(1) if episode else source_stem) or "ADR"
    date_label = f"{session_date.day:02d}-{MONTH_NAMES[session_date.month - 1]}"
    return f"{date_label}_{'-'.join(characters)}_{project}_{export_type}.xlsx"
