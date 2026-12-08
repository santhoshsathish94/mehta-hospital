"""Comprehensive security, clinical boundary, FHIR R4, custom HMS mapping & provenance tests."""
from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from backend.server import CompanionRuntime, make_handler
from features.ai_understanding.provider_protocol import verify_and_ground_fact_box
from features.hms_readonly import HMSReadOnlyConnector
from shared.db import connect_companion_db


def test_hms_is_strictly_readonly_and_external_hms_is_never_seeded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Point MEHTA_HMS_DB at a non-existent production path -> CompanionRuntime MUST NOT create/write it!
    missing_prod_hms = tmp_path / "prod_hms_missing.sqlite3"
    monkeypatch.setenv("MEHTA_HMS_DB", str(missing_prod_hms))
    monkeypatch.setenv("MEHTA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("MEHTA_DEMO_SEED", raising=False)

    with pytest.raises(FileNotFoundError):
        CompanionRuntime()
    assert not missing_prod_hms.exists(), "External MEHTA_HMS_DB must never be created or written!"

    # 2. Normal demo mode creates fixture once and enforces mode=ro + query_only=ON
    monkeypatch.delenv("MEHTA_HMS_DB", raising=False)
    monkeypatch.setenv("MEHTA_DEMO_SCANS_DIR", str(tmp_path / "demo_scans"))
    monkeypatch.setenv("MEHTA_SCANS_DIR", str(tmp_path / "rt_scans"))
    rt = CompanionRuntime()
    guard = rt.hms.verify_readonly_guard()
    assert guard["readonly_verified"] is True
    assert guard["pragma_query_only"] is True
    assert guard["write_attempt_rejected"] is True

    with pytest.raises(sqlite3.OperationalError):
        rt.hms.execute_raw_for_guard_test("DELETE FROM hms_patients WHERE patient_id = 'MH-014825'")


def test_custom_hms_field_mapping_remaps_all_columns(tmp_path: Path) -> None:
    custom_db = tmp_path / "legacy_mehta_hms.sqlite3"
    conn = sqlite3.connect(str(custom_db))
    conn.executescript(
        """
        CREATE TABLE PAT_MST (
            UHID_NO TEXT PRIMARY KEY, PAT_NAME TEXT, AGE_TXT TEXT, GENDER_CD TEXT,
            BIRTH_DT TEXT, BLD_GRP TEXT, UNIT_NAME TEXT, MOB_MASK TEXT, ALLERGY_TXT TEXT, ABHA_ID TEXT
        );
        CREATE TABLE IPD_ENC (
            IP_NO TEXT PRIMARY KEY, UHID_REF TEXT, DEPT_DESC TEXT, WARD_DESC TEXT,
            ROOM_CAT TEXT, BED_CD TEXT, DOC_NAME TEXT, ADM_STATUS TEXT,
            ADM_DT TEXT, DIS_DT TEXT, REASON_TXT TEXT, ICD_CD TEXT
        );
        INSERT INTO PAT_MST VALUES ('MH-900001', 'Test Legacy Patient', '41 yrs', 'Female', '1985-01-01', 'O+', 'Chetpet', '+91 90000', 'None', NULL);
        INSERT INTO IPD_ENC VALUES ('IP-101', 'MH-900001', 'Cardiology', 'CCU', 'Private AC Room', 'C-09', 'Dr. Naveen Raja R', 'Admitted', '2026-04-12T10:00:00', NULL, 'Chest pain evaluation', 'I10');
        """
    )
    conn.commit()
    conn.close()

    map_toml = tmp_path / "custom_map.toml"
    map_toml.write_text(
        """
        [source]
        adapter = "sqlite_readonly_view"
        patients_view = "PAT_MST"
        encounters_view = "IPD_ENC"

        [patient_columns]
        patient_id = "UHID_NO"
        full_name = "PAT_NAME"
        age_display = "AGE_TXT"
        sex = "GENDER_CD"
        dob = "BIRTH_DT"
        blood_group = "BLD_GRP"
        campus = "UNIT_NAME"
        phone_masked = "MOB_MASK"
        known_allergies_hms = "ALLERGY_TXT"
        abha_address = "ABHA_ID"

        [encounter_columns]
        encounter_id = "IP_NO"
        patient_id = "UHID_REF"
        department = "DEPT_DESC"
        ward = "WARD_DESC"
        room_category = "ROOM_CAT"
        bed = "BED_CD"
        assigned_doctor = "DOC_NAME"
        admission_status = "ADM_STATUS"
        admitted_at = "ADM_DT"
        discharged_at = "DIS_DT"
        visit_reason_hms = "REASON_TXT"
        icd10_code = "ICD_CD"
        """,
        encoding="utf-8",
    )

    ro = HMSReadOnlyConnector(custom_db, mapping_toml_path=map_toml)
    pts = ro.list_patients(status="Admitted", campus="Chetpet", query="Naveen")
    assert len(pts) == 1
    assert pts[0]["patient_id"] == "MH-900001"
    assert ro.get_patient("MH-900001")["bed"] == "C-09"
    assert ro.verify_readonly_guard()["readonly_verified"] is True

    # Also verify full CompanionRuntime startup against external legacy HMS via MEHTA_HMS_MAPPING env!
    import os
    old_hms = os.environ.get("MEHTA_HMS_DB")
    old_map = os.environ.get("MEHTA_HMS_MAPPING")
    old_data = os.environ.get("MEHTA_DATA_DIR")
    try:
        os.environ["MEHTA_HMS_DB"] = str(custom_db)
        os.environ["MEHTA_HMS_MAPPING"] = str(map_toml)
        os.environ["MEHTA_DATA_DIR"] = str(tmp_path / "ext_data")
        rt_ext = CompanionRuntime()
        assert rt_ext.hms.list_patients()[0]["patient_id"] == "MH-900001"
    finally:
        if old_hms is None:
            os.environ.pop("MEHTA_HMS_DB", None)
        else:
            os.environ["MEHTA_HMS_DB"] = old_hms
        if old_map is None:
            os.environ.pop("MEHTA_HMS_MAPPING", None)
        else:
            os.environ["MEHTA_HMS_MAPPING"] = old_map
        if old_data is None:
            os.environ.pop("MEHTA_DATA_DIR", None)
        else:
            os.environ["MEHTA_DATA_DIR"] = old_data


def test_http_security_csrf_xss_svg_sandbox_rbac_and_bad_params(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MEHTA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEHTA_DEMO_SCANS_DIR", str(tmp_path / "demo_scans"))
    monkeypatch.setenv("MEHTA_SCANS_DIR", str(tmp_path / "rt_scans"))
    monkeypatch.setenv("MEHTA_QUIET_HTTP", "1")
    monkeypatch.setenv("AI_PROVIDER", "verified_layout_ocr")

    rt = CompanionRuntime()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(rt))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        boot = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/bootstrap").read().decode("utf-8"))
        csrf = boot["csrf_token"]

        # 1. text/plain CSRF POST is rejected with 415
        csrf_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/documents/DOC-MH014825-12/relink",
            data=b'{"new_patient_id":"MH-014902","reason":"csrf"}',
            headers={"Content-Type": "text/plain"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as e1:
            urllib.request.urlopen(csrf_req)
        assert e1.value.code == 415

        # 2. Missing X-CSRF-Token is rejected with 403
        no_tok_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/documents/DOC-MH014825-12/relink",
            data=b'{"new_patient_id":"MH-014902","reason":"csrf"}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as e2:
            urllib.request.urlopen(no_tok_req)
        assert e2.value.code == 403

        # 3. Evil Origin header is rejected with 403
        bad_origin_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/documents/DOC-MH014825-12/relink",
            data=b'{"new_patient_id":"MH-014902","reason":"csrf"}',
            headers={
                "Content-Type": "application/json",
                "X-CSRF-Token": csrf,
                "Origin": "https://evil.example.com",
            },
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as e3:
            urllib.request.urlopen(bad_origin_req)
        assert e3.value.code == 403

        # 4. RBAC: Nurse role cannot confirm clinical AI facts (403)
        first_fact = boot["ai_facts_by_patient"]["MH-014825"][0]["fact_id"]
        nurse_fact_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/ai/facts/{first_fact}/confirm",
            data=b"{}",
            headers={"Content-Type": "application/json", "X-CSRF-Token": csrf, "X-Staff-Role": "nurse"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as e4:
            urllib.request.urlopen(nurse_fact_req)
        assert e4.value.code == 403

        # 4b. RBAC: Doctor role CAN confirm clinical AI facts over HTTP (200)
        doc_fact_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/ai/facts/{first_fact}/confirm",
            data=b"{}",
            headers={"Content-Type": "application/json", "X-CSRF-Token": csrf, "X-Staff-Role": "doctor"},
            method="POST",
        )
        conf_res = json.loads(urllib.request.urlopen(doc_fact_req).read().decode("utf-8"))
        assert conf_res["fact"]["review_status"] == "human_confirmed"

        # 5. SVG upload containing <script> is rejected with 400
        evil_svg = base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>").decode()
        svg_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/documents/upload",
            data=json.dumps({
                "patient_id": "MH-014825",
                "title": "Bad SVG",
                "doc_type": "Doctor's Note",
                "filename": "evil.svg",
                "content_base64": evil_svg,
            }).encode(),
            headers={"Content-Type": "application/json", "X-CSRF-Token": csrf, "X-Staff-Role": "nurse"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as e5:
            urllib.request.urlopen(svg_req)
        assert e5.value.code == 400

        # 6. XSS payload in text_content is escaped safely in SVG & FTS5 search uses sentinel markers (never raw HTML)
        xss_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/documents/upload",
            data=json.dumps({
                "patient_id": "MH-014825",
                "title": "Note",
                "doc_type": "Doctor's Note",
                "text_content": "UniqueTokenXss <img src=x onerror=alert(1)>",
            }).encode(),
            headers={"Content-Type": "application/json", "X-CSRF-Token": csrf, "X-Staff-Role": "nurse"},
            method="POST",
        )
        up_res = json.loads(urllib.request.urlopen(xss_req).read().decode("utf-8"))
        scan_url = f"http://127.0.0.1:{port}/{up_res['document']['scan_path']}"
        with urllib.request.urlopen(scan_url) as scan_resp:
            csp = scan_resp.headers.get("Content-Security-Policy", "")
            assert "sandbox" in csp and "default-src 'none'" in csp

        search_res = json.loads(
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/search?q=UniqueTokenXss").read().decode("utf-8")
        )
        assert len(search_res["hits"]) == 1
        assert "\x01MARK_OPEN\x01" in search_res["hits"][0]["match_snippet"]

        # 7. Bad ?page=abc returns 400 (never 500)
        with pytest.raises(urllib.error.HTTPError) as e7:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/documents/DOC-MH014825-01/lines?page=abc")
        assert e7.value.code == 400

        # 8. DNS-rebinding foreign Host header is rejected on GET /api/bootstrap with 403
        rebind_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/bootstrap",
            headers={"Host": "evil.rebind.attacker.example"},
            method="GET",
        )
        with pytest.raises(urllib.error.HTTPError) as e8:
            urllib.request.urlopen(rebind_req)
        assert e8.value.code == 403

        # 9. Missing X-Staff-Role header on POST is rejected with 403 (never defaults to doctor)
        missing_role_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/ai/facts/{first_fact}/confirm",
            data=b"{}",
            headers={"Content-Type": "application/json", "X-CSRF-Token": csrf},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as e9:
            urllib.request.urlopen(missing_role_req)
        assert e9.value.code == 403

        # 10. Obfuscated entity javascript URI (java&#9;script:) and nested data:image/svg+xml are rejected
        for payload in (
            b"<svg xmlns='http://www.w3.org/2000/svg'><a href='java&#9;script:alert(1)'>x</a></svg>",
            b"<svg xmlns='http://www.w3.org/2000/svg'><image href='data:image/svg+xml;base64,PHN2Zz4='/></svg>",
        ):
            obf_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/documents/upload",
                data=json.dumps({
                    "patient_id": "MH-014825",
                    "title": "Obfuscated SVG",
                    "doc_type": "Doctor's Note",
                    "filename": "obf.svg",
                    "content_base64": base64.b64encode(payload).decode(),
                }).encode(),
                headers={"Content-Type": "application/json", "X-CSRF-Token": csrf, "X-Staff-Role": "nurse"},
                method="POST",
            )
            with pytest.raises(urllib.error.HTTPError) as e_obf:
                urllib.request.urlopen(obf_req)
            assert e_obf.value.code == 400

        # 11. Case-insensitive /Scans/... path on Windows still receives strict sandbox CSP
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/Scans/DOC-MH014825-01_p1.svg") as cap_resp:
            assert "sandbox" in cap_resp.headers.get("Content-Security-Policy", "")
    finally:
        srv.shutdown()


def test_multipage_immutability_append_only_audit_and_valid_fhir_r4(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MEHTA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEHTA_DEMO_SCANS_DIR", str(tmp_path / "demo_scans"))
    monkeypatch.setenv("MEHTA_SCANS_DIR", str(tmp_path / "rt_scans"))
    monkeypatch.setenv("AI_PROVIDER", "verified_layout_ocr")

    rt = CompanionRuntime()

    # 1. Multi-page integrity checks ALL pages (tampering with Page 2 is detected!)
    integ_ok = rt.doc_store.verify_document_integrity("DOC-MH014825-01")
    assert integ_ok["intact"] is True and integ_ok["pages_verified"] == 2
    p2_file = tmp_path / "demo_scans" / "DOC-MH014825-01_p2.svg"
    orig_p2 = p2_file.read_bytes()
    p2_file.write_bytes(orig_p2 + b"<!-- tamper -->")
    assert rt.doc_store.verify_document_integrity("DOC-MH014825-01")["intact"] is False
    p2_file.unlink()
    assert rt.doc_store.verify_document_integrity("DOC-MH014825-01")["intact"] is False
    p2_file.write_bytes(orig_p2)

    # 2. Append-only audit_history triggers reject UPDATE and DELETE
    conn = connect_companion_db(rt.config.companion_db_path)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE audit_history SET actor = 'tampered'")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM audit_history")
    finally:
        conn.close()

    # 3. Non-diagnostic flag rule: Temperature without [H] on sheet has empty flag, while WBC with [H] has flag='H'
    picu_facts = rt.ai_service.list_patient_facts("MH-015018")
    picu_temp = next(f for f in picu_facts if f["label"] == "Temperature")
    assert picu_temp["flag"] == "", "Must never invent 'H' flag when [H] is not printed on the source sheet!"

    ped_facts = rt.ai_service.list_patient_facts("MH-014825")
    wbc_fact = next(f for f in ped_facts if f["label"] == "Total WBC Count")
    assert wbc_fact["flag"] == "H"
    assert wbc_fact["ucum_unit"] == "/uL"

    # Correct a fact -> FHIR Observation status becomes 'corrected' and valueQuantity is numeric UCUM
    rt.ai_service.correct_fact(
        fact_id=picu_temp["fact_id"],
        new_value="37.7",
        reviewer="Dr. Sasidaran K",
        note="Verified bedside chart",
    )
    fhir = rt.build_fhir_for_patient("MH-015018")
    assert fhir["resourceType"] == "Bundle" and fhir["type"] == "collection"
    assert "meta" not in fhir  # No invalid DocumentBundle profile claim without Composition
    assert all(e["fullUrl"].startswith("urn:uuid:") for e in fhir["entry"])

    doc_refs = [e["resource"] for e in fhir["entry"] if e["resource"]["resourceType"] == "DocumentReference"]
    assert len(doc_refs) == 1
    att = doc_refs[0]["content"][0]["attachment"]
    assert "pages" not in att
    expected_sha1_b64 = base64.b64encode(hashlib.sha1(rt.doc_store.get_page_bytes("DOC-MH015018-01", 1)).digest()).decode()
    assert att["hash"] == expected_sha1_b64
    assert "+" in doc_refs[0]["date"] or doc_refs[0]["date"].endswith("Z")

    obs_list = [e["resource"] for e in fhir["entry"] if e["resource"]["resourceType"] == "Observation"]
    corr_obs = next(o for o in obs_list if o["id"] == picu_temp["fact_id"])
    assert corr_obs["status"] == "corrected"
    assert corr_obs["valueQuantity"]["value"] == 37.7
    assert corr_obs["valueQuantity"]["code"] == "Cel"
