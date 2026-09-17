# Ajuste de horas extra en roles de pago

App para leer roles en Excel, recortar las **horas extra a 48 h** y pasar el valor que sobra a **BONIFICACIONES**, sin cambiar el total de ingresos.

## Qué hace

1. Subes uno o varios roles (`.xls` o `.xlsx`), por ejemplo `Rol_8_BAQUE RONQUILLO HECTOR LUIS.xls`.
2. Lee el desglose de **INGRESOS**.
3. Suma las líneas del tipo `HORAS EXTRA (33.50 hrs. al 50%)` y `HORAS EXTRA (67.50 hrs. al 100%)`.
4. Si esas horas pasan de 48:
   - Deja como horas extra como máximo 48 h.
   - Conserva primero las horas al 50% y, con lo que reste del tope, las del 100%.
   - Recalcula el valor en dólares con la misma tarifa por hora del Excel.
   - Inserta **BONIFICACIONES** justo debajo, con la diferencia.
   - **Total Ingresos** queda igual.

Las líneas que dicen solo `HORAS EXTRA` (sin horas en el texto) no entran en el tope de 48 h y se dejan como están.

## Ejemplo

Rol de BAQUE RONQUILLO HECTOR LUIS:

| Concepto | Original | Ajustado |
| --- | ---: | ---: |
| HORAS EXTRA (33.50 hrs. al 50%) | 103,02 | 103,02 (33,50 h) |
| HORAS EXTRA (67.50 hrs. al 100%) | 276,76 | 59,45 (14,50 h) |
| BONIFICACIONES | — | 217,31 |
| Suma | **379,78** | **379,78** |

33,50 + 67,50 = 101 h. Se quedan 48 h extra (33,50 + 14,50) y el resto del dinero pasa a bonificación.

## Cómo correrla

```bash
npm install
npm run generate-examples
npm run dev
```

Abre [http://127.0.0.1:43125](http://127.0.0.1:43125).

Los archivos se procesan **en el navegador**; no se suben a ningún servidor.

```bash
npm test    # pruebas del tope de 48 h y del Excel
npm run build
```

Hay tres roles de ejemplo en `public/ejemplos/` para probar de inmediato.
