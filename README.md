# RRHH — Ajuste de horas extra

App en **Python** para procesar los roles de un mes entero: subes todos los Excel (1, 40 o más), se recortan las horas extra a **48 h** y el valor que sobra pasa a **BONIFICACIONES**. El total de ingresos no cambia. Al final exportas **todos** los Excel ya ajustados en un **ZIP**.

Repositorio: [https://github.com/ena2000/RRHH](https://github.com/ena2000/RRHH)

## Qué hace

1. Cargas todos los roles del mes (`.xls` o `.xlsx`), por ejemplo `Rol_8_BAQUE RONQUILLO HECTOR LUIS.xls`.
2. Lee el desglose de **INGRESOS** de cada archivo.
3. Si las líneas `HORAS EXTRA (… hrs. al 50%)` y `HORAS EXTRA (… hrs. al 100%)` suman más de 48 h:
   - Deja como máximo 48 h extra (primero las del 50%, después las del 100%).
   - Recalcula el valor en dólares con la misma tarifa por hora.
   - Inserta **BONIFICACIONES** justo debajo.
   - **Total Ingresos** queda igual.
4. Pulsas **Exportar todos a ZIP** y te baja un `.zip` con un Excel ajustado por cada rol, **con el mismo tipo de letra, negrita y formato** del archivo que subiste.

Las líneas que dicen solo `HORAS EXTRA` (sin horas en el texto) no entran en el tope y se dejan como están.

## Ejemplo

Rol de BAQUE RONQUILLO HECTOR LUIS:

| Concepto | Original | Ajustado |
| --- | ---: | ---: |
| HORAS EXTRA (33.50 hrs. al 50%) | 103,02 | 103,02 (33,50 h) |
| HORAS EXTRA (67.50 hrs. al 100%) | 276,76 | 59,45 (14,50 h) |
| BONIFICACIONES | — | 217,31 |
| Suma | **379,78** | **379,78** |

33,50 + 67,50 = 101 h. Quedan 48 h extra (33,50 + 14,50) y el resto del dinero pasa a bonificación.

## Cómo correrla

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn rrhh.web:app --host 127.0.0.1 --port 43126
```

Abre [http://127.0.0.1:43126](http://127.0.0.1:43126).

```bash
pip install -r requirements-dev.txt
pytest
```

Hay 3 roles de ejemplo en `ejemplos/` (se generan al arrancar la app).
