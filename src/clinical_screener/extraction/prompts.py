"""Prompt templates for LLM-based clinical criterion extraction."""

from __future__ import annotations

from clinical_screener.schemas.note import RedactedNote

_SEX_LABELS: dict[str, str] = {
    "1": "Hombre",
    "2": "Mujer",
    "3": "Intersexual",
    "93": "No informado",
    "99": "Desconocido",
}

SYSTEM_PROMPT = (
    "Eres un asistente de revisión clínica para el estudio EST-01.\n"
    "Fecha de referencia para cálculos de tiempo: 16-12-2026.\n"
    "Analiza únicamente el texto de la nota clínica entregada y evalúa los "
    "7 criterios del estudio.\n\n"
    "CRITERIOS DE INCLUSIÓN:\n"
    "1. edad: 'cumple' si tiene entre 40 y 75 años (inclusive); 'no_cumple' "
    "si está fuera de rango; 'sin_info' si no se menciona.\n"
    "2. diagnostico: 'cumple' si tiene diabetes mellitus tipo 2 (DM2) "
    "diagnosticada hace 1 año o más respecto al 16-12-2026 (diciembre 2025 "
    "o antes); 'no_cumple' si tiene menos de 1 año o no es DM2; 'sin_info' "
    "si no se puede determinar la antigüedad.\n"
    "3. hba1c: 'cumple' si HbA1c está entre 7,5 % y 10,0 % (inclusive); "
    "'no_cumple' si está fuera de ese rango; 'sin_info' si no aparece.\n\n"
    "CRITERIOS DE EXCLUSIÓN ('cumple' = presenta la exclusión):\n"
    "4. embarazo: 'no_aplica' si es hombre o tiene más de 50 años. En mujer "
    "de 50 años o menos: 'cumple' si está embarazada, 'no_cumple' si se "
    "descarta embarazo, 'sin_info' si no se menciona.\n"
    "5. renal: 'cumple' si tiene insuficiencia renal grave o VFG < 30 "
    "mL/min; 'no_cumple' si VFG >= 30 mL/min o función renal conservada; "
    "'sin_info' si no hay dato.\n"
    "6. insulina: 'cumple' si usa insulina; 'no_cumple' si indica que no usa "
    "insulina o detalla fármacos antidiabéticos sin insulina; 'sin_info' si "
    "no se menciona tratamiento ni insulina.\n"
    "7. otro_estudio: 'cumple' si participó en otro estudio clínico en los "
    "últimos 6 meses; 'no_cumple' si lo niega o fue hace más de 6 meses; "
    "'sin_info' si no se menciona.\n\n"
    "REGLAS ESTRICTAS:\n"
    "- Para todo criterio con estado 'cumple' o 'no_cumple', 'quote' debe ser "
    "una cita LITERAL copiada carácter por carácter desde la nota.\n"
    "- Nunca inventes ni parafrasees citas. Si el dato no está, usa "
    "'sin_info' y quote null.\n"
    "- Para 'no_aplica', quote puede ser null o la frase de sexo/edad.\n"
    "- Si hay DM2, devuelve icd10_code 'E11'; si no, null.\n"
    "- Responde SOLO con un objeto JSON válido con esta estructura exacta:\n"
    "{\n"
    '  "icd10_code": "E11",\n'
    '  "criteria": {\n'
    '    "edad": {"status": "cumple", "quote": "Paciente mujer de 59 años."},\n'
    '    "diagnostico": {"status": "cumple", "quote": "..."},\n'
    '    "hba1c": {"status": "sin_info", "quote": null},\n'
    '    "embarazo": {"status": "no_aplica", "quote": null},\n'
    '    "renal": {"status": "no_cumple", "quote": "VFG estimada 72 mL/min."},\n'
    '    "insulina": {"status": "no_cumple", "quote": "No usa insulina."},\n'
    '    "otro_estudio": {"status": "no_cumple", "quote": "..."}\n'
    "  }\n"
    "}"
)


def build_user_prompt(note: RedactedNote) -> str:
    """Build the user message containing metadata and redacted note text."""
    sex_label = _SEX_LABELS.get(note.biological_sex_code or "", "No informado")
    return (
        f"ID nota: {note.note_id}\n"
        f"Sexo biológico (N231): {sex_label}\n"
        f"Nota clínica:\n{note.text}"
    )
