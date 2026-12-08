/* Mehta Hospital – Hospital Companion Frontend
 * Operates seamlessly against:
 *   1. Local on-premises Python server (`backend/server.py` — live SQLite mode=ro + FTS5)
 *   2. Static GitHub Pages snapshot (`data/seed_snapshot.json`)
 * Supports both Zero-AI mode (`AI_PROVIDER=off`, where AI chrome is cleanly omitted)
 * and Optional Swappable AI mode (`Online` | `Busy` | `Offline` with queue replay).
 */
(function () {
  "use strict";

  const state = {
    liveApi: false,
    topView: "companion",
    role: "doctor",
    patientSubTab: "overview",
    selectedPatientId: "MH-014825",
    selectedDocId: "DOC-MH014825-01",
    selectedPage: 1,
    highlightRegionPx: null,
    highlightLabel: "",
    searchQuery: "",
    statusFilter: "all",
    campusFilter: "all",
    ftsHits: [],
    shaVerifiedBanner: "",
    layoutMode: "split", // "split" | "center-full" | "doc-full" (desktop >= 1221px)
    tabletPane: "summary", // "summary" | "document" (tablet 681px - 1220px)
    mobileStage: "list", // "list" | "summary" | "document" (phone <= 680px)
    zoomPct: 100,
    data: null,
  };

  const els = {
    tabCompanion: document.getElementById("tab-companion"),
    tabQueue: document.getElementById("tab-queue"),
    tabDirectory: document.getElementById("tab-directory"),
    mtabPatients: document.getElementById("mtab-patients"),
    mtabQueue: document.getElementById("mtab-queue"),
    mtabDirectory: document.getElementById("mtab-directory"),
    mnavReviewCount: document.getElementById("mnav-review-count"),
    viewCompanion: document.getElementById("view-companion"),
    viewDirectory: document.getElementById("view-directory"),
    roleSelect: document.getElementById("role-select"),
    navReviewCount: document.getElementById("nav-review-count"),
    aiHeaderPill: document.getElementById("ai-header-pill"),
    aiHeaderDot: document.getElementById("ai-header-dot"),
    aiHeaderLabel: document.getElementById("ai-header-label"),
    aiRuntimeBanner: document.getElementById("ai-runtime-banner"),
    patientSearch: document.getElementById("patient-search"),
    filterStatus: document.getElementById("filter-status"),
    filterCampus: document.getElementById("filter-campus"),
    patientCountLbl: document.getElementById("patient-count-lbl"),
    ftsResultsBox: document.getElementById("fts-results-box"),
    patientList: document.getElementById("patient-list"),
    centerPanel: document.getElementById("center-panel"),
    scanDrawer: document.getElementById("scan-drawer"),
    drawerDocTitle: document.getElementById("drawer-doc-title"),
    scanStage: document.getElementById("scan-stage"),
    btnZoomOut: document.getElementById("btn-zoom-out"),
    btnZoomReset: document.getElementById("btn-zoom-reset"),
    btnZoomIn: document.getElementById("btn-zoom-in"),
    btnVerifySha: document.getElementById("btn-verify-sha"),
    btnToggleDocFull: document.getElementById("btn-toggle-doc-full"),
    modalBackdrop: document.getElementById("modal-backdrop"),
    modalTitle: document.getElementById("modal-title"),
    modalBody: document.getElementById("modal-body"),
    modalForm: document.getElementById("modal-form"),
    modalClose: document.getElementById("modal-close"),
    modalCancel: document.getElementById("modal-cancel"),
    modalSubmit: document.getElementById("modal-submit"),
  };

  let activeModalHandler = null;

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderSafeSnippet(raw) {
    return esc(raw || "")
      .replace(/\x01MARK_OPEN\x01/g, "<mark>")
      .replace(/\x01MARK_CLOSE\x01/g, "</mark>");
  }

  async function sha256HexBrowser(textOrBytes) {
    const data = typeof textOrBytes === "string" ? new TextEncoder().encode(textOrBytes) : textOrBytes;
    if (window.crypto && window.crypto.subtle) {
      const digest = await window.crypto.subtle.digest("SHA-256", data);
      return Array.from(new Uint8Array(digest))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
    }
    return "sha256-unavailable-insecure-context";
  }

  async function apiPost(url, bodyObj, roleOverride) {
    const csrf = (state.data && state.data.csrf_token) || "";
    const roleHdr = roleOverride || state.role || "doctor";
    return fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrf,
        "X-Staff-Role": roleHdr,
      },
      body: JSON.stringify(bodyObj || {}),
    });
  }

  async function loadBootstrap() {
    try {
      const r = await fetch("/api/bootstrap", { cache: "no-store" });
      if (r.ok) {
        state.data = await r.json();
        state.liveApi = true;
        ensureValidSelection();
        renderAll();
        return;
      }
    } catch (_) {
      /* Static GitHub Pages fallback */
    }
    const r2 = await fetch("data/seed_snapshot.json", { cache: "no-store" });
    state.data = await r2.json();
    state.liveApi = false;
    ensureValidSelection();
    renderAll();
  }

  function ensureValidSelection() {
    if (!state.data) return;
    const pts = state.data.patients || [];
    if (!pts.some((p) => p.patient_id === state.selectedPatientId) && pts.length) {
      state.selectedPatientId = pts[0].patient_id;
    }
    const pDocs = getPatientDocs(state.selectedPatientId);
    if (!pDocs.some((d) => d.doc_id === state.selectedDocId)) {
      state.selectedDocId = pDocs.length ? pDocs[0].doc_id : null;
      state.selectedPage = 1;
      state.highlightRegionPx = null;
    }
  }

  function getPatient(pid) {
    return (state.data.patients || []).find((p) => p.patient_id === pid) || null;
  }

  function getPatientDocs(pid) {
    return (state.data.documents || []).filter((d) => d.patient_id === pid);
  }

  function getDoc(docId) {
    return (state.data.documents || []).find((d) => d.doc_id === docId) || null;
  }

  function getPatientFacts(pid) {
    if (!isAiVisible()) return [];
    const docIds = new Set(
      getPatientDocs(pid)
        .filter((d) => !d.needs_association_review)
        .map((d) => d.doc_id)
    );
    const allFactsObj = state.data.ai_facts_by_patient || {};
    const flat = Object.values(allFactsObj).flat();
    return flat.filter((f) => docIds.has(f.source_doc_id));
  }

  function isAiVisible() {
    const ai = (state.data && state.data.ai) || {};
    return Boolean(ai.enabled && ai.state !== "disabled" && ai.provider !== "off");
  }

  function recomputeCounts() {
    const docs = state.data.documents || [];
    state.data.review_queue_documents = docs.filter((d) => d.needs_association_review);
    for (const p of state.data.patients || []) {
      const pd = docs.filter((d) => d.patient_id === p.patient_id);
      p.document_count = pd.length;
      p.review_needed_count = pd.filter((d) => d.needs_association_review).length;
    }
  }

  function isPhoneViewport() {
    return window.matchMedia && window.matchMedia("(max-width: 680px)").matches;
  }

  function isTabletViewport() {
    return window.matchMedia && window.matchMedia("(min-width: 681px) and (max-width: 1220px)").matches;
  }

  function setMobileStage(nextStage, pushHist) {
    state.mobileStage = nextStage;
    state.tabletPane = nextStage === "document" ? "document" : "summary";
    if (pushHist && (isPhoneViewport() || isTabletViewport()) && window.history && window.history.pushState) {
      window.history.pushState(
        { mobileStage: state.mobileStage, tabletPane: state.tabletPane, topView: state.topView },
        ""
      );
    }
  }

  function renderAll() {
    if (!state.data) return;
    recomputeCounts();
    renderHeaderAndBanners();

    const isDir = state.topView === "directory";
    const isQueueNav = !isDir && state.role === "nurse";
    const onPatientTab = !isDir && !isQueueNav;

    els.tabCompanion.classList.toggle("active", onPatientTab);
    if (els.tabQueue) els.tabQueue.classList.toggle("active", isQueueNav);
    if (els.tabDirectory) els.tabDirectory.classList.toggle("active", isDir);

    if (els.mtabPatients) els.mtabPatients.classList.toggle("active", onPatientTab);
    if (els.mtabQueue) els.mtabQueue.classList.toggle("active", isQueueNav);
    if (els.mtabDirectory) els.mtabDirectory.classList.toggle("active", isDir);

    els.viewCompanion.dataset.mobileStage = state.mobileStage;
    els.viewCompanion.dataset.tabletPane =
      state.role === "doctor" || state.role === "nurse" ? state.tabletPane : "summary";
    document.body.classList.toggle(
      "mobile-doc-fullscreen",
      !isDir && isPhoneViewport() && state.mobileStage === "document"
    );

    els.viewCompanion.hidden = isDir;
    if (els.viewDirectory) els.viewDirectory.hidden = !isDir;

    if (isDir) {
      renderDirectoryAndStandardsView();
      return;
    }

    renderPatientDirectory();
    renderCenterRolePanel();
    renderScanDrawer();
  }

  function renderHeaderAndBanners() {
    const revCount = (state.data.review_queue_documents || []).length;
    els.navReviewCount.hidden = revCount === 0;
    els.navReviewCount.textContent = String(revCount);
    if (els.mnavReviewCount) {
      els.mnavReviewCount.hidden = revCount === 0;
      els.mnavReviewCount.textContent = String(revCount);
    }

    if (els.roleSelect) {
      els.roleSelect.value = state.role;
    }

    const ai = state.data.ai || { enabled: false, state: "disabled", provider: "off" };
    if (!isAiVisible()) {
      // When AI_PROVIDER=off, AI UI chrome is cleanly omitted (not shown as broken/offline)
      els.aiHeaderPill.hidden = true;
      els.aiRuntimeBanner.innerHTML = "";
      return;
    }

    els.aiHeaderPill.hidden = false;
    els.aiHeaderDot.className = "dot";
    if (ai.state === "online") {
      els.aiHeaderDot.classList.add("dot-green");
      els.aiHeaderLabel.textContent = "AI Online";
      els.aiRuntimeBanner.innerHTML = "";
    } else if (ai.state === "busy") {
      els.aiHeaderDot.classList.add("dot-amber");
      els.aiHeaderLabel.textContent = `AI Busy (${ai.queued_count || 0})`;
      els.aiRuntimeBanner.innerHTML = `
        <div class="info-banner banner-amber">
          <div><strong>AI Service Busy:</strong> Patient lookup, HMS sync, document scanning, viewing, and staff re-linking continue at full speed. New pages queue automatically.</div>
          <button type="button" class="btn btn-sm" data-action="set-ai-mode" data-mode="online">Restore Online</button>
        </div>`;
    } else if (ai.state === "offline") {
      els.aiHeaderDot.classList.add("dot-red");
      els.aiHeaderLabel.textContent = `AI Offline (${ai.queued_count || 0} Queued)`;
      els.aiRuntimeBanner.innerHTML = `
        <div class="info-banner banner-amber">
          <div><strong>AI Service Unavailable (Section 7):</strong> All core hospital workflows remain 100% active. ${ai.queued_count || 0} newly scanned document(s) are queued for extraction when AI resumes.</div>
          <div style="display:flex;gap:8px;">
            <button type="button" class="btn btn-sm btn-primary" data-action="replay-ai-queue">Resume AI &amp; Process Queue</button>
          </div>
        </div>`;
    }
  }

  function renderPatientDirectory() {
    const q = state.searchQuery.trim().toLowerCase();
    const filtered = (state.data.patients || []).filter((p) => {
      if (state.statusFilter !== "all" && p.admission_status !== state.statusFilter) return false;
      if (state.campusFilter !== "all" && p.campus !== state.campusFilter) return false;
      if (!q) return true;
      const hay = `${p.patient_id} ${p.full_name} ${p.department} ${p.bed} ${p.assigned_doctor}`.toLowerCase();
      if (hay.includes(q)) return true;
      return state.ftsHits.some((h) => h.patient_id === p.patient_id);
    });

    els.patientCountLbl.textContent = `${filtered.length} patient${filtered.length === 1 ? "" : "s"}`;

    if (q && state.ftsHits.length > 0) {
      els.ftsResultsBox.hidden = false;
      els.ftsResultsBox.innerHTML = `
        <div style="font-size:11.5px;font-weight:700;color:var(--mehta-blue-deep);margin-bottom:5px;">
          Document Text Matches (Rung 0 · SQLite FTS5)
        </div>
        ${state.ftsHits
          .slice(0, 4)
          .map(
            (h) => `
          <div style="font-size:12px;padding:5px 0;border-top:1px solid #E2ECF5;">
            <button type="button" class="source-jump" data-action="open-doc" data-pid="${esc(h.patient_id)}" data-doc="${esc(h.doc_id)}" data-page="1">
              ${esc(h.patient_id)} · ${esc(h.title)} ↗
            </button>
            <div style="color:var(--muted);margin-top:2px;">${renderSafeSnippet(h.match_snippet)}</div>
          </div>`
          )
          .join("")}
      `;
    } else {
      els.ftsResultsBox.hidden = true;
      els.ftsResultsBox.innerHTML = "";
    }

    els.patientList.innerHTML = filtered
      .map((p) => {
        const active = p.patient_id === state.selectedPatientId ? "active" : "";
        const stClass =
          p.admission_status === "Admitted"
            ? "st-admitted"
            : p.admission_status === "OP Consultation"
            ? "st-op"
            : "st-discharged";
        return `
        <button type="button" class="patient-item ${active}" data-select-pid="${esc(p.patient_id)}">
          <div class="p-row-top">
            <span class="p-uhid">${esc(p.patient_id)}</span>
            <span class="p-status ${stClass}">${esc(p.admission_status)}</span>
          </div>
          <div class="p-name">${esc(p.full_name)}</div>
          <div class="p-meta">
            <span>${esc(p.department)} · Bed ${esc(p.bed)}</span>
            <span>${p.document_count} docs${p.review_needed_count ? ` · <strong style="color:var(--mehta-alert);">${p.review_needed_count} review</strong>` : ""}</span>
          </div>
        </button>`;
      })
      .join("");
  }

  function renderCenterRolePanel() {
    const supportsViewer = state.role === "doctor" || state.role === "nurse";
    const effectiveLayout = supportsViewer ? state.layoutMode : "center-full";

    els.viewCompanion.classList.remove("split-mode", "center-full-mode", "doc-full-mode");
    if (effectiveLayout === "center-full") {
      els.viewCompanion.classList.add("center-full-mode");
    } else if (effectiveLayout === "doc-full") {
      els.viewCompanion.classList.add("doc-full-mode");
    } else {
      els.viewCompanion.classList.add("split-mode");
    }

    if (els.btnToggleDocFull) {
      els.btnToggleDocFull.textContent =
        effectiveLayout === "doc-full" ? "⤡ Split View" : "⤢ Enlarge";
    }

    if (state.role === "registration") {
      renderRegistrationRole();
      return;
    }
    if (state.role === "it") {
      renderItAdminRole();
      return;
    }
    if (state.role === "nurse") {
      renderNurseMrdRole();
      return;
    }
    renderDoctorUnifiedView();
  }

  function buildPatientHeaderHtml(p, docsCount) {
    const stClass =
      p.admission_status === "Admitted"
        ? "st-admitted"
        : p.admission_status === "OP Consultation"
        ? "st-op"
        : "st-discharged";
    const hasDrugAllergy =
      p.known_allergies_hms &&
      !p.known_allergies_hms.toLowerCase().includes("no known");

    return `
      <div class="mobile-back-bar">
        <button type="button" class="btn btn-sm" data-action="mobile-back-list">← All Patients</button>
        <span style="font-size:11.8px;font-weight:700;color:var(--mehta-blue-deep);">HMS Read-Only · ${esc(p.patient_id)}</span>
      </div>
      <div class="patient-banner">
        <div class="pb-top">
          <div>
            <h1 class="pb-name">${esc(p.full_name)}</h1>
            <div class="pb-ident">
              <strong style="color:var(--mehta-blue-deep);font-family:monospace;">${esc(p.patient_id)}</strong>
              <span>· ${esc(p.age_display)}, ${esc(p.sex)}</span>
              <span>· Blood Group: <strong>${esc(p.blood_group)}</strong></span>
              <span>· Campus: <strong>${esc(p.campus)}</strong></span>
              ${p.icd10_code ? `<span>· ICD-10: <strong>${esc(p.icd10_code)}</strong></span>` : ""}
              ${p.abha_address ? `<span>· ABHA: <code>${esc(p.abha_address)}</code></span>` : ""}
              <span class="p-status ${stClass}">${esc(p.admission_status)}</span>
            </div>
          </div>
          <div style="display:flex;gap:7px;flex-wrap:wrap;align-items:center;">
            <button type="button" class="btn btn-enlarge desktop-only-inline" data-action="toggle-center-full" title="Expand Patient Details &amp; Summary to full width or return to Split View">
              ${state.layoutMode === "center-full" ? "⤡ Show Document Viewer" : "⤢ Full Width"}
            </button>
            <button type="button" class="btn btn-enlarge tablet-open-doc-btn" data-action="tablet-open-doc" title="Open selected patient document in viewer">
              View Document →
            </button>
            <button type="button" class="btn" data-action="export-fhir-bundle" title="Preview or export HL7 FHIR R4 / NRCeS ABDM Patient Bundle">
              FHIR R4 Bundle
            </button>
            <button type="button" class="btn btn-primary" data-action="open-upload-modal">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
                <path d="M12 16V4m0 0-4 4m4-4 4 4"/><path d="M4 17v2a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-2"/>
              </svg>
              Scan / Upload Document
            </button>
          </div>
        </div>

        <div class="hms-strip" aria-label="Read-Only HMS Encounter Strip">
          <div>
            <div class="hms-kv-lbl">Department &amp; Ward</div>
            <div class="hms-kv-val">${esc(p.department)} · ${esc(p.ward)}</div>
          </div>
          <div>
            <div class="hms-kv-lbl">Bed &amp; Room Category</div>
            <div class="hms-kv-val">${esc(p.bed)}${p.room_category ? ` · ${esc(p.room_category)}` : ""}</div>
          </div>
          <div>
            <div class="hms-kv-lbl">Assigned Doctor</div>
            <div class="hms-kv-val">${esc(p.assigned_doctor)}</div>
          </div>
          <div>
            <div class="hms-kv-lbl">Documents Linked</div>
            <div class="hms-kv-val">${docsCount} preserved files</div>
          </div>
        </div>

        ${
          hasDrugAllergy
            ? `<div class="allergy-bar">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3">
                  <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><path d="M12 9v4m0 4h.01"/>
                </svg>
                <span><strong>HMS Recorded Sensitivity / Allergy:</strong> ${esc(p.known_allergies_hms)}</span>
              </div>`
            : ""
        }
      </div>`;
  }

  function renderDoctorUnifiedView() {
    const p = getPatient(state.selectedPatientId);
    if (!p) return;
    const docs = getPatientDocs(p.patient_id);
    const verifiedDocs = docs.filter((d) => !d.needs_association_review);
    const mismatchDocs = docs.filter((d) => d.needs_association_review);
    const aiOn = isAiVisible();
    const facts = getPatientFacts(p.patient_id);
    const summaryObj = aiOn
      ? (state.data.ai_summaries_by_patient || {})[p.patient_id]
      : null;
    const patientAudit = (state.data.audit_history || []).filter(
      (a) => a.patient_id === p.patient_id
    );

    const subTabs = [
      { id: "overview", label: aiOn ? "Summary & Facts" : "Overview" },
      { id: "documents", label: `Documents (${docs.length})` },
      { id: "audit", label: `Audit (${patientAudit.length})` },
    ];

    let bodyHtml = "";
    if (state.patientSubTab === "documents") {
      bodyHtml = renderDocumentCardsHtml(docs);
    } else if (state.patientSubTab === "audit") {
      bodyHtml = renderAuditHistoryHtml(patientAudit);
    } else {
      bodyHtml = `
        ${
          mismatchDocs.length
            ? `<div class="info-banner banner-amber">
                <div><strong>${mismatchDocs.length} Unverified Batch Scan Held Out of Summary:</strong> Printed UHID header on <em>${esc(mismatchDocs[0].title)}</em> (${esc(mismatchDocs[0].detected_header_uhid || "Mismatch")}) does not match ${esc(p.patient_id)}.</div>
                <button type="button" class="btn btn-sm" data-action="open-relink-modal" data-doc="${esc(mismatchDocs[0].doc_id)}">Re-link Patient</button>
              </div>`
            : ""
        }
        ${
          aiOn && summaryObj
            ? `<div class="summary-box">
                <div class="summary-head">
                  <div style="font-weight:700;color:var(--mehta-green);display:flex;align-items:center;gap:7px;">
                    <span>AI-Prepared Clinical Summary (Non-Diagnostic)</span>
                  </div>
                  <span class="prov-badge prov-ai">AI Extracted · Needs Review · ${esc(summaryObj.model_id || state.data.ai.model_id)}</span>
                </div>
                <div style="font-size:13.8px;color:var(--ink);">${esc(summaryObj.summary_text)}</div>
                <div style="font-size:11.6px;color:var(--muted);margin-top:7px;">
                  Organised strictly from stated records (${verifiedDocs.length} linked documents). Does not diagnose or alter original medical records.
                </div>
              </div>`
            : `
              <div class="info-banner banner-blue" style="margin-bottom:0;">
                <div>
                  <strong>HMS Encounter Reason:</strong> ${esc(p.visit_reason_hms)} ·
                  <span>Select any preserved document below to inspect original pages side-by-side, or search clinical terms on the left.</span>
                </div>
              </div>`
        }

        ${aiOn && facts.length ? renderFactsGroupsHtml(facts) : ""}

        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:9px;">
            <h3 style="margin:0;font-size:14.5px;">Preserved Patient Documents (${docs.length})</h3>
            <span style="font-size:12px;color:var(--muted);">Click any document to open original scan →</span>
          </div>
          ${renderDocumentCardsHtml(docs)}
        </div>
      `;
    }

    els.centerPanel.innerHTML = `
      ${buildPatientHeaderHtml(p, docs.length)}
      <div class="subbar">
        <div class="segmented">
          ${subTabs
            .map(
              (t) => `
            <button type="button" class="seg-btn ${state.patientSubTab === t.id ? "active" : ""}" data-subtab="${t.id}">
              ${esc(t.label)}
            </button>`
            )
            .join("")}
        </div>
        <span style="font-size:12px;color:var(--muted);">Encounter: ${esc(p.encounter_id)}</span>
      </div>
      <div class="patient-body">${bodyHtml}</div>
    `;
  }

  function renderFactsGroupsHtml(facts) {
    const groups = {};
    for (const f of facts) {
      if (!groups[f.category]) groups[f.category] = [];
      groups[f.category].push(f);
    }
    return `
      <div class="facts-grid">
        ${Object.entries(groups)
          .map(
            ([cat, items]) => `
          <div class="fact-group">
            <h4>${esc(cat)}</h4>
            ${items
              .map((f) => {
                let badge = `<span class="prov-badge prov-ai">AI Extracted · Needs Review</span>`;
                if (f.review_status === "human_confirmed") {
                  badge = `<span class="prov-badge prov-verified">✓ Verified by ${esc(f.reviewed_by || "Clinician")}</span>`;
                } else if (f.review_status === "human_corrected") {
                  badge = `<span class="prov-badge prov-corrected">✓ Corrected · History Saved</span>`;
                }
                const flagCls = f.flag === "H" || f.flag === "ALERT" ? "flag-high" : "";
                return `
                  <div class="fact-row">
                    <div class="fact-main">
                      <span class="fact-lbl">${esc(f.label)} ${f.loinc_code ? `<code style="font-size:10.5px;color:var(--muted);">LOINC ${esc(f.loinc_code)}</code>` : ""}</span>
                      <span class="fact-val ${flagCls}">${esc(f.value)}${f.unit ? " " + esc(f.unit) : ""}</span>
                    </div>
                    ${
                      f.review_status === "human_corrected"
                        ? `<div class="orig-note">Original AI Extraction preserved: <code>${esc(f.original_ai_value)}</code></div>`
                        : ""
                    }
                    <div class="fact-actions">
                      <div style="display:flex;gap:5px;align-items:center;flex-wrap:wrap;">
                        ${badge}
                        <button
                          type="button"
                          class="source-jump"
                          data-action="jump-fact-source"
                          data-fact-id="${esc(f.fact_id)}"
                          title="Open source document page and highlight verified line box"
                        >
                          Source p.${f.source_page} ↗
                        </button>
                      </div>
                      ${
                        state.role === "doctor"
                          ? `<div style="display:flex;gap:5px;">
                              ${
                                f.review_status === "ai_unreviewed"
                                  ? `<button type="button" class="btn btn-sm" data-action="confirm-fact" data-fact-id="${esc(f.fact_id)}">Confirm</button>`
                                  : ""
                              }
                              <button type="button" class="btn btn-sm" data-action="edit-fact" data-fact-id="${esc(f.fact_id)}">Edit Value</button>
                            </div>`
                          : `<span style="font-size:11.2px;color:var(--muted);">Clinician review only</span>`
                      }
                    </div>
                  </div>`;
              })
              .join("")}
          </div>`
          )
          .join("")}
      </div>`;
  }

  function renderDocumentCardsHtml(docs) {
    if (!docs.length) {
      return `<div style="color:var(--muted);padding:16px;">No scanned documents yet for this patient.</div>`;
    }
    return `
      <div class="doc-list">
        ${docs
          .map((d) => {
            const sel = d.doc_id === state.selectedDocId ? "selected" : "";
            const mis = d.needs_association_review ? "mismatch" : "";
            return `
              <div class="doc-card ${sel} ${mis}">
                <div>
                  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                    <span class="doc-title">${esc(d.title)}</span>
                    <span class="p-status st-op">${esc(d.doc_type)}</span>
                    ${d.abdm_hi_type ? `<code style="font-size:11px;color:var(--mehta-blue-deep);">${esc(d.abdm_hi_type)}</code>` : ""}
                    ${
                      d.needs_association_review
                        ? `<span class="prov-badge prov-mismatch">Header UHID Mismatch (${esc(d.detected_header_uhid || "Review")})</span>`
                        : ""
                    }
                  </div>
                  <div class="doc-meta">
                    ${esc(d.document_date)} · ${d.page_count} page${d.page_count > 1 ? "s" : ""} · Captured by ${esc(d.captured_by)} · SHA-256 <code>${esc(d.sha256.slice(0, 12))}…</code>
                  </div>
                </div>
                <div style="display:flex;gap:6px;flex-wrap:wrap;flex-shrink:0;">
                  <button type="button" class="btn btn-sm" data-action="open-doc" data-pid="${esc(d.patient_id)}" data-doc="${esc(d.doc_id)}" data-page="1">
                    View Original
                  </button>
                  <button type="button" class="btn btn-sm" data-action="open-reclassify-modal" data-doc="${esc(d.doc_id)}">
                    Reclassify
                  </button>
                  <button type="button" class="btn btn-sm ${d.needs_association_review ? "btn-primary" : ""}" data-action="open-relink-modal" data-doc="${esc(d.doc_id)}">
                    Re-link Patient
                  </button>
                </div>
              </div>`;
          })
          .join("")}
      </div>`;
  }

  function renderAuditHistoryHtml(auditItems) {
    if (!auditItems.length) {
      return `<div style="color:var(--muted);">No audit entries recorded yet.</div>`;
    }
    return `
      <div class="doc-list">
        ${auditItems
          .map(
            (a) => `
          <div class="doc-card">
            <div>
              <div style="font-weight:700;font-size:13px;">
                ${esc(a.action.replace(/_/g, " ").toUpperCase())} · <span style="color:var(--mehta-blue);">${esc(a.entity_id)}</span>
              </div>
              <div class="doc-meta">${esc(a.created_at)} · Actor: <strong>${esc(a.actor)}</strong> — ${esc(a.note || "")}</div>
              ${
                a.before
                  ? `<div class="orig-note" style="margin-top:5px;">Before: <code>${esc(JSON.stringify(a.before))}</code> → After: <code>${esc(JSON.stringify(a.after))}</code></div>`
                  : ""
              }
            </div>
          </div>`
          )
          .join("")}
      </div>`;
  }

  function renderNurseMrdRole() {
    const p = getPatient(state.selectedPatientId);
    const docs = getPatientDocs(p.patient_id);
    const reviewDocs = state.data.review_queue_documents || [];
    const unreviewedFacts = isAiVisible()
      ? getPatientFacts(p.patient_id).filter((f) => f.review_status === "ai_unreviewed")
      : [];

    els.centerPanel.innerHTML = `
      ${buildPatientHeaderHtml(p, docs.length)}
      <div class="patient-body">
        <div class="summary-box" style="background:#F8FBFF;border-color:#C9E0F7;">
          <div style="font-weight:700;color:var(--mehta-blue-deep);margin-bottom:4px;">
            Nurse &amp; Medical Records Workflow — Zero Repeated Data Entry
          </div>
          <div style="font-size:13px;color:var(--muted);">
            Scan paper records directly from ${esc(p.full_name)}'s page to link UHID <strong>${esc(p.patient_id)}</strong> automatically. Staff only review items below that could not be matched with certainty.
          </div>
        </div>

        <div>
          <h3 style="margin:0 0 8px;font-size:14.5px;">
            Hospital-Wide Association Review Queue (${reviewDocs.length} item${reviewDocs.length === 1 ? "" : "s"} needing staff attention)
          </h3>
          ${
            reviewDocs.length
              ? renderDocumentCardsHtml(reviewDocs)
              : `<div class="info-banner banner-blue" style="margin-bottom:0;">All scanned hospital documents are cleanly linked to verified UHIDs.</div>`
          }
        </div>

        ${
          unreviewedFacts.length
            ? `<div>
                <h3 style="margin:0 0 8px;font-size:14.5px;">Unreviewed AI Extractions for ${esc(p.full_name)} (${unreviewedFacts.length})</h3>
                ${renderFactsGroupsHtml(unreviewedFacts)}
              </div>`
            : ""
        }

        <div>
          <h3 style="margin:0 0 8px;font-size:14.5px;">All Documents for ${esc(p.full_name)} (${docs.length})</h3>
          ${renderDocumentCardsHtml(docs)}
        </div>
      </div>`;
  }

  function renderRegistrationRole() {
    const g = state.data.hms_guard || {};
    els.centerPanel.innerHTML = `
      <div class="mobile-back-bar">
        <button type="button" class="btn btn-sm" data-action="mobile-back-list">← All Patients</button>
        <span style="font-size:11.8px;font-weight:700;color:var(--mehta-blue-deep);">Registration View</span>
      </div>
      <div class="patient-banner">
        <h1 class="pb-name">Registration Desk — Zero Additional Work Required</h1>
        <p style="margin:4px 0 0;color:var(--muted);font-size:13.8px;">
          Continue using Dr. Mehta's existing Hospital Management System (HMS) exactly as today. Hospital Companion reads approved registration and admission details automatically.
        </p>
      </div>
      <div class="patient-body">
        <div class="summary-box">
          <div style="font-weight:700;color:var(--mehta-green);font-size:15px;margin-bottom:6px;">
            ✓ No Duplicate Patient Registration
          </div>
          <ul style="margin:6px 0 0;padding-left:18px;color:var(--ink);">
            <li>Hospital Companion intentionally has <strong>no "Create / Register Patient" form</strong>.</li>
            <li>New admissions, ward/bed transfers, and discharges appear automatically via the read-only HMS view.</li>
            <li>HMS write-lock verified: <code>URI mode=${esc(g.uri_mode || "ro")}</code>, <code>PRAGMA query_only=${g.pragma_query_only ? "ON" : "OFF"}</code> (${g.hms_patients_synced || 6} active records synced).</li>
          </ul>
        </div>
      </div>`;
  }

  function renderItAdminRole() {
    const g = state.data.hms_guard || {};
    const ai = state.data.ai || { enabled: false, provider: "off", state: "disabled" };
    const curMode = !isAiVisible() ? "disabled" : ai.state;

    els.centerPanel.innerHTML = `
      <div class="mobile-back-bar">
        <button type="button" class="btn btn-sm" data-action="mobile-back-list">← All Patients</button>
        <span style="font-size:11.8px;font-weight:700;color:var(--mehta-blue-deep);">IT &amp; Admin View</span>
      </div>
      <div class="patient-banner">
        <h1 class="pb-name">Hospital IT &amp; Administrator Controls (Local On-Premises)</h1>
        <p style="margin:4px 0 0;color:var(--muted);font-size:13.6px;">
          No mandatory cloud dependency. Patient documents, SQLite indexes, and optional AI providers remain inside hospital-controlled infrastructure.
        </p>
      </div>
      <div class="patient-body">
        <div class="facts-grid">
          <div class="fact-group">
            <h4>1. Existing HMS Read-Only Guard</h4>
            <div class="fact-row">
              <div class="fact-main"><span class="fact-lbl">SQLite Connection Mode</span><span class="prov-badge prov-verified">mode=ro + query_only=ON</span></div>
              <div class="fact-main"><span class="fact-lbl">Write Mutation Self-Test</span><span class="fact-val" style="color:var(--mehta-green);">Rejected (${esc(g.rejection_reason || "attempt to write a readonly database")})</span></div>
            </div>
          </div>

          <div class="fact-group">
            <h4>2. 4-Rung Component &amp; Optional AI Mode</h4>
            <p style="margin:0 0 10px;font-size:12.5px;color:var(--muted);">
              Test how Hospital Companion behaves across Pilot Steps 1–4 (<code>AI Off · Rung 0 Only</code>) and Step 5+ (<code>Online</code>, <code>Busy</code>, or <code>Offline</code>):
            </p>
            <div style="display:flex;gap:7px;flex-wrap:wrap;">
              <button type="button" class="btn btn-sm ${curMode === "disabled" ? "btn-primary" : ""}" data-action="set-ai-mode" data-mode="disabled">AI Off (Rung 0 Core Only)</button>
              <button type="button" class="btn btn-sm ${curMode === "online" ? "btn-green" : ""}" data-action="set-ai-mode" data-mode="online">AI Online</button>
              <button type="button" class="btn btn-sm ${curMode === "busy" ? "btn-primary" : ""}" data-action="set-ai-mode" data-mode="busy">AI Busy</button>
              <button type="button" class="btn btn-sm ${curMode === "offline" ? "btn-primary" : ""}" data-action="set-ai-mode" data-mode="offline">AI Offline (Queue Test)</button>
            </div>
            <div style="margin-top:10px;font-size:12px;color:var(--muted);">
              Active Provider: <code>${esc(ai.provider)}</code> · Model: <code>${esc(ai.model_id || "None")}</code> · Clubbed Dedup Hits: <strong>${ai.clubbed_cache_hits || 0}</strong>
            </div>
          </div>
        </div>

        <div class="fact-group">
          <h4>3. Hot-Swappable Model &amp; Library Ladder (companion.toml — Zero Vendor Lock-In)</h4>
          <pre style="margin:0;background:#0F172A;color:#E2E8F0;padding:12px;border-radius:8px;font-size:12px;overflow-x:auto;"># Rung 0 (Always On): sqlite3 mode=ro + zxing-cpp barcode + pypdfium2 + SQLite FTS5
# Rung 1 (CPU ONNX) : RapidOCR PP-OCRv5 (~15 MB Apache-2.0, zero GPU)
# Rung 2 (Optional) : Swap any benchmark-winning local OCR-VLM in 1 line
[ai]
provider = "${esc(ai.provider)}"
model_id = "${esc(ai.model_id || "PaddleOCR-VL-1.6-0.9B")}"
endpoint_url = "http://127.0.0.1:8008/v1"</pre>
        </div>
      </div>`;
  }

  function renderScanDrawer() {
    if (state.role !== "doctor" && state.role !== "nurse") return;
    if (!isPhoneViewport() && !isTabletViewport() && state.layoutMode === "center-full") return;
    if (isPhoneViewport() && state.mobileStage !== "document") return;
    if (isTabletViewport() && state.tabletPane !== "document") return;

    const doc = getDoc(state.selectedDocId);
    if (!doc) {
      els.drawerDocTitle.textContent = "Original Source Document";
      els.scanStage.innerHTML = `<div style="padding:20px;color:var(--muted);">Select a document to view its preserved original scan.</div>`;
      return;
    }

    els.drawerDocTitle.textContent = doc.title;
    if (els.btnZoomReset) {
      els.btnZoomReset.textContent = `${state.zoomPct}%`;
    }
    const pages = doc.scan_pages || [doc.scan_path];
    const pageIdx = Math.max(0, Math.min(state.selectedPage - 1, pages.length - 1));
    const imgSrc = pages[pageIdx];
    const winW = window.innerWidth || 1280;
    let basePx = state.layoutMode === "doc-full" ? 780 : 440;
    if (isPhoneViewport()) {
      basePx = Math.max(280, Math.min(winW - 24, 560));
    } else if (isTabletViewport()) {
      basePx = Math.max(420, Math.min(winW - 296, 760));
    }
    const widthPx = Math.round((basePx * state.zoomPct) / 100);

    let overlaySvg = "";
    if (state.highlightRegionPx) {
      const b = state.highlightRegionPx;
      const pw = b.page_w || 800;
      const ph = b.page_h || 1040;
      overlaySvg = `
        <svg class="highlight-overlay" viewBox="0 0 ${pw} ${ph}" preserveAspectRatio="none">
          <rect
            x="${b.x - 6}" y="${b.y - 6}" width="${b.w + 12}" height="${b.h + 12}"
            rx="6" fill="rgba(250, 204, 21, 0.26)" stroke="#3072C9" stroke-width="3"
          />
        </svg>`;
    }

    els.scanStage.innerHTML = `
      ${
        state.shaVerifiedBanner
          ? `<div class="info-banner banner-blue" style="padding:7px 11px;font-size:12px;">${esc(state.shaVerifiedBanner)}</div>`
          : ""
      }
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;gap:8px;flex-wrap:wrap;">
        <div style="font-size:12px;font-weight:600;color:var(--mehta-blue-deep);">
          ${esc(doc.doc_id)} · Page ${pageIdx + 1} of ${pages.length}
          ${state.highlightLabel ? ` · <span style="color:var(--mehta-green);">Highlighted: ${esc(state.highlightLabel)}</span>` : ""}
        </div>
        <div style="display:flex;gap:6px;align-items:center;">
          ${
            pages.length > 1
              ? `<div class="segmented">
                  ${pages
                    .map(
                      (_, i) => `
                    <button type="button" class="seg-btn ${i === pageIdx ? "active" : ""}" data-page-btn="${i + 1}">
                      Page ${i + 1}
                    </button>`
                    )
                    .join("")}
                </div>`
              : ""
          }
          ${
            state.layoutMode === "doc-full"
              ? `<button type="button" class="btn btn-xs" data-action="back-to-split">← Back to Patient Summary</button>`
              : ""
          }
        </div>
      </div>
      <div class="scan-scroll-viewport">
        <div class="scan-canvas-wrap" style="width:${widthPx}px;max-width:none;">
          <img src="${esc(imgSrc)}" alt="Preserved original scan for ${esc(doc.title)}" />
          ${overlaySvg}
        </div>
      </div>
      <div class="scan-footer">
        <span>Original Preserved · SHA-256: <code>${esc(doc.sha256.slice(0, 16))}…</code></span>
        <a href="${esc(imgSrc)}" target="_blank" rel="noopener" style="color:var(--mehta-blue);font-weight:600;text-decoration:none;">Open Original Tab ↗</a>
      </div>
    `;
  }

  function renderDirectoryAndStandardsView() {
    const hosp = state.data.hospital || {};
    const campuses = hosp.campuses || [];
    const docsDir = state.data.doctors_directory || [];
    const stds = state.data.universal_standards || [];
    const rooms = hosp.room_and_ward_categories || [];

    els.viewDirectory.innerHTML = `
      <div class="explainer-wrap">
        <div class="hero-card">
          <h1>${esc(hosp.brand_name || "Dr. Mehta's Hospitals")} — Verified Institutional Directory &amp; Universal Standards</h1>
          <p style="margin:0;font-size:15px;opacity:0.95;max-width:920px;">
            Founded ${esc(hosp.founded_year || 1933)} · ${esc(hosp.total_beds || "400+ beds")} · ${esc(hosp.specialties_count || "50+")} Specialties ·
            Built so Hospital Companion adapts to custom legacy HMS schemas immediately (<code>hms_field_mapping.toml</code>) while enabling full universal interoperability (<strong>HL7 FHIR R4 / NRCeS ABDM v7.0, NABH 6th Ed., NABL ISO 15189, LOINC &amp; UCUM</strong>).
          </p>
        </div>

        <div class="facts-grid">
          ${campuses
            .map(
              (c) => `
            <div class="panel" style="padding:18px 20px;">
              <h2 style="margin:0 0 6px;font-size:16.5px;color:var(--mehta-blue);">${esc(c.name)} (${c.beds}+ Beds)</h2>
              <div style="font-size:13px;color:var(--muted);margin-bottom:8px;">${esc(c.address)}</div>
              <div style="font-size:13px;"><strong>24×7 Emergency:</strong> <span style="color:var(--mehta-alert);font-weight:700;">${esc(c.emergency_phone)}</span></div>
              <div style="font-size:13px;"><strong>Switchboard / Telecalling:</strong> ${esc(c.switchboard)}</div>
              <div style="font-size:13px;"><strong>Appointments Mobile:</strong> ${esc(c.appointments_mobile)}</div>
              <div style="margin-top:9px;font-size:12.2px;color:var(--mehta-green);font-weight:600;">
                Centres of Excellence: ${esc((c.centres_of_excellence || []).join(" · "))}
              </div>
            </div>`
            )
            .join("")}
        </div>

        <div class="panel" style="padding:18px 20px;">
          <h2 style="margin:0 0 8px;font-size:16.5px;color:var(--mehta-blue);">Published Inpatient Room Categories &amp; Critical Care Units</h2>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${rooms
              .map(
                (r) => `<span class="status-pill hms-pill"><strong>${esc(r.category)}</strong> <code>(${esc(r.code)})</code></span>`
              )
              .join("")}
          </div>
          <div style="margin-top:9px;font-size:12.5px;color:var(--muted);">
            <strong>Accreditations:</strong> ${esc((hosp.accreditations || []).join("  |  "))} ·
            <strong>Satellites:</strong> ${esc((hosp.spoke_clinics_and_pharmacies || []).join(" · "))}
          </div>
        </div>

        <div class="panel" style="padding:18px 20px;">
          <h2 style="margin:0 0 10px;font-size:16.5px;color:var(--mehta-blue);">
            Universal Clinical Standards vs. Custom HMS Schema Adapter (Dual-Path Readiness)
          </h2>
          <div style="overflow-x:auto;">
            <table style="width:100%;border-collapse:collapse;font-size:13px;">
              <thead>
                <tr style="background:#EEF5FC;text-align:left;">
                  <th style="padding:9px 10px;border-bottom:1px solid var(--border);">Clinical Domain</th>
                  <th style="padding:9px 10px;border-bottom:1px solid var(--border);">Universal Standard Adopted</th>
                  <th style="padding:9px 10px;border-bottom:1px solid var(--border);">Zero-Disruption Custom Mehta Adapter</th>
                </tr>
              </thead>
              <tbody>
                ${stds
                  .map(
                    (s) => `
                  <tr>
                    <td style="padding:8px 10px;border-bottom:1px solid var(--border);font-weight:700;">${esc(s.domain)}</td>
                    <td style="padding:8px 10px;border-bottom:1px solid var(--border);color:var(--mehta-green);font-weight:600;">${esc(s.standard)}</td>
                    <td style="padding:8px 10px;border-bottom:1px solid var(--border);color:var(--muted);">${esc(s.custom_adapter)}</td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel" style="padding:18px 20px;">
          <h2 style="margin:0 0 10px;font-size:16.5px;color:var(--mehta-blue);">
            Published Consultant Doctors Directory (${docsDir.length} Specialists · Chetpet &amp; Velappanchavadi)
          </h2>
          <div style="overflow-x:auto;">
            <table style="width:100%;border-collapse:collapse;font-size:12.8px;">
              <thead>
                <tr style="background:#EEF5FC;text-align:left;">
                  <th style="padding:8px 10px;border-bottom:1px solid var(--border);">Consultant</th>
                  <th style="padding:8px 10px;border-bottom:1px solid var(--border);">Designation &amp; Specialty</th>
                  <th style="padding:8px 10px;border-bottom:1px solid var(--border);">Campus</th>
                  <th style="padding:8px 10px;border-bottom:1px solid var(--border);">Languages</th>
                  <th style="padding:8px 10px;border-bottom:1px solid var(--border);">Published Schedule</th>
                </tr>
              </thead>
              <tbody>
                ${docsDir
                  .map(
                    (d) => `
                  <tr>
                    <td style="padding:7px 10px;border-bottom:1px solid var(--border);font-weight:700;">${esc(d.name)}</td>
                    <td style="padding:7px 10px;border-bottom:1px solid var(--border);">${esc(d.role)}</td>
                    <td style="padding:7px 10px;border-bottom:1px solid var(--border);"><span class="p-status st-op">${esc(d.campus)}</span></td>
                    <td style="padding:7px 10px;border-bottom:1px solid var(--border);color:var(--muted);">${esc(d.languages)}</td>
                    <td style="padding:7px 10px;border-bottom:1px solid var(--border);color:var(--muted);">${esc(d.schedule)}</td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>`;
  }

  /* Modal Helpers */
  function openModal(title, bodyHtml, submitLabel, onSubmit) {
    els.modalTitle.textContent = title;
    els.modalBody.innerHTML = bodyHtml;
    els.modalSubmit.textContent = submitLabel;
    activeModalHandler = onSubmit;
    els.modalBackdrop.hidden = false;
  }

  function closeModal() {
    els.modalBackdrop.hidden = true;
    activeModalHandler = null;
  }

  /* Actions & Event Delegation */
  document.addEventListener("click", async (ev) => {
    const t = ev.target.closest("[data-nav],[data-select-pid],[data-subtab],[data-page-btn],[data-action]");
    if (!t) return;

    if (t.dataset.nav) {
      if (t.dataset.nav === "directory") {
        state.topView = "directory";
      } else if (t.dataset.nav === "queue") {
        state.topView = "companion";
        state.role = "nurse";
        setMobileStage("summary", true);
        if (state.layoutMode === "doc-full") state.layoutMode = "split";
      } else {
        state.topView = "companion";
        if (state.role === "nurse") state.role = "doctor";
        setMobileStage("list", false);
      }
      renderAll();
      return;
    }
    if (t.dataset.selectPid) {
      state.selectedPatientId = t.dataset.selectPid;
      state.shaVerifiedBanner = "";
      const pDocs = getPatientDocs(state.selectedPatientId);
      state.selectedDocId = pDocs.length ? pDocs[0].doc_id : null;
      state.selectedPage = 1;
      state.highlightRegionPx = null;
      state.highlightLabel = "";
      setMobileStage("summary", true);
      renderAll();
      const centerEl = document.getElementById("pane-center");
      if (centerEl) centerEl.scrollTop = 0;
      return;
    }
    if (t.dataset.subtab) {
      state.patientSubTab = t.dataset.subtab;
      renderAll();
      return;
    }
    if (t.dataset.pageBtn) {
      state.selectedPage = Number(t.dataset.pageBtn);
      state.highlightRegionPx = null;
      state.highlightLabel = "";
      renderScanDrawer();
      return;
    }

    const act = t.dataset.action;
    if (act === "mobile-back-list") {
      setMobileStage("list", false);
      renderAll();
      return;
    }
    if (act === "mobile-back-summary") {
      setMobileStage("summary", false);
      renderAll();
      return;
    }
    if (act === "tablet-open-doc") {
      setMobileStage("document", true);
      renderAll();
      return;
    }
    if (act === "toggle-center-full") {
      state.layoutMode = state.layoutMode === "center-full" ? "split" : "center-full";
      renderAll();
      return;
    }
    if (act === "back-to-split") {
      state.layoutMode = "split";
      renderAll();
      return;
    }
    if (act === "export-fhir-bundle") {
      const p = getPatient(state.selectedPatientId);
      let bundleJson = null;
      if (state.liveApi) {
        const r = await fetch(`/api/patients/${encodeURIComponent(p.patient_id)}/fhir-bundle`);
        if (r.ok) bundleJson = await r.json();
      }
      if (!bundleJson) {
        bundleJson = (state.data.fhir_bundles_by_patient || {})[p.patient_id] || {
          resourceType: "Bundle",
          id: `bundle-${p.patient_id.toLowerCase()}`,
          type: "collection",
          entry: [],
        };
      }
      const pretty = JSON.stringify(bundleJson, null, 2);
      openModal(
        `HL7 FHIR R4 (NRCeS ABDM) Bundle — ${p.patient_id}`,
        `<div style="font-size:12.5px;color:var(--muted);">
          Universal standards export combining read-only HMS Patient/Encounter, SHA-256 DocumentReferences, and LOINC-coded Observations.
        </div>
        <pre style="max-height:320px;overflow:auto;background:#0F172A;color:#E2E8F0;padding:12px;border-radius:8px;font-size:11.5px;margin:0;">${esc(pretty)}</pre>`,
        "Download .json",
        async () => {
          const blob = new Blob([pretty], { type: "application/fhir+json" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `${p.patient_id}_ABDM_FHIR_R4_Bundle.json`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          URL.revokeObjectURL(url);
        }
      );
      return;
    }

    if (act === "open-doc") {
      state.selectedPatientId = t.dataset.pid || state.selectedPatientId;
      state.selectedDocId = t.dataset.doc;
      state.selectedPage = Number(t.dataset.page || "1");
      state.highlightRegionPx = null;
      state.highlightLabel = "";
      state.shaVerifiedBanner = "";
      state.zoomPct = 100;
      if (state.layoutMode === "center-full") state.layoutMode = "split";
      setMobileStage("document", true);
      renderAll();
      return;
    }

    if (act === "jump-fact-source") {
      const f = getPatientFacts(state.selectedPatientId).find((x) => x.fact_id === t.dataset.factId);
      if (!f) return;
      state.selectedDocId = f.source_doc_id;
      state.selectedPage = f.source_page || 1;
      state.highlightRegionPx = f.source_region_px || null;
      state.highlightLabel = f.source_region_px ? `${f.label} (${f.coordinate_source})` : `${f.label} (Page Link)`;
      state.zoomPct = 100;
      if (state.layoutMode === "center-full") state.layoutMode = "split";
      setMobileStage("document", true);
      renderAll();
      return;
    }

    if (act === "confirm-fact") {
      const factId = t.dataset.factId;
      if (state.liveApi) {
        const res = await apiPost(`/api/ai/facts/${encodeURIComponent(factId)}/confirm`, {}, "doctor");
        if (res.ok) await loadBootstrap();
      } else {
        const f = getPatientFacts(state.selectedPatientId).find((x) => x.fact_id === factId);
        if (f) {
          f.review_status = "human_confirmed";
          f.reviewed_by = "Dr. Premkumar L K (Clinician Session)";
          state.data.audit_history.unshift({
            audit_id: "AUD-LOCAL",
            entity_type: "fact",
            entity_id: factId,
            patient_id: state.selectedPatientId,
            action: "confirm_fact",
            actor: f.reviewed_by,
            note: `Confirmed ${f.label}: ${f.value}`,
            created_at: new Date().toISOString(),
          });
          renderAll();
        }
      }
      return;
    }

    if (act === "edit-fact") {
      const factId = t.dataset.factId;
      const f = getPatientFacts(state.selectedPatientId).find((x) => x.fact_id === factId);
      if (!f) return;
      openModal(
        `Correct Extracted Value — ${f.label}`,
        `<div>
          <label class="field-lbl">Original AI Extraction (Always Preserved)</label>
          <input class="field-input" value="${esc(f.original_ai_value)}" disabled />
        </div>
        <div>
          <label class="field-lbl" for="inp-new-val">Clinician Corrected Value</label>
          <input class="field-input" id="inp-new-val" name="value" value="${esc(f.value)}" required />
        </div>
        <div>
          <label class="field-lbl" for="inp-edit-note">Correction Note</label>
          <input class="field-input" id="inp-edit-note" name="note" placeholder="e.g., Confirmed against handwritten chart line 2" />
        </div>`,
        "Save Correction",
        async (fd) => {
          const newVal = fd.get("value");
          const note = fd.get("note");
          if (state.liveApi) {
            const res = await apiPost(`/api/ai/facts/${encodeURIComponent(factId)}/correct`, { value: newVal, note }, "doctor");
            if (res.ok) await loadBootstrap();
          } else {
            const actor = "Dr. Premkumar L K (Clinician Session)";
            const oldVal = f.value;
            f.value = newVal;
            f.review_status = "human_corrected";
            f.reviewed_by = actor;
            state.data.audit_history.unshift({
              audit_id: "AUD-EDIT",
              entity_type: "fact",
              entity_id: factId,
              patient_id: state.selectedPatientId,
              action: "correct_fact",
              actor,
              before: { value: oldVal, original_ai_value: f.original_ai_value },
              after: { value: newVal, original_ai_value: f.original_ai_value },
              note: note || "Clinician value correction",
              created_at: new Date().toISOString(),
            });
            renderAll();
          }
        }
      );
      return;
    }

    if (act === "open-reclassify-modal") {
      const doc = getDoc(t.dataset.doc);
      if (!doc) return;
      const opts = (state.data.document_types || [])
        .map((dt) => `<option value="${esc(dt)}" ${dt === doc.doc_type ? "selected" : ""}>${esc(dt)}</option>`)
        .join("");
      openModal(
        "Update Document Classification",
        `<div>
          <label class="field-lbl">Document</label>
          <input class="field-input" value="${esc(doc.title)}" disabled />
        </div>
        <div>
          <label class="field-lbl" for="inp-doctype">Document Type</label>
          <select class="field-input" id="inp-doctype" name="doc_type">${opts}</select>
        </div>`,
        "Update Type",
        async (fd) => {
          const newType = fd.get("doc_type");
          if (state.liveApi) {
            const res = await apiPost(`/api/documents/${encodeURIComponent(doc.doc_id)}/reclassify`, { doc_type: newType });
            if (res.ok) await loadBootstrap();
          } else {
            const beforeType = doc.doc_type;
            doc.doc_type = newType;
            state.data.audit_history.unshift({
              audit_id: "AUD-TYPE",
              entity_type: "document",
              entity_id: doc.doc_id,
              patient_id: doc.patient_id,
              action: "reclassify_document",
              actor: "MRD Officer Karthik R.",
              before: { doc_type: beforeType },
              after: { doc_type: newType },
              note: `Updated classification to ${newType}`,
              created_at: new Date().toISOString(),
            });
            renderAll();
          }
        }
      );
      return;
    }

    if (act === "open-relink-modal") {
      const doc = getDoc(t.dataset.doc);
      if (!doc) return;
      const preTarget = doc.suggested_patient_id || "MH-014902";
      const pOpts = (state.data.patients || [])
        .filter((p) => p.patient_id !== doc.patient_id)
        .map(
          (p) =>
            `<option value="${esc(p.patient_id)}" ${p.patient_id === preTarget ? "selected" : ""}>${esc(p.patient_id)} — ${esc(p.full_name)} (${esc(p.department)})</option>`
        )
        .join("");
      openModal(
        "Re-link Document to Correct Patient",
        `<div>
          <label class="field-lbl">Preserved Document</label>
          <input class="field-input" value="${esc(doc.title)}" disabled />
        </div>
        <div>
          <label class="field-lbl" for="inp-target-pid">Correct HMS Patient (UHID)</label>
          <select class="field-input" id="inp-target-pid" name="new_patient_id">${pOpts}</select>
        </div>
        <div>
          <label class="field-lbl" for="inp-relink-reason">Audit Reason (Required)</label>
          <input class="field-input" id="inp-relink-reason" name="reason" value="Printed UHID header on slip belongs to ${esc(preTarget)}" required />
        </div>`,
        "Re-link & Preserve History",
        async (fd) => {
          const newPid = fd.get("new_patient_id");
          const reason = fd.get("reason");
          if (state.liveApi) {
            const res = await apiPost(`/api/documents/${encodeURIComponent(doc.doc_id)}/relink`, { new_patient_id: newPid, reason });
            if (res.ok) await loadBootstrap();
          } else {
            const oldPid = doc.patient_id;
            if (oldPid === newPid) return;
            doc.patient_id = newPid;
            doc.needs_association_review = false;
            doc.suggested_patient_id = null;
            for (const targetPid of [oldPid, newPid]) {
              state.data.audit_history.unshift({
                audit_id: "AUD-RELINK",
                entity_type: "document",
                entity_id: doc.doc_id,
                patient_id: targetPid,
                action: "relink_patient",
                actor: "MRD Officer Karthik R.",
                before: { patient_id: oldPid },
                after: { patient_id: newPid },
                note: reason,
                created_at: new Date().toISOString(),
              });
            }
            renderAll();
          }
        }
      );
      return;
    }

    if (act === "open-upload-modal") {
      const p = getPatient(state.selectedPatientId);
      const opts = (state.data.document_types || [])
        .map((dt) => `<option value="${esc(dt)}">${esc(dt)}</option>`)
        .join("");
      openModal(
        `Scan / Upload Document — ${p.full_name} (${p.patient_id})`,
        `<div style="font-size:12.5px;color:var(--muted);">
          Scanning from this patient page links <strong>${esc(p.patient_id)}</strong> deterministically — works identically even when AI is Off or Offline.
        </div>
        <div>
          <label class="field-lbl" for="inp-up-title">Document Title</label>
          <input class="field-input" id="inp-up-title" name="title" value="Evening Nursing Vital Signs Note" required />
        </div>
        <div>
          <label class="field-lbl" for="inp-up-type">Document Type</label>
          <select class="field-input" id="inp-up-type" name="doc_type">${opts}</select>
        </div>
        <div>
          <label class="field-lbl" for="inp-up-text">Observed Clinical Text on Scanned Sheet</label>
          <textarea class="field-input" id="inp-up-text" name="text_content" rows="3">20:00 PM Observation: Temp 37.2 °C, SpO2 99% on Room Air, child sleeping comfortably.</textarea>
        </div>`,
        "Preserve Original Scan",
        async (fd) => {
          const title = fd.get("title");
          const docType = fd.get("doc_type");
          const textContent = fd.get("text_content");
          if (state.liveApi) {
            const res = await apiPost("/api/documents/upload", {
              patient_id: p.patient_id,
              title,
              doc_type: docType,
              text_content: textContent,
            });
            if (res.ok) {
              const created = await res.json();
              await loadBootstrap();
              state.selectedDocId = created.document.doc_id;
              renderAll();
            }
          } else {
            const newId = `DOC-${p.patient_id.replace("-", "")}-NEW${Math.floor(Math.random() * 90 + 10)}`;
            const svgMarkup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 1040"><rect width="800" height="1040" fill="#fff"/><rect x="18" y="18" width="764" height="72" rx="10" fill="#3072C9"/><text x="42" y="60" fill="#fff" font-family="sans-serif" font-size="16" font-weight="700">DR. MEHTA'S HOSPITALS · ${esc(p.patient_id)} · ${esc(title)}</text><text x="48" y="160" fill="#142132" font-family="sans-serif" font-size="15">${esc(textContent)}</text></svg>`;
            const realSha = await sha256HexBrowser(svgMarkup);
            const dataUri = "data:image/svg+xml;utf8," + encodeURIComponent(svgMarkup);
            state.data.documents.unshift({
              doc_id: newId,
              patient_id: p.patient_id,
              title,
              doc_type: docType,
              document_date: new Date().toISOString().slice(0, 10),
              page_count: 1,
              scan_path: dataUri,
              scan_pages: [dataUri],
              sha256: realSha,
              page_sha256s: [realSha],
              captured_by: "Staff Nurse Revathi S. (Static Demo)",
              captured_at: new Date().toISOString(),
              needs_association_review: false,
            });
            if (state.data.ai && (state.data.ai.state === "offline" || state.data.ai.state === "busy")) {
              state.data.ai.queued_count = (state.data.ai.queued_count || 0) + 1;
            }
            state.selectedDocId = newId;
            renderAll();
          }
        }
      );
      return;
    }

    if (act === "set-ai-mode") {
      const mode = t.dataset.mode;
      if (state.liveApi) {
        const res = await apiPost("/api/ai/mode", { mode }, "it");
        if (res.ok) {
          await loadBootstrap();
          return;
        }
      }
      state.data.ai = state.data.ai || {};
      if (mode === "disabled") {
        state.data.ai.enabled = false;
        state.data.ai.state = "disabled";
      } else {
        state.data.ai.enabled = true;
        state.data.ai.provider = state.data.ai.provider === "off" ? "verified_layout_ocr" : state.data.ai.provider;
        state.data.ai.model_id = state.data.ai.model_id && !state.data.ai.model_id.startsWith("None")
          ? state.data.ai.model_id
          : "RapidOCR-PPOCRv5 + VerifiedLayout-v1";
        state.data.ai.state = mode;
      }
      renderAll();
      return;
    }

    if (act === "replay-ai-queue") {
      if (state.liveApi) {
        const res = await apiPost("/api/ai/process-queue", {});
        if (res.ok) await loadBootstrap();
      } else {
        state.data.ai.state = "online";
        state.data.ai.queued_count = 0;
        renderAll();
      }
      return;
    }
  });

  els.btnVerifySha.addEventListener("click", async () => {
    const doc = getDoc(state.selectedDocId);
    if (!doc) return;
    if (state.liveApi) {
      const r = await fetch(`/api/documents/${encodeURIComponent(doc.doc_id)}/integrity`);
      if (r.ok) {
        const info = await r.json();
        state.shaVerifiedBanner = info.intact
          ? `✓ All ${info.pages_verified} page(s) verified intact (${info.bytes} bytes · SHA-256 ${info.computed_sha256.slice(0, 16)}…)`
          : "Integrity mismatch detected!";
        renderScanDrawer();
        return;
      }
    }
    try {
      const pages = doc.scan_pages || [doc.scan_path];
      const computed = [];
      for (const pUrl of pages) {
        if (pUrl.startsWith("data:image/svg+xml;utf8,")) {
          const decoded = decodeURIComponent(pUrl.split(",", 2)[1]);
          computed.push(await sha256HexBrowser(decoded));
        } else {
          const resp = await fetch(pUrl, { cache: "no-store" });
          const buf = await resp.arrayBuffer();
          computed.push(await sha256HexBrowser(buf));
        }
      }
      const expected = doc.page_sha256s || [doc.sha256];
      const ok = computed.length === expected.length && computed.every((h, idx) => h === expected[idx]);
      state.shaVerifiedBanner = ok
        ? `✓ Static Demo: Computed WebCrypto SHA-256 verified across ${computed.length} page(s) (${computed[0].slice(0, 16)}…)`
        : "Static Demo: SHA-256 mismatch!";
    } catch (_) {
      state.shaVerifiedBanner = `Static Demo: Unable to fetch scan bytes for verification`;
    }
    renderScanDrawer();
  });

  let searchTimer = null;
  els.patientSearch.addEventListener("input", () => {
    state.searchQuery = els.patientSearch.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(async () => {
      const q = state.searchQuery.trim();
      if (!q) {
        state.ftsHits = [];
        renderPatientDirectory();
        return;
      }
      if (state.liveApi) {
        const r = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
        if (r.ok) {
          const d = await r.json();
          state.ftsHits = d.hits || [];
          renderPatientDirectory();
          return;
        }
      }
      state.ftsHits = (state.data.documents || [])
        .filter((d) => `${d.title} ${d.doc_type}`.toLowerCase().includes(q.toLowerCase()))
        .map((d) => ({ ...d, match_snippet: d.title }));
      renderPatientDirectory();
    }, 120);
  });

  els.filterStatus.addEventListener("change", () => {
    state.statusFilter = els.filterStatus.value;
    renderPatientDirectory();
  });

  if (els.roleSelect) {
    els.roleSelect.addEventListener("change", () => {
      state.role = els.roleSelect.value;
      state.topView = "companion";
      if ((state.role === "doctor" || state.role === "nurse") && state.layoutMode === "doc-full") {
        state.layoutMode = "split";
      }
      if (isPhoneViewport() || isTabletViewport()) {
        setMobileStage("summary", true);
      }
      renderAll();
    });
  }

  window.addEventListener("resize", () => {
    renderAll();
  });

  window.addEventListener("popstate", (ev) => {
    if (ev.state && ev.state.mobileStage) {
      state.mobileStage = ev.state.mobileStage;
      state.tabletPane = ev.state.tabletPane || (ev.state.mobileStage === "document" ? "document" : "summary");
      if (ev.state.topView) state.topView = ev.state.topView;
    } else if (state.mobileStage === "document" || state.tabletPane === "document") {
      state.mobileStage = "summary";
      state.tabletPane = "summary";
    } else {
      state.mobileStage = "list";
      state.tabletPane = "summary";
    }
    renderAll();
  });

  if (els.btnToggleDocFull) {
    els.btnToggleDocFull.addEventListener("click", () => {
      state.layoutMode = state.layoutMode === "doc-full" ? "split" : "doc-full";
      renderAll();
    });
  }

  if (els.btnZoomIn) {
    els.btnZoomIn.addEventListener("click", () => {
      state.zoomPct = Math.min(250, state.zoomPct + 25);
      renderScanDrawer();
    });
  }

  if (els.btnZoomOut) {
    els.btnZoomOut.addEventListener("click", () => {
      state.zoomPct = Math.max(75, state.zoomPct - 25);
      renderScanDrawer();
    });
  }

  if (els.btnZoomReset) {
    els.btnZoomReset.addEventListener("click", () => {
      state.zoomPct = 100;
      renderScanDrawer();
    });
  }

  els.filterCampus.addEventListener("change", () => {
    state.campusFilter = els.filterCampus.value;
    renderPatientDirectory();
  });

  els.modalClose.addEventListener("click", closeModal);
  els.modalCancel.addEventListener("click", closeModal);
  els.modalForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!activeModalHandler) return;
    const fd = new FormData(els.modalForm);
    await activeModalHandler(fd);
    closeModal();
  });

  loadBootstrap();
})();
