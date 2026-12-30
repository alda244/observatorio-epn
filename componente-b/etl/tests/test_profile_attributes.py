from etl.procesamiento.profile_attributes import company_attributes, page_attributes


def test_social_links_certifications_and_founding_need_company_context(tmp_path):
    html = ('<a href="https://www.facebook.com/acmeec">fb</a>'
            '<a href="https://www.facebook.com/sharer.php?u=x">share</a>'
            '<a href="https://www.linkedin.com/company/acme-ec/">in</a>'
            '<p>Somos una empresa certificada ISO 9001 y fundada en 1985.</p>'
            '<p>Brindamos consultoría en ISO 14001.</p>'
            '<p>Briggs, fundada en 1908 en EE. UU.</p>')  # fmt: skip
    found = page_attributes(html, "https://acme.ec/nosotros", ("acme",))
    assert set(found["redes"]) == {"facebook", "linkedin"}
    assert list(found["certificaciones"]) == ["ISO 9001"]  # la consultoría ISO 14001 no cuenta
    assert found["fundacion"]["anio"] == 1985
    page = tmp_path / "p.html"
    page.write_text(html)
    attributes = company_attributes([{"url": "https://acme.ec/", "path": str(page)}], name="ACME")
    assert attributes["redes_sociales"]["facebook"]["url"] == "https://www.facebook.com/acmeec"
    assert attributes["paginas_analizadas"] == 1
    assert company_attributes([{"url": "x", "path": str(tmp_path / "no.html")}]) == {}
