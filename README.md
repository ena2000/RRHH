# RRHH — Rol y asistencia

App en **Python** para ajustar un rol de pago y cruzarlo con la asistencia del mes.

## Bonificaciones

**$350** (siempre) para:

- Carlos Baque
- Guido Baque
- Héctor Baque
- Alexis Guaranda

**$250** para el resto si pasan de **48 h** de horas extra.

El resto del dinero se toma de **fondos / horas extra**. Solo el **sueldo** queda fijo: la línea **HORAS EXTRA** (sin %, el 25%) y el desglose 25/100 pasan al **50%** en **todos** (también con menos de 48 h). **FONDOS RESERVA** = (sueldo + bonificación + horas extra) × **0.0833333**. El **Total Ingresos no cambia**. En asistencia no hay jornada en fines de semana ni feriados (puedes indicar feriados extra); comida solo entre **12:00 y 14:00** (25/30/35 min).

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
uvicorn rrhh.web:app --host 0.0.0.0 --port 43126
```

- En este PC: [http://127.0.0.1:43126](http://127.0.0.1:43126)
- En la misma Wi‑Fi/LAN: `http://TU-IP:43126` (ej. la IP de Wi‑Fi que muestra `ipconfig`)

Si otro equipo no conecta, permite el puerto **43126** en el firewall de Windows (red privada).
