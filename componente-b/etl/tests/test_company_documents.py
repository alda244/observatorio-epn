from etl.fuentes.company_documents import (
    _amount,
    document_record,
    document_type,
    extract_facts,
    links_from_pages,
    prioritized,
)


def _pdf(lines: list[str]) -> bytes:
    """PDF mínimo de una página con texto en Helvetica (sin bibliotecas)."""
    text = "BT /F1 11 Tf 72 760 Td " + " ".join(f"({line}) Tj 0 -14 Td" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    body, offsets = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{content}\nendobj\n".encode("latin-1")
    xref = len(body)
    body += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    body += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    body += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    )
    return body


def test_types_follow_link_titles_and_only_same_site_links_are_kept(tmp_path):
    assert document_type("https://a.ec/x.pdf", "Resolución de Papel Comercial") == (
        "prospecto_o_valores"
    )
    assert document_type("https://a.ec/Politica_Cookies.pdf", "") == "legal"
    page = tmp_path / "p.html"
    page.write_text('<a href="/docs/Memoria-2024.pdf">Memoria anual</a>'
                    '<a href="https://otro.com/x.pdf">x</a>'
                    '<a href="https://cdn.acme.ec/c.pdf">Catálogo</a>')  # fmt: skip
    links = links_from_pages([{"url": "https://www.acme.ec/", "path": str(page)}], "acme.ec")
    assert set(links) == {"https://www.acme.ec/docs/Memoria-2024.pdf", "https://cdn.acme.ec/c.pdf"}
    assert [t[2] for t in prioritized(links)] == ["memoria_o_informe_anual", "catalogo_o_brochure"]
    assert _amount("1.234.567,89") == 1234567.89 and _amount("(12,345.00)") == -12345.0


def test_facts_keep_page_and_evidence_and_detect_identity():
    pdf = _pdf(["ACME S.A. RUC 1790000000001", "Informe 2024", "Total activos 1.234.567,89",
                "Contamos con la certificacion ISO 9001", "Fundada en 1985 en Quito",
                "Somos 350 colaboradores"])  # fmt: skip
    facts = extract_facts(pdf, "1790000000001", "ACME S.A.")
    kinds = {f["tipo"]: f for f in facts["hechos"]}
    assert not facts["requiere_ocr"] and facts["anio_probable"] == 2024
    assert kinds["total_activos"]["valor"] == 1234567.89 and kinds["total_activos"]["pagina"] == 1
    assert kinds["certificacion"]["valor"] == "ISO 9001" and kinds["fundacion"]["valor"] == 1985
    assert kinds["colaboradores"]["valor"] == 350 and kinds["ruc"]["valor"] == "1790000000001"
    facts.pop("texto_para_clasificar")
    record = document_record({"expediente": "7", "ruc_referencia": "1790000000001"},
                             "https://acme.ec/i.pdf", "Informe", "memoria_o_informe_anual", pdf,
                             facts)  # fmt: skip
    assert (
        record["datos"]["identidad_en_documento"] == "ruc" and len(record["archivo_sha256"]) == 64
    )
    assert "texto" not in str(record["datos"]).lower()  # el texto del documento no se persiste
