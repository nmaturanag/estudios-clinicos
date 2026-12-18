## Top Criterion Error Patterns

| Criterion | Expected | Predicted | Count |
| :--- | :--- | :--- | ---: |
| renal | no_cumple | sin_info | 27 |
| insulina | no_cumple | cumple | 27 |
| otro_estudio | no_cumple | sin_info | 27 |
| embarazo | no_aplica | sin_info | 10 |
| embarazo | no_cumple | cumple | 6 |
| otro_estudio | cumple | sin_info | 2 |
| renal | cumple | sin_info | 2 |
| diagnostico | no_cumple | sin_info | 1 |

## Note-Level Error Cases (15 total)

- **NOTA-003** [CRITICAL FN]: candidato -> no_candidato (renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)
- **NOTA-006** [CRITICAL FN]: candidato -> no_candidato (embarazo: no_aplica->sin_info, renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)
- **NOTA-010** [CRITICAL FN]: candidato -> no_candidato (embarazo: no_aplica->sin_info, renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)
- **NOTA-022** [CRITICAL FN]: candidato -> no_candidato (renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)
- **NOTA-032** [CRITICAL FN]: candidato -> no_candidato (embarazo: no_cumple->cumple, renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)
- **NOTA-035** [CRITICAL FN]: candidato -> no_candidato (renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)
- **NOTA-038** [CRITICAL FN]: candidato -> no_candidato (embarazo: no_cumple->cumple, renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)
- **NOTA-049** [CRITICAL FN]: candidato -> no_candidato (embarazo: no_cumple->cumple, renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)
- **NOTA-051** [CRITICAL FN]: candidato -> no_candidato (embarazo: no_aplica->sin_info, renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)
- **NOTA-052** [CRITICAL FN]: candidato -> no_candidato (embarazo: no_aplica->sin_info, renal: no_cumple->sin_info, insulina: no_cumple->cumple, otro_estudio: no_cumple->sin_info)