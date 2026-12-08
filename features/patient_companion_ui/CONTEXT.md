# Feature Context — `patient_companion_ui` (Unified Patient View, Staff Roles & 7-Step Pilot Guide)

> **Parent Master Context:** [`../../CONTEXT.md`](../../CONTEXT.md) · **Assigned Clover Engineer Slot:** `GPU 3` (`:8797`)

## 1. Feature Responsibility
Deliver a calm, Apple-simple clinical web interface styled in `https://mehtahospital.com/` brand colors (`#3072C9` Mehta Blue, `#00AFD0` Cyan, `#DEF2FF` Sky, `#278522` & `#89C53F` Mehta Clover Green, `#F6F9FB` / `#FFFFFF` surfaces, `#CE2029` alert) that works seamlessly both against the local on-prem Python backend (`backend/server.py`) and as a self-contained static demo on GitHub Pages (`docs/`).

## 2. Words + Symbols Design Contract
- **Words where clinical meaning & trust matter:** `Admitted`, `HMS Read-Only`, `AI Extracted · Needs Review`, `Verified`, `Corrected · History Saved`, `Confirm`, `Edit Value`, `Re-link Patient`, `Scan / Upload Document`, `AI Service: Online / Busy / Offline`.
- **Crisp SVG symbols where instant scanning helps:** colored status dots, lock icon on read-only HMS fields, `↗ Page N` source jump icon, document-type icons, subtle alert triangle on allergies/abnormal labs. Zero emoji clutter.

## 3. Four Role-Tailored Views + Stakeholder Explainer
1. **Doctor View (Default):** Unified Patient Header (HMS read-only strip) + AI-Prepared Summary (with `AI Extracted · Needs Review` vs `Verified` pills & 1-click `↗ Page` source jump) + Structured Clinical Facts (`Observations & Vitals`, `Laboratory Results`, `Medications`, `Clinical History`) + Chronological Documents & Side-by-Side Original Scan Drawer with highlighted bounding box!
2. **Nurse & Medical Records View:** 1-click **Scan / Upload Document** directly on the patient page + **Needs Attention Queue** showing only low-confidence classifications or suspected wrong-patient documents (e.g., `Re-link Lab Slip` in 2 clicks).
3. **Registration Staff View:** Calm confirmation screen showing live read-only HMS sync (`Zero duplicate registration required — continue using existing Mehta HMS`).
4. **IT & Admin Setup View:** Local on-prem status cards (`HMS Read-Only Mode Verified`, `Local Document Storage & SHA-256`, `Scanner Folder / Upload Intake`, `Role Permissions`, `Backup & AI Service Mode Toggle: Online | Busy | Offline`).
5. **`How It Works & 7-Step Pilot` Tab:** Clear visual walkthrough of all 10 sections of the Mehta Hospital Companion specification + interactive 7-step local pilot tracker.

## 4. Owned Files in This Folder
- `CONTEXT.md` — UI/UX tokens, role views, and words-vs-symbols contract
- `TODO.md` — Feature checklist
- Source UI mirrored/built cleanly into `docs/index.html`, `docs/styles.css`, `docs/app.js`, and `docs/data/seed_snapshot.json`
