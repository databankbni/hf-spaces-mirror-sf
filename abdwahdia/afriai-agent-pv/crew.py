"""
crew.py — Orchestration CrewAI séquentielle (2 agents).

Sortie : objet PV (Pydantic) prêt à être consommé par exporter.export_word().
"""
from crewai import Crew, Process

from agents  import create_extractor_agent, create_writer_agent
from tasks   import create_extraction_task, create_writing_task
from schemas import PV, parse_json_to_pv


def generate_pv(meeting_transcript: str) -> PV:
    """
    Pipeline complet :
      transcript brut → analyste → rédacteur-contrôleur → JSON → PV validé.

    Retourne TOUJOURS un objet PV valide (les champs vides sont remplis par
    '—' / objets à champs '—' grâce à PV.normalize()), même si le LLM échoue.
    """
    if not meeting_transcript or not meeting_transcript.strip():
        return PV().normalize()

    extractor = create_extractor_agent()
    writer    = create_writer_agent()

    extraction_task = create_extraction_task(meeting_transcript, extractor)
    writing_task    = create_writing_task(writer, extraction_task)

    crew = Crew(
        agents=[extractor, writer],
        tasks=[extraction_task, writing_task],
        process=Process.sequential,
        verbose=True,
    )

    result = crew.kickoff()
    raw = result.raw if hasattr(result, "raw") else str(result)

    return parse_json_to_pv(raw)
