"""Punto de entrada: python -m rrhh"""

import uvicorn

if __name__ == "__main__":
    # 0.0.0.0 = accesible en la red local (misma Wi‑Fi/LAN), no solo en este PC.
    uvicorn.run("rrhh.web:app", host="0.0.0.0", port=43126, reload=False)
