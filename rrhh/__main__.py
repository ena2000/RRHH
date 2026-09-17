"""Punto de entrada: python -m rrhh.web"""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("rrhh.web:app", host="127.0.0.1", port=43126, reload=False)
