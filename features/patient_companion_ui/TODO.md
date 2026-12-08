# Feature TODO — `patient_companion_ui` (Unified Patient View, Staff Roles & 7-Step Pilot Guide)

- [ ] **1. `mehtahospital.com` Apple-Simple Design System (`docs/styles.css`)**
  - [ ] Implement `#3072C9` / `#00AFD0` / `#278522` / `#89C53F` / `#F6F9FB` tokens, high-contrast typography, responsive 3-column clinical workspace (Patient Directory → Unified Patient View → Side-by-Side Source Document Viewer), and clean modal/drawer transitions.
- [ ] **2. Interactive Companion Workspace (`docs/index.html` & `docs/app.js`)**
  - [ ] Wire live API + seamless browser-local state fallback (`docs/data/seed_snapshot.json`) so every button (`Confirm`, `Edit Value`, `Reclassify`, `Re-link Patient`, `Scan / Upload`, `AI Online / Busy / Offline`, `Process Queued Scans`) works identically on `http://127.0.0.1:8840` AND GitHub Pages!
  - [ ] Wire side-by-side scanned document viewer with page switcher and highlighted extraction region (`source_region` box).
  - [ ] Wire all 4 Staff Role perspectives (`Doctor`, `Nurse & MRD`, `Registration`, `IT / Admin`) + `How It Works & 7-Step Pilot` tab.
- [ ] **3. Built-In Browser Playwright Verification**
  - [ ] Open in the built-in browser, exercise every tab, patient, source-link highlight, value correction, wrong-patient re-link, and `AI Offline` upload flow, and fix any layout or interaction rough edges.
