from llm_observability.pii import detect, mask


def test_detects_chilean_rut_with_dots_and_dash():
    report = detect("El RUT es 18.456.789-2 y listo.")
    assert report.counts["rut"] == 1
    assert report.has_pii


def test_detects_rut_without_separators():
    report = detect("RUT 184567892")
    assert report.counts["rut"] == 1


def test_detects_email_and_phone():
    text = "Email carolina.mendez@example.cl o telefono +56 9 4521 8830."
    report = detect(text)
    assert report.counts["email"] == 1
    assert report.counts["phone"] == 1


def test_empty_input_returns_empty_report():
    report = detect("")
    assert not report.has_pii
    assert report.total == 0


def test_mask_replaces_each_category_with_typed_token():
    text = "Contacto: carolina.mendez@example.cl, RUT 18.456.789-2."
    masked = mask(text)
    assert "[REDACTED:email]" in masked
    assert "[REDACTED:rut]" in masked
    assert "carolina.mendez@example.cl" not in masked
    assert "18.456.789-2" not in masked


def test_mask_idempotent_on_already_masked_text():
    masked_once = mask("RUT 18.456.789-2")
    masked_twice = mask(masked_once)
    assert masked_once == masked_twice
