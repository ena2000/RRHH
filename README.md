# RRHH — Rol y asistencia

App en **Python** para ajustar un rol de pago y cruzarlo con la asistencia del mes.

## Bonificaciones

**$350** (siempre) para:

- Carlos Baque
- Guido Baque
- Héctor Baque
- Alexis Guaranda

**$250** para el resto si pasan de **48 h** de horas extra.

El resto del dinero se toma de **fondos / horas 25-50-100** (el **sueldo** y la línea **HORAS EXTRA** sin % **no cambian**). Las horas 25/50/100 se calculan con **sueldo ÷ 240** × 1.25 / 1.50 / 2.00. El **Total Ingresos no cambia**.

## Cómo usarla

1. Cargas el rol (`.xls` o `.xlsx`) de uno o de los 4.
2. Cargas `ASISTENCIA AGOSTO 2026.pdf`.
3. Pulsas **Procesar rol y ajustar asistencia**.
4. Bajas el rol actualizado y la asistencia (o ambos en un ZIP).

En la app también puedes pulsar **Cargar prueba de 4 operarios**, o bajar el ZIP de prueba desde el botón del encabezado.

## Cómo correrla

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn rrhh.web:app --host 127.0.0.1 --port 43126
```

Abre [http://127.0.0.1:43126](http://127.0.0.1:43126).
