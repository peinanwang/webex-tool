import io

from docx import Document

from shared import db, export
from tests.test_api import client  # noqa: F401  (the API test client fixture)

MD = """## Summary · Mon Oct 26, 09:00–17:30
3 high priority · 12 regular

**Release moved to Thursday.**

### Highlights
- Bob needs **sign-off** by 3pm
- See [the plan](https://example.com/plan)
"""


def test_to_text_strips_markdown():
    text = export.to_text(MD)
    assert "SUMMARY · MON OCT 26" in text and "Release moved to Thursday." in text
    assert "• Bob needs sign-off by 3pm" in text and "the plan (https://example.com/plan)" in text
    assert "**" not in text and "#" not in text


def test_to_docx_keeps_headings_bullets_and_bold():
    doc = Document(io.BytesIO(export.to_docx(MD)))
    paras = [(p.style.name, p.text) for p in doc.paragraphs]
    assert ("Heading 2", "Summary · Mon Oct 26, 09:00–17:30") in paras
    assert ("List Bullet", "Bob needs sign-off by 3pm") in paras
    bold = [r.text for p in doc.paragraphs for r in p.runs if r.bold]
    assert "Release moved to Thursday." in bold and "sign-off" in bold


def test_download_endpoint(client):
    row = db.add_summary("on_demand", "2026-10-26T09:00:00.000Z", "2026-10-26T17:30:00.000Z", "all", MD, {})
    resp = client.get(f"/api/summaries/{row['id']}/download?format=docx")
    assert resp.status_code == 200 and resp.content[:2] == b"PK"  # a .docx is a zip file
    assert f'filename="summary-{row["id"]}-2026-10-26.docx"' in resp.headers["content-disposition"]
    resp = client.get(f"/api/summaries/{row['id']}/download?format=txt")
    assert resp.text.startswith("SUMMARY") and resp.headers["content-type"].startswith("text/plain")
    assert client.get(f"/api/summaries/{row['id']}/download?format=pdf").status_code == 400
    assert client.get("/api/summaries/999/download").status_code == 404
    assert client.get(f"/api/summaries/{row['id']}").json()["downloads"]["docx"].endswith("format=docx")
