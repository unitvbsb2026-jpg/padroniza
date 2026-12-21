"""API FastAPI desacoplada do PADRONIZA (prova de conceito da versão web).

Use a fábrica ``create_app`` — nada é inicializado no momento do import:

    uvicorn --factory padroniza.api.main:create_app
"""

from padroniza.api.main import create_app

__all__ = ["create_app"]
