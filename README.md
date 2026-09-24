# RRHH — Rol y asistencia

App en **Python** para ajustar un rol de pago y cruzarlo con la asistencia del mes.

## Prueba de 4 operarios

Solo estos reciben **$350 en BONIFICACIONES**:

- Carlos Baque
- Guido Baque
- Héctor Baque
- Alexis Guaranda

El resto del dinero se reparte en los **demás rubros** (sueldo, fondos de reserva, horas extra 25%, 50% y 100%). Las horas se quedan. El **Total Ingresos no cambia**.

Los demás operarios no se tocan.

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
