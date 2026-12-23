# Asistente de Revisión Clínica para Estudios Clínicos (EST-01)

Sistema modular de apoyo a la decisión clínica (*human-in-the-loop*) que analiza notas clínicas en texto libre, evalúa los 7 criterios de inclusión y exclusión del estudio ficticio **EST-01** (diabetes mellitus tipo 2, CIE-10 `E11`), verifica literalmente cada cita textual y genera un aviso breve para el médico tratante sin exponer datos personales.

> **Nota:** Todos los datos utilizados en este repositorio son 100% ficticios.

---

## 1. Arquitectura y Decisiones de Diseño

El pipeline está dividido en **tres capas** (`src/clinical_screener/`), diseñadas para impedir fugas de datos sensibles y funcionar sin la necesidad de una confianza ciega en LLMs:

<p align="center">
  <img src="docs/architecture.jpeg" alt="Arquitectura del Pipeline Clínico EST-01" width="100%">
</p>

### Decisiones de diseño

* **Anonimización híbrida: Regex + NER (`privacy/`):**
  Las expresiones regulares (`RegexRedactor`) son rápidas y precisas para datos con formato estructurado (RUT, correos electrónicos y teléfonos), pero no generalizan bien para detectar nombres propios escritos en texto libre. Por eso se agregó un modelo NER local (`spaCy`, `es_core_news_md`) que detecta nombres de personas en cualquier parte de la nota, acompañado de una *allowlist* clínica para evitar ocultar términos médicos o títulos de sección. Como resguardo adicional de arquitectura, `BaseExtractor.extract()` acepta exclusivamente `RedactedNote` y nunca `RawNote`, evitando que una nota cruda se salte por error esta etapa local antes de la extracción (aunque la ausencia total de PII sigue dependiendo de la cobertura del regex y del NER).

* **Extracción con tres estrategias intercambiables (`extraction/` y `llm/`):**
  Tanto el extractor por reglas como los extractores LLM implementan la misma interfaz (`BaseExtractor`) y pasan exactamente por el mismo postprocesamiento y evaluación. Se diseñaron tres opciones para cubrir distintos requisitos de evaluación, privacidad y desempeño sin cambiar el código:
  * **Reglas simples / *baseline* (`KeywordBaselineExtractor`):** línea base determinista exigida en R8 que permite cuantificar dónde fallan las palabras clave (negaciones y lenguaje clínico indirecto).
  * **Modelo local (`Ollama`, `qwen2.5:3b`):** alternativa 100 % *offline* para entornos donde ningún texto puede salir del equipo local, y punto de referencia para medir el rendimiento de modelos *online* más capaces.
  * **Modelo externo (`Groq`, `openai/gpt-oss-120b`):** configuración por defecto que aporta la capacidad necesaria para resolver este caso de uso (`F1 = 1.0`, `critical_fn = 0` en las 30 notas de ejemplo), operando siempre sobre texto previamente anonimizado y a costo `$0`.

* **Postprocesamiento determinista (`postprocessing/`):**
  La redacción del aviso se hace de forma programática, y la decisión final se delega a un médico.
  * `QuoteVerifier`: exige que cada cita para `cumple` o `no_cumple` exista literalmente en `RedactedNote.text`; si el modelo la inventa o parafrasea, el criterio se degrada automáticamente a `sin_info` (R3 / R5).
  * `DecisionEngine`: aplica las reglas de precedencia de EST-01, normaliza `embarazo -> no_aplica` según sexo biológico (`N231`) y asigna el código CIE-10 `E11` cuando corresponde.
  * `AlertBuilder`: genera el aviso mediante una plantilla controlada de máximo 60 palabras usando solo `PAC-###`, vuelve a validar ausencia de PII con `RegexRedactor` e inicializa el estado de seguimiento (`pendiente`), exponiendo `record_action()` para registrar la acción del médico (`visto`, `acepto_evaluar`, `descarto`) desde una interfaz o integración externa.

---

## 2. Resguardos de Privacidad (R6 / CA3)

1. **Anonimización local previa:** Antes de cualquier extracción, `PiiRedactor` ejecuta localmente:
   * `RegexRedactor`: oculta RUT/RUN (con o sin puntos/guion, sin restringir por dígito verificador para cubrir datos ficticios), teléfonos chilenos (móvil/fijo) y correos electrónicos con placeholders tipados (`[RUT]`, `[PHONE]`, `[EMAIL]`).
   * `NerRedactor`: detecta nombres propios (`PER`/`PERSON`) con `spaCy` (`es_core_news_md`) y los reemplaza por `[PERSON]`, protegiendo términos médicos y encabezados frecuentes mediante una *allowlist* clínica.
2. **Auditoría sin almacenamiento de secretos:** `PiiMatch` registra únicamente tipo de entidad, offsets (`start`, `end`) y fuente (`regex`/`ner`), sin persistir el texto sensible original.
3. **Defensa en profundidad:** `AlertBuilder` vuelve a pasar el mensaje final por `RegexRedactor` y aborta si detecta algún patrón sensible.
4. **Validación automatizada:** En `tests/test_acceptance.py` (`test_ca3_pii_redacted_from_outputs_and_external_llm_payload`) se procesan las 10 notas con PII de `notas_clinicas.csv` y se verifica que ningún dato personal aparezca en `RedactedNote`, en el *prompt* enviado al LLM, en las citas ni en los avisos.

---

## 3. Evaluación y Resultados (R8 / CA7)

### Métricas elegidas y justificación

Dado que el costo de los errores es **asimétrico** (es peor perder un candidato que pedir revisión manual), la evaluación se estructura en **dos niveles**:

1. **Métricas principales (asimétrica — R5 / CA1):**
   * **`critical_fn` (Falsos Negativos Críticos):** número de pacientes etiquetados como `candidato` que fueron descartados como `no_candidato`. Es el error más grave del problema y CA1 exige que sea `0`.
   * **`candidate_recall`:** proporción de candidatos reales identificados directamente como `candidato` (sin caer en `revisar` ni en `no_candidato`).
   * **`quote_verified_rate`:** proporción de criterios respaldados por una cita literal verificada por `QuoteVerifier` (CA2 exige `1.0` en la salida final).
2. **Métrica secundaria de desempeño global (desempate):**
   * **`macro_f1` (y `accuracy` como referencia):** un modelo trivial que enviara todas las notas a `revisar` cumpliría `critical_fn = 0`, pero saturaría al médico. Una vez satisfecha la restricción de seguridad, `macro_f1` mide el desempeño equilibrado en las tres clases desbalanceadas (`10 candidato`, `14 no_candidato`, `6 revisar`), penalizando tanto alertas excesivas como la incapacidad de detectar notas incompletas.

### Comparativa en las 30 notas etiquetadas (`data/03_processed/evaluation_comparison.csv`)

| Run ID | Estrategia / Modelo | Notas | Accuracy | Macro F1 | Candidate Recall | Critical FN (CA1) | Quote Verified Rate | Prompt Tokens | Completion Tokens | Costo (USD) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `baseline_v1` | `keyword_baseline` | 30 | 0.5000 | 0.3123 | 0.0000 | **10** | 1.0000 | 0 | 0 | $0.00 |
| `ollama_qwen2.5_3b_v1` | `llm_qwen2.5:3b` (local) | 30 | 0.3000 | 0.2350 | 0.0000 | **1** | 0.6048 | 31,674 | 5,951 | $0.00 |
| **`groq_gpt_oss_120b_v1`** | **`llm_openai/gpt-oss-120b` (Groq)** | **30** | **1.0000** | **1.0000** | **1.0000** | **0** | **1.0000** | **31,666** | **23,465** | **$0.00** |

**Nota**: el modelo qwen2.5 es bastante pequeño, si se prefiere la alternativa del LLM local, se podrían obtener mejores resultados con un modelo más grande.

### Ejecución sobre las 60 notas completas (`final_groq_60notas`)

Al correr el pipeline configurado por defecto (`openai/gpt-oss-120b` en Groq) sobre el paquete completo de 60 notas:
* **Distribución total:** `20 candidato`, `28 no_candidato`, `12 revisar` (`32` avisos generados).
* **Consistencia:** En las 30 notas etiquetadas se mantuvieron los `30/30` aciertos y en las 30 notas sin etiqueta se obtuvo la misma distribución balanceada (`10 / 14 / 6`), con `0` citas no literales, `0` fugas de PII y `0` avisos fuera del límite de 60 palabras.

---

## 4. Análisis de Errores Explicados (CA7)

Para cumplir con el análisis de errores por criterio, se documentan tres patrones concretos observados durante la evaluación sobre las 30 notas etiquetadas (uno usando el *baseline* de reglas y dos con el modelo local `qwen2.5:3b`):

1. **Ceguera a negaciones en `keyword_baseline` (`insulina`: 27/30 errores; `embarazo`: 6/30 errores):**
   Al buscar coincidencias literales de palabras clave, el *baseline* interpretó frases negativas (*«No usa insulina»*, *«Sin insulina»*, *«descarta embarazo»*) como exclusiones. Esto provocó que los **10 candidatos reales** fueran descartados erróneamente como `no_candidato` (`critical_fn = 10`). Nota: este es uno de los errores observados en el modo baseline, no el único.

2. **Falla en evaluación de rangos numéricos en el modo local (`ollama_qwen2.5:3b` — `edad`: 15/30 errores):**
   El modelo local de 3B cometió errores aritméticos básicos al evaluar el rango etario de inclusión (40–75 años), clasificando 11 edades válidas como `no_cumple`, 3 como `no_aplica` (etiqueta inválida para inclusión) y 1 fuera de rango como `cumple` (`NOTA-021`). Este patrón causó el único falso negativo crítico del modelo local en **`NOTA-035`** (`candidato -> no_candidato`).

3. **Parafraseo de citas en el modo local (`ollama_qwen2.5:3b` — `quote_verified_rate = 0.6048`):**
   En 83 de 210 criterios evaluados (~2,8 por nota), el modelo de 3B alteró palabras al copiar las citas o repitió valores del ejemplo JSON del *system prompt* (`hba1c -> sin_info` en 27 casos, `embarazo -> no_aplica` en 6 mujeres ≤ 50 años). Como `QuoteVerifier` degrada toda cita no literal a `sin_info`, esto provocó una cascada artificial hacia `revisar` en candidatos válidos (ej. `NOTA-003`, `NOTA-006`, `NOTA-010`, `NOTA-022`), dejando `candidate_recall = 0.0`.

4. **Sensibilidad del NER a formato de los nombres (pruebas adicionales):**
   En `notebooks/02_stress_test_cases.ipynb`, `es_core_news_md` dejó pasar nombres propios escritos completamente en mayúsculas (ej. `RODRIGO ANDRÉS MUÑOZ VERA` en `STRESS-02`). Para solucionar estos problemas en producción, usaría un modelo NER más fuerte, preferiblemente entrenado en datos clínicos (ej. corpus MEDDOCAN).

**Nota:** Al ejecutar el programa con el modelo online (`openai/gpt-oss-120b`) vía Groq, se registraron **0 errores** sobre las 30 notas etiquetadas (`accuracy = 1.0`, `macro_f1 = 1.0`, `critical_fn = 0`, `quote_verified_rate = 1.0`). El error 1 es usando el baseline, y los errores 2 y 3 son usando un modelo local. El error 4 es con el modelo online, pero con un caso de prueba generado adicional a los que venían en el proyecto.

---

## 5. Análisis de Costos

* **Costo de ejecución actual:** **`$0.00 USD` por nota**, tanto en la configuración por defecto (**Groq Free Tier** con `openai/gpt-oss-120b`) como en la alternativa 100 % offline (**Ollama**).
* **Consumo real medido por nota (`openai/gpt-oss-120b`):**
  * Entrada: `31,666 / 30` ≈ **1,056 tokens/nota**.
  * Salida: `23,465 / 30` ≈ **782 tokens/nota** (casi 4× los ~198 tokens/nota de `qwen2.5:3b`, debido a los *reasoning tokens* internos del modelo).
* **Proyección en API paga (referencia):** En un proveedor comercial con tarifas típicas de modelos medianos/grandes (ej. `$0.15 / 1M` tokens de entrada y `$0.60 / 1M` tokens de salida), el costo estimado sería de **~$0.00063 USD por nota** (~`$0.63 USD` por cada 1,000 notas revisadas). Para producción a escala, usaría modelos sin razonamiento, ya que la tarea no es tan compleja como para necesitarlos.

---

## 6. Límites Conocidos y Posibles Mejoras

## 6. Límites Conocidos y Posibles Mejoras

* **NER generalista vs. NER clínico (sensibilidad a formato):** `es_core_news_md` (~40 MB) fue elegido por ser liviano y rápido sin requerir PyTorch (~2 GB). Sin embargo, al estar entrenado en corpus de noticias, depende de una *allowlist* para no ocultar términos clínicos y es sensible a cambios de capitalización: en las pruebas de estrés (`notebooks/02_stress_test_cases.ipynb`, caso `STRESS-02`), dejó pasar un nombre completo escrito en mayúsculas (`RODRIGO ANDRÉS MUÑOZ VERA`). En producción debería reemplazarse `NerRedactor` por un Transformer entrenado en dominio clínico en español (**MEDDOCAN / BETO**).
* **Persistencia e integración de avisos:** El estado de respuesta del médico (`visto`, `acepto_evaluar`, `descarto`) está modelado en `AlertBuilder.record_action()` y serializado en JSON. En un entorno clínico real se almacenaría en una base de datos y se integraría como notificación dentro de la ficha clínica electrónica (EHR).
* **Análisis de una sola nota por vez:** El asistente revisa cada nota de forma aislada, sin consultar controles anteriores ni resultados de laboratorio del mismo paciente, cruzar el historial completo reduciría revisiones innecesarias.
* **Reglas del estudio fijas en el código:** Los 7 criterios de EST-01 y la fecha de referencia (`16-12-2026`) están definidos directamente en `prompts.py` y `decision_engine.py`. Para agregar nuevos estudios clínicos sin modificar código, esas reglas deberían cargarse desde un archivo de configuración externo (JSON o YAML).

---

## 7. Instalación y Uso

### Requisitos previos

* Python `>= 3.12`
* [`uv`](https://docs.astral.sh/uv/) para gestión de dependencias y entorno virtual
* API key gratuita de [Groq](https://console.groq.com/keys) (sin tarjeta de crédito) o [Ollama](https://ollama.com/) para ejecución local offline.

### Instalación

```bash
# 1. Instalar dependencias del proyecto y herramientas de desarrollo
uv sync --all-groups

# 2. Descargar el modelo de spaCy en español (~40 MB)
uv run --with pip python -m spacy download es_core_news_md

# 3. Configurar variables de entorno
cp .env.example .env
# Edita .env y agrega tu LLM_API_KEY de Groq (o descomenta el bloque de Ollama)
```

### Comandos principales

```bash
# Ejecutar screening sobre las 60 notas (usa Groq por defecto)
uv run python scripts/run_screening.py --run-id mi_corrida_60notas

# Probar rápidamente con 3 notas
uv run python scripts/run_screening.py --limit 3 --run-id prueba_rapida

# Evaluar y comparar estrategias sobre las 30 notas etiquetadas
uv run python scripts/run_evaluation.py --strategies baseline llm --run-id eval_v1

# Ejecutar pruebas unitarias y de criterios de aceptación (CA1–CA6, 100 % offline)
uv run pytest -v

# Verificar estilo y lint
uv run ruff check .
```

### Inspección visual paso a paso

El notebook **`notebooks/01_pipeline_inspector.ipynb`** permite seleccionar cualquier `nota_id` y visualizar cada etapa con resaltado HTML: detecciones de Regex, entidades crudas de spaCy + *allowlist*, `RedactedNote`, *prompt* exacto enviado al LLM, citas verificadas, decisión contra `etiquetas.csv` y tarjeta del aviso al médico.

```bash
uv run --with jupyter jupyter notebook notebooks/01_pipeline_inspector.ipynb
```

---

## 8. Matriz de Cumplimiento de Criterios de Aceptación

| Criterio | Requisito | Validación en el proyecto |
| :--- | :--- | :--- |
| **CA1** | Ninguno de los 10 candidatos queda como `no_candidato` | `critical_fn = 0` en `groq_gpt_oss_120b_v1` y automatizado en `tests/test_acceptance.py` |
| **CA2** | Todas las citas de salida aparecen literalmente en la nota | `QuoteVerifier` + `quote_verified_rate = 1.0` + `test_ca2_*` |
| **CA3** | Ningún dato personal de las 10 notas con PII sale al LLM o salida | `PiiRedactor` (Regex + NER) + tipado `RedactedNote` + `test_ca3_*` |
| **CA4** | Nota sin HbA1c → `hba1c = sin_info` y `resultado = revisar` | `DecisionEngine` + `test_ca4_*` |
| **CA5** | Nota con uso de insulina → `insulina = cumple` con cita y `no_candidato` | `DecisionEngine` + `test_ca5_*` |
| **CA6** | Aviso ≤ 60 palabras, sin PII y con código `PAC-###` | `AlertBuilder` + `test_ca6_*` |
| **CA7** | README con métricas del asistente, baseline y 3 errores explicados | Secciones 3 y 4 de este `README.md` |

---

## 9. Estructura del Repositorio

```text
estudios-clinicos/
├── data/
│   ├── 01_raw/
│   ├── 02_intermediate/
│   └── 03_processed/
│       ├── evaluation_comparison.csv
│       └── runs/
├── docs/
│   └── architecture.jpeg
├── notebooks/
│   └── 01_pipeline_inspector.ipynb
├── scripts/
│   ├── run_screening.py
│   └── run_evaluation.py
├── src/
│   └── clinical_screener/
│       ├── config.py
│       ├── pipeline.py
│       ├── schemas/
│       ├── privacy/
│       ├── llm/
│       ├── extraction/
│       ├── postprocessing/
│       ├── evaluation/
│       └── io/
├── tests/
│   ├── test_privacy.py
│   ├── test_postprocessing.py
│   └── test_acceptance.py
├── .env.example
├── pyproject.toml
└── README.md
```

| Ruta | Descripción |
| :--- | :--- |
| `data/01_raw/` | Datos originales del desafío sin modificar (`notas_clinicas.csv`, `etiquetas.csv`, `criterios_EST-01.md`). |
| `data/02_intermediate/` | Caché local de notas anonimizadas. |
| `data/03_processed/` | Tabla comparativa (`evaluation_comparison.csv`) y carpetas inmutables por corrida en `runs/`. |
| `docs/` | Diagrama de arquitectura del pipeline (`architecture.jpeg`). |
| `notebooks/` | Inspector visual etapa por etapa (`01_pipeline_inspector.ipynb`). |
| `scripts/` | Puntos de entrada CLI para ejecutar *screening* (`run_screening.py`) y evaluación (`run_evaluation.py`). |
| `src/clinical_screener/` | Paquete principal: configuración (`config.py`), orquestador (`pipeline.py`), contratos Pydantic (`schemas/`), anonimización (`privacy/`), conectores (`llm/`), estrategias (`extraction/`), reglas deterministas (`postprocessing/`), métricas (`evaluation/`) y carga/guardado (`io/`). |
| `tests/` | Pruebas unitarias (`test_privacy.py`, `test_postprocessing.py`) y criterios de aceptación CA1–CA6 (`test_acceptance.py`). |

## 10. Uso de IA

* **IA en la solución:** El LLM se usa en la extracción de los 7 criterios y citas textuales sobre el texto previamente anonimizado (`temperature = 0.0`). Ninguna decisión clínica (`candidato` / `no_candidato` / `revisar`), verificación de citas ni redacción de alertas se delega a un LLM (esa parte es determinista).
* **IA en el desarrollo:** Se utilizó un asistente de IA como apoyo para iterar en el diseño, documentación, pruebas y diagnóstico de errores.

### 11. Resultados sobre el universo completo (60 notas) y ejemplos de aviso

Al ejecutar el flujo completo con la configuración por defecto (`groq` / `openai/gpt-oss-120b`, corrida `data/03_processed/runs/final_groq_60notas/`) sobre las 60 notas del desafío (30 etiquetadas y 30 sin etiqueta), se obtuvieron **32 avisos** (0 avisos para `no_candidato`, 0 fugas de PII y 0 citas no literales):

| Resultado | Etiquetadas (30) | Sin etiqueta (30) | Total (60) | Avisos generados |
| :--- | :---: | :---: | :---: | :---: |
| `candidato` | 10 | 10 | **20** | 20 |
| `revisar` | 6 | 6 | **12** | 12 |
| `no_candidato` | 14 | 14 | **28** | 0 |
| **Total** | **30** | **30** | **60** | **32** |

**Ejemplos de avisos generados (`alerts.json`):**

* **Caso `candidato` (`NOTA-001` | `PAC-301` | 16 / 60 palabras | estado inicial: `pendiente`):**
  > `EST-01 | Paciente PAC-301 (E11): posible candidato. Cumple: edad, diagnóstico DM2, HbA1c. Faltan: ninguno. Evaluar elegibilidad.`

* **Caso `revisar` (`NOTA-013` | `PAC-313` | 16 / 60 palabras | estado inicial: `pendiente`):**
  > `EST-01 | Paciente PAC-313 (E11): revisar. Cumple: edad, diagnóstico DM2, HbA1c. Faltan: otro estudio. Evaluar elegibilidad.`

### 12. Links útiles del repositorio

* Tabla comparativa de estrategias: [`data/03_processed/evaluation_comparison.csv`](data/03_processed/evaluation_comparison.csv)
* Corrida completa de 60 notas y 32 avisos: [`data/03_processed/runs/final_groq_60notas/`](data/03_processed/runs/final_groq_60notas/)
* Inspector paso a paso: [`notebooks/01_pipeline_inspector.ipynb`](notebooks/01_pipeline_inspector.ipynb)
* Pruebas de estrés (PII, negaciones, abreviaturas y bordes): [`notebooks/02_stress_test_cases.ipynb`](notebooks/02_stress_test_cases.ipynb)
