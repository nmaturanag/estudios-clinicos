## Top Criterion Error Patterns

| Criterion | Expected | Predicted | Count |
| :--- | :--- | :--- | ---: |
| hba1c | cumple | sin_info | 27 |
| otro_estudio | no_cumple | sin_info | 27 |
| diagnostico | cumple | sin_info | 26 |
| insulina | no_cumple | sin_info | 21 |
| edad | cumple | no_cumple | 11 |
| embarazo | no_cumple | no_aplica | 6 |
| edad | cumple | no_aplica | 3 |
| diagnostico | no_cumple | sin_info | 3 |
| hba1c | no_cumple | sin_info | 2 |
| otro_estudio | cumple | no_cumple | 2 |

## Note-Level Error Cases (21 total)

- **NOTA-035** [CRITICAL FN]: candidato -> no_candidato (edad: cumple->no_cumple, diagnostico: cumple->sin_info, hba1c: cumple->sin_info, otro_estudio: no_cumple->sin_info)
- **NOTA-003**: candidato -> revisar (edad: cumple->no_aplica, diagnostico: cumple->sin_info, hba1c: cumple->sin_info, insulina: no_cumple->sin_info, otro_estudio: no_cumple->sin_info)
- **NOTA-006**: candidato -> revisar (diagnostico: cumple->sin_info, hba1c: cumple->sin_info, otro_estudio: no_cumple->sin_info)
- **NOTA-009**: no_candidato -> revisar (diagnostico: cumple->sin_info, hba1c: no_cumple->sin_info, insulina: no_cumple->sin_info, otro_estudio: no_cumple->sin_info)
- **NOTA-010**: candidato -> revisar (diagnostico: cumple->sin_info, hba1c: cumple->sin_info, insulina: no_cumple->sin_info, otro_estudio: no_cumple->sin_info)
- **NOTA-012**: no_candidato -> revisar (edad: cumple->no_aplica, diagnostico: cumple->sin_info, hba1c: cumple->sin_info, insulina: no_cumple->sin_info, otro_estudio: cumple->no_cumple)
- **NOTA-019**: revisar -> no_candidato (edad: cumple->no_cumple, diagnostico: cumple->sin_info, hba1c: cumple->sin_info, otro_estudio: no_cumple->sin_info)
- **NOTA-020**: no_candidato -> revisar (diagnostico: no_cumple->sin_info, hba1c: cumple->sin_info, embarazo: no_cumple->no_aplica, insulina: no_cumple->sin_info, otro_estudio: no_cumple->sin_info)
- **NOTA-021**: no_candidato -> revisar (edad: no_cumple->cumple, diagnostico: cumple->sin_info, hba1c: cumple->sin_info, embarazo: no_cumple->no_aplica, insulina: no_cumple->sin_info, otro_estudio: no_cumple->sin_info)
- **NOTA-022**: candidato -> revisar (edad: cumple->no_aplica, diagnostico: cumple->sin_info, hba1c: cumple->sin_info, insulina: no_cumple->sin_info, otro_estudio: no_cumple->sin_info)