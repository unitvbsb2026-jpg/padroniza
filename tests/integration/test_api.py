"""API FastAPI: mesmos serviços do desktop, sem inicialização no import."""

from __future__ import annotations

from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from padroniza.api import create_app  # noqa: E402
from padroniza.config import AppSettings  # noqa: E402
from padroniza.core.contracts import ImportOptions, ProjectCreateInput  # noqa: E402
from padroniza.services import ImportService, ProjectService, TemplateService  # noqa: E402
from padroniza.templates import CRUZETA_IDIB_RESULTADOS_V1  # noqa: E402

pytestmark = pytest.mark.integration


def test_api_lista_e_exporta_com_auditoria(tmp_path: Path) -> None:
    settings = AppSettings(environment="test", root_dir=tmp_path, storage_dir=tmp_path / "st")
    app = create_app(settings)
    with TestClient(app) as client:
        ctx = app.state.ctx
        assert client.get("/api/v1/health").json()["status"] == "ok"
        project = ProjectService(ctx).create_project(ProjectCreateInput(name="API"))
        csv = tmp_path / "d.csv"
        csv.write_text("INSC;NOME\n00012;José\n00013;Ana\n", encoding="utf-8")
        _, tables = ImportService(ctx).import_file(project.id, csv, ImportOptions())
        working = next(t for t in tables if t.layer.value == "WORKING")
        doc = TemplateService(ctx).create_document(
            project.id,
            CRUZETA_IDIB_RESULTADOS_V1.template_id,
            table_ids=[working.id],
            title="Via API",
        )

        assert [p["name"] for p in client.get("/api/v1/projects").json()] == ["API"]
        assert client.get("/api/v1/projects/inexistente").status_code == 404
        docs = client.get(f"/api/v1/projects/{project.id}/documents").json()
        assert docs[0]["title"] == "Via API"
        templates = client.get("/api/v1/templates").json()
        assert CRUZETA_IDIB_RESULTADOS_V1.template_id in {t["template_id"] for t in templates}

        response = client.post(f"/api/v1/documents/{doc.id}/exports", json={"format": "xlsx"})
        assert response.status_code == 200
        body = response.json()
        assert body["approved"] is True and body["integrity_status"] == "APROVADO"
        report = client.get(f"/api/v1/integrity-reports/{body['integrity_report_id']}")
        assert report.json()["exported_row_count"] == 2
        exports = client.get(f"/api/v1/projects/{project.id}/exports").json()
        assert exports[0]["sha256"] == body["sha256"]
        missing = client.post("/api/v1/documents/nao-existe/exports", json={"format": "pdf"})
        assert missing.status_code == 404
