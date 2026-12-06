# ADHD Zebra UI Improvements Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement 13 UI/UX improvements to the ADHD Zebra clinical tool covering layout fixes, color coherence, new annotation splitting, unlimited uploads, OCR text editor, and more.

**Architecture:** Three batches — Batch 1 (visual/layout, pure frontend), Batch 2 (behavior changes, frontend logic), Batch 3 (OCR editor, requires frontend + backend split). All frontend code is React + TypeScript + Tailwind in `frontend/src/`. Backend is Python FastAPI in `backend/app/`.

**Tech Stack:** React 18, TypeScript, Tailwind CSS, Recharts, Lucide React, FastAPI, Python

## Global Constraints

- Internal enum value `ValenceType.IRRELEVANT = "irrelevant"` must NOT be renamed (backend compatibility)
- Internal enum value `AnalysisCategory.IRRELEVANT = "Irrelevant"` must NOT be renamed (backend compatibility)
- Display label for irrelevant type: `"Kein Symptom/Kompetenz"` (replaces all user-facing "Irrelevant"/"Is irrelevant" strings)
- Color palette (use these exact values everywhere): Klinisch=red (`#ef4444`/`bg-red-500`/`text-red-600`), Subklinisch=yellow (`#f59e0b`/`bg-amber-400`/`text-amber-600`), Kompetenz=green (`#22c55e`/`bg-green-500`/`text-green-700`), Symptom=orange (`#f97316`/`bg-orange-500`/`text-orange-700`), Kein Symptom/Kompetenz=grey (`#94a3b8`/`bg-slate-400`/`text-slate-500`)
- Annotated text highlight colors: symptom=`bg-orange-100 border-orange-400 text-orange-900`, competence=`bg-green-100 border-green-400 text-green-900`, irrelevant=`bg-slate-100 border-slate-300 text-slate-500 line-through`
- Quick Review disabled tooltip text (exact German): `"Der Schnelle Review Modus ist derzeit deaktiviert, bis dem Modell genug vertraut werden kann und die entsprechenden Tests abgeschlossen sind mit positiven Ergebnissen."`
- Expand hint text (exact German): `"Um Subkategorien zu sehen, einfach anklicken"`
- Processing text (exact German): `"Suche nach Kompetenzen, Symptomen und irrelevanten Passagen in den hochgeladenen Dokumenten"`
- Cut-off tooltip addition (exact German): `"Hinweis: Der Cut-off-Wert basiert ausschließlich auf sächsischen Grundschulzeugnissen und ist möglicherweise nicht auf andere Bundesländer übertragbar."`
- Zebra GIF: embed via `<img src="https://media.tenor.com/lsA8BqHhsagAAAAi/zebra-run.gif" alt="Zebra läuft" />` (animated GIF from Tenor post 2624025419231566099)
- No 8-file cap: remove the `selectedItems.length + files.length > 8` guard in `Upload.tsx`
- New field `isRepeating?: boolean` on `UploadFileItem` and `AnalysisFile`
- New view state `'OCR_REVIEW'` added to the pipeline state machine
- New backend endpoints: `POST /api/upload-and-extract` and `POST /api/start-analysis`
- Working directory: `/Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation`

---

## File Map

### Batch 1 files (modified)
- `frontend/src/components/Upload.tsx` — sticky footer, remove cap, remove Tutorial button
- `frontend/src/components/Review_page/AnnotationReview.tsx` — Zebra GIF, processing text
- `frontend/src/components/Review_page/ReviewModeSelection.tsx` — disable Quick Review
- `frontend/src/components/Result_page/result_components/details/AnnotationDetails.tsx` — color fixes, rename irrelevant label
- `frontend/src/components/Result_page/result_components/details/DetailsTab.tsx` — sticky right panel, color fixes, rename irrelevant label, annotation text colors
- `frontend/src/components/Result_page/result_components/statistics/charts/DevelopmentChartSection.tsx` — chart height, x-axis computed grades
- `frontend/src/components/Result_page/result_components/statistics/charts/MainCriteriaCharts.tsx` — expand hint text, x-axis computed grades
- `frontend/src/components/Result_page/result_components/statistics/charts/InattentionSubCharts.tsx` — x-axis computed grades
- `frontend/src/components/Result_page/result_components/overview/OverviewTab.tsx` — cut-off tooltip, chart size
- `frontend/src/components/Result_page/Result.css` — sticky annotation panel CSS, annotation color classes
- `frontend/src/components/Review_page/ReviewItem.tsx` — rename irrelevant label
- `frontend/src/components/Review_page/AnnotationEdit.tsx` — rename irrelevant label

### Batch 2 files (modified/created)
- `frontend/src/types.ts` — add `isRepeating` to `UploadFileItem` and `AnalysisFile`
- `frontend/src/components/Upload.tsx` — add repeating detection, remove 8-file cap
- `frontend/src/components/Result_page/result_components/details/DetailsTab.tsx` — floating selection popover

### Batch 3 files (created/modified)
- `frontend/src/components/OcrTextEditor.tsx` — new component
- `frontend/src/hooks/useAnalysisPipeline.ts` — add OCR_REVIEW state, split startAnalysis
- `frontend/src/App.tsx` — add OCR_REVIEW view state branch
- `frontend/src/types.ts` — add OcrExtractedFile interface, OCR_REVIEW to ViewState
- `backend/app/api/upload.py` — new endpoints upload-and-extract, start-analysis
- `backend/app/services/analysis_service.py` (or equivalent) — split OCR from annotation

---

## Task 1: Batch 1a — Upload page sticky footer + remove Tutorial button

**Files:**
- Modify: `frontend/src/components/Upload.tsx`

**Interfaces:**
- Produces: Upload page with sticky bottom bar containing Zurück + Nutzungsanleitung buttons, no Tutorial button, upload drop zone capped in height

- [ ] **Step 1: Read the current Upload.tsx fully**

Read `frontend/src/components/Upload.tsx` lines 1-503 to understand current layout.

- [ ] **Step 2: Identify Tutorial button location**

Search for "Tutorial" in Upload.tsx — remove any button/link referencing "Tutorial Wiederholen" or similar.

- [ ] **Step 3: Wrap layout in flex-col h-screen structure**

Change the top-level container to use `flex flex-col min-h-screen` (or `h-full`). The scrollable content area (file list, grade selection) gets `flex-1 overflow-y-auto`. The bottom action bar gets `sticky bottom-0` with `bg-white border-t border-slate-200 p-4 shadow-lg`.

The drop zone div should have `max-h-40` added to prevent it from dominating the viewport.

- [ ] **Step 4: Move Zurück and navigation buttons to sticky footer**

Buttons that were previously scattered (back button, nutzungsanleitung) move into the sticky bottom bar. Keep the "Analyse starten" / upload trigger button prominently in the footer.

- [ ] **Step 5: Build and verify**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation/frontend
npm run build 2>&1 | tail -20
```
Expected: build succeeds with no errors.

- [ ] **Step 6: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add frontend/src/components/Upload.tsx
git commit -m "feat: upload page sticky footer, remove tutorial button, cap dropzone height"
```

---

## Task 2: Batch 1b — Statistics charts fit on screen

**Files:**
- Modify: `frontend/src/components/Result_page/result_components/statistics/charts/DevelopmentChartSection.tsx`
- Modify: `frontend/src/components/Result_page/result_components/overview/OverviewTab.tsx`
- Modify: `frontend/src/components/Result_page/result_components/statistics/charts/CapsuleChart.tsx`

**Interfaces:**
- Produces: Charts use `h-[min(200px,30vh)]` instead of fixed 280px; overview chart fits in viewport

- [ ] **Step 1: Read DevelopmentChartSection.tsx**

Read full file. Find all `h-[280px]` instances.

- [ ] **Step 2: Change chart heights in DevelopmentChartSection**

Replace `h-[280px]` with `h-[min(200px,30vh)]` in both chart divs (symptom and competence charts).

Also reduce the outer grid gap: `gap-8` → `gap-4` and padding `p-6` → `p-4`.

- [ ] **Step 3: Read OverviewTab.tsx**

Read full OverviewTab.tsx. Check CapsuleChart usage and any fixed heights in the overview split layout.

- [ ] **Step 4: Cap CapsuleChart height**

In `OverviewTab.tsx`, add `className` or inline style to the `overview-split-right` div to cap height: `max-h-[60vh] overflow-hidden`.

Read `CapsuleChart.tsx` to check if it has internal fixed heights to reduce.

- [ ] **Step 5: Build and verify**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation/frontend
npm run build 2>&1 | tail -20
```

- [ ] **Step 6: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add frontend/src/components/Result_page/result_components/statistics/charts/DevelopmentChartSection.tsx
git add frontend/src/components/Result_page/result_components/overview/OverviewTab.tsx
git add frontend/src/components/Result_page/result_components/statistics/charts/CapsuleChart.tsx
git commit -m "feat: reduce statistics chart heights to fit viewport"
```

---

## Task 3: Batch 1c — Annotation details panel sticky in Details tab

**Files:**
- Modify: `frontend/src/components/Result_page/Result.css`
- Modify: `frontend/src/components/Result_page/result_components/details/DetailsTab.tsx`

**Interfaces:**
- Produces: Right panel (`details-split-right`) is `position: sticky; top: 1rem; max-height: calc(100vh - 2rem); overflow-y: auto` — always visible without scrolling when a text passage is clicked

- [ ] **Step 1: Read Result.css**

Read `frontend/src/components/Result_page/Result.css` fully to find `.details-split`, `.details-split-right`, `.details-split-left` rules.

- [ ] **Step 2: Update CSS for sticky right panel**

In Result.css, update `.details-split-right`:
```css
.details-split-right {
  position: sticky;
  top: 1rem;
  max-height: calc(100vh - 2rem);
  overflow-y: auto;
  align-self: flex-start;
}
```

Ensure `.details-split` has `align-items: flex-start` (not stretch).

- [ ] **Step 3: Ensure the parent container allows sticky**

The parent of `.details-split` must NOT have `overflow: hidden` or `overflow: auto` — check in Result.css and DetailsTab.tsx. If the `result-content` wrapper clips overflow, adjust it.

- [ ] **Step 4: Build and verify**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation/frontend
npm run build 2>&1 | tail -20
```

- [ ] **Step 5: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add frontend/src/components/Result_page/Result.css
git commit -m "feat: make annotation details panel sticky so it stays visible without scrolling"
```

---

## Task 4: Batch 1 — Color coherence + rename irrelevant label

**Files:**
- Modify: `frontend/src/components/Result_page/result_components/details/AnnotationDetails.tsx`
- Modify: `frontend/src/components/Result_page/result_components/details/DetailsTab.tsx`
- Modify: `frontend/src/components/Result_page/Result.css`
- Modify: `frontend/src/components/Review_page/ReviewItem.tsx`
- Modify: `frontend/src/components/Review_page/AnnotationEdit.tsx`

**Interfaces:**
- Produces: All user-facing "Irrelevant"/"Is irrelevant" display labels changed to "Kein Symptom/Kompetenz". Color palette applied: symptom=orange, competence=green, irrelevant=grey, klinisch=red, subklinisch=yellow. Annotated text highlights: symptom=orange bg, competence=green bg, irrelevant=grey strikethrough. Internal enum values unchanged.

- [ ] **Step 1: Read all target files**

Read `AnnotationDetails.tsx`, `DetailsTab.tsx`, `Result.css`, `ReviewItem.tsx`, `AnnotationEdit.tsx` fully.

- [ ] **Step 2: Update AnnotationDetails.tsx**

`getTypeLabel`: change `return 'Irrelevant'` → `return 'Kein Symptom/Kompetenz'`

`getTypeColor`: update CSS class names to match new colors:
```ts
function getTypeColor(type: string): string {
  if (type === 'competence') return 'annotation-type-competence';  // green
  if (type === 'symptom') return 'annotation-type-symptom';        // orange
  return 'annotation-type-irrelevant';                             // grey
}
```

`getSeverityColor`:
```ts
function getSeverityColor(severity: number): string {
  if (severity === 0) return 'text-slate-500';
  if (severity === 1) return 'text-amber-600';   // Subklinisch = yellow
  return 'text-red-600';                          // Klinisch = red
}
```

In the category dropdown in edit mode, change `getCategoryLabel(AnalysisCategory.IRRELEVANT)` — verify `categoryLabel.ts` util returns "Kein Symptom/Kompetenz" (update it if needed).

- [ ] **Step 3: Update getCategoryLabel utility**

Read `frontend/src/utils/categoryLabel.ts`. Update the mapping so `AnalysisCategory.IRRELEVANT` → `"Kein Symptom/Kompetenz"`.

- [ ] **Step 4: Update DetailsTab.tsx filter chips and legend**

Filter chips:
- Symptom chip: `bg-orange-100 border-orange-300 text-orange-800` (active), label stays "Symptom"
- Competence chip: `bg-green-100 border-green-300 text-green-800` (active), label stays "Kompetenz"
- Irrelevant chip: `bg-slate-100 border-slate-300 text-slate-600` (active), label → "Kein Symptom/Kompetenz"
- Klinisch chip: `bg-red-100 border-red-300 text-red-800` (active)
- Subklinisch chip: `bg-yellow-100 border-yellow-300 text-yellow-800` (active)

Legend dots:
- `legend-dot red` → Symptom (orange: change to `style={{ background: '#f97316' }}`)
- `legend-dot green` → Kompetenz (keep green)
- Grey dot label → "Kein Symptom/Kompetenz"

`renderAnnotatedText` span colors:
```ts
if (ann.type === 'competence') {
  colorClass = 'bg-green-100 text-green-900 border-green-400';
} else if (ann.type === 'irrelevant' || ann.category === 'Irrelevant') {
  colorClass = 'bg-slate-100 text-slate-500 border-slate-300 line-through decoration-slate-400';
} else {
  // symptom
  colorClass = 'bg-orange-100 text-orange-900 border-orange-400';
}
```

Badge for "Symptomscore" in `detail-header`:
```tsx
<span className="detail-badge symptom">
```
Update `Result.css` `.detail-badge.symptom` to use orange.

- [ ] **Step 5: Update Result.css annotation type classes**

```css
.annotation-type-competence {
  background: #dcfce7;
  color: #15803d;
  border-color: #86efac;
}
.annotation-type-symptom {
  background: #ffedd5;
  color: #c2410c;
  border-color: #fb923c;
}
.annotation-type-irrelevant {
  background: #f1f5f9;
  color: #64748b;
  border-color: #cbd5e1;
}
.detail-badge.symptom {
  background: #ffedd5;
  color: #c2410c;
  border-color: #fb923c;
}
```

- [ ] **Step 6: Update ReviewItem.tsx**

Read the file. Find any "Irrelevant" display label → replace with "Kein Symptom/Kompetenz". Update color classes for types to match palette.

- [ ] **Step 7: Update AnnotationEdit.tsx**

Read the file. Find "Irrelevant" option text → "Kein Symptom/Kompetenz". Update any color classes.

- [ ] **Step 8: Build and verify**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation/frontend
npm run build 2>&1 | tail -20
```

- [ ] **Step 9: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add frontend/src/components/Result_page/result_components/details/AnnotationDetails.tsx
git add frontend/src/components/Result_page/result_components/details/DetailsTab.tsx
git add frontend/src/components/Result_page/Result.css
git add frontend/src/components/Review_page/ReviewItem.tsx
git add frontend/src/components/Review_page/AnnotationEdit.tsx
git add frontend/src/utils/categoryLabel.ts
git commit -m "feat: color coherence + rename irrelevant to Kein Symptom/Kompetenz"
```

---

## Task 5: Batch 1 — Zebra GIF + processing text + cut-off tooltip + expand hint + disable Quick Review

**Files:**
- Modify: `frontend/src/components/Review_page/AnnotationReview.tsx`
- Modify: `frontend/src/components/Review_page/ReviewModeSelection.tsx`
- Modify: `frontend/src/components/Result_page/result_components/overview/OverviewTab.tsx`
- Modify: `frontend/src/components/Result_page/result_components/statistics/charts/MainCriteriaCharts.tsx`

**Interfaces:**
- Produces: Zebra GIF shown during processing; correct processing text; cut-off tooltip has Saxon note; expand hint text updated; Quick Review card is visually disabled with tooltip

- [ ] **Step 1: Replace animation in AnnotationReview.tsx**

Read `AnnotationReview.tsx` lines 543-581. Replace the entire animated sliding-files HTML block (lines 544-581 roughly) with:

```tsx
<div className="flex flex-col items-center justify-center py-8">
  <img
    src="https://media.tenor.com/lsA8BqHhsagAAAAi/zebra-run.gif"
    alt="Zebra läuft"
    className="w-48 h-auto mb-4"
  />
</div>
```

Change processing text (line ~594):
- Header: keep `'Suche nach Annotationen...'`
- Body: change `'Bisher wurden keine Annotationen gefunden, die überprüft werden müssen. Die Analyse läuft noch.'` → `'Suche nach Kompetenzen, Symptomen und irrelevanten Passagen in den hochgeladenen Dokumenten'`

- [ ] **Step 2: Disable Quick Review in ReviewModeSelection.tsx**

Read `ReviewModeSelection.tsx` fully. For the `'quick'` mode card button:

```tsx
// Wrap the 'quick' card in a tooltip div and disable the button
{card.mode === 'quick' ? (
  <div
    className="relative group/quickdisabled"
    title="Der Schnelle Review Modus ist derzeit deaktiviert, bis dem Modell genug vertraut werden kann und die entsprechenden Tests abgeschlossen sind mit positiven Ergebnissen."
  >
    <button
      key={card.mode}
      disabled
      className={`group text-left bg-white rounded-2xl border border-slate-200 shadow-sm p-6 flex flex-col h-full opacity-50 cursor-not-allowed`}
    >
      {/* same interior content */}
    </button>
    <span className="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-2 w-72 rounded-lg bg-slate-800 p-3 text-xs text-white shadow-xl opacity-0 group-hover/quickdisabled:opacity-100 transition-opacity z-30">
      Der Schnelle Review Modus ist derzeit deaktiviert, bis dem Modell genug vertraut werden kann und die entsprechenden Tests abgeschlossen sind mit positiven Ergebnissen.
    </span>
  </div>
) : (
  <button key={card.mode} onClick={() => onSelectMode(card.mode)} className={...}>
    {/* existing interior */}
  </button>
)}
```

- [ ] **Step 3: Update cut-off tooltip in OverviewTab.tsx**

Read `OverviewTab.tsx`. Find the `InfoTooltip` for "Integrated Index" (around line 133). Update text:
```tsx
<InfoTooltip text="Kombinierter Wert aus Symptom- und Kompetenzscore. Ein Wert > 0.59 gilt als klinisch auffällig (Referenz: TES-ADHD Normstichprobe). Hinweis: Der Cut-off-Wert basiert ausschließlich auf sächsischen Grundschulzeugnissen und ist möglicherweise nicht auf andere Bundesländer übertragbar." />
```

- [ ] **Step 4: Update expand hint text in MainCriteriaCharts.tsx**

Read `MainCriteriaCharts.tsx`. In `CRITERIA` array, the A criterion has `sublabel: 'Klicken zum Aufklappen der 9 Sub-Kriterien'`. Change to:
```ts
sublabel: 'Um Subkategorien zu sehen, einfach anklicken',
```

- [ ] **Step 5: Build and verify**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation/frontend
npm run build 2>&1 | tail -20
```

- [ ] **Step 6: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add frontend/src/components/Review_page/AnnotationReview.tsx
git add frontend/src/components/Review_page/ReviewModeSelection.tsx
git add frontend/src/components/Result_page/result_components/overview/OverviewTab.tsx
git add frontend/src/components/Result_page/result_components/statistics/charts/MainCriteriaCharts.tsx
git commit -m "feat: zebra GIF animation, updated processing text, cut-off tooltip, expand hint, disable quick review"
```

---

## Task 6: Batch 2 — X-axis shows only uploaded grades (with gap-fill)

**Files:**
- Modify: `frontend/src/components/Result_page/result_components/statistics/charts/DevelopmentChartSection.tsx`
- Modify: `frontend/src/components/Result_page/result_components/statistics/charts/MainCriteriaCharts.tsx`
- Modify: `frontend/src/components/Result_page/result_components/statistics/charts/InattentionSubCharts.tsx`

**Interfaces:**
- Produces: `computeGradesToShow(files: AnalysisFile[]): number[]` utility used by all three charts. Returns grades from min to max of uploaded grades. Example: uploaded={1,3} → [1,2,3]; uploaded={2,4} → [2,3,4]; uploaded={} → [1,2,3,4] (fallback). Chart data arrays and XAxis use only these grades.

- [ ] **Step 1: Read all three chart files**

Read `DevelopmentChartSection.tsx`, `MainCriteriaCharts.tsx`, `InattentionSubCharts.tsx` fully.

- [ ] **Step 2: Create computeGradesToShow helper**

In `DevelopmentChartSection.tsx` add at top (before component):
```ts
function computeGradesToShow(files: AnalysisFile[]): number[] {
  const uploadedGrades = files
    .filter(f => f.year && f.year >= 1 && f.year <= 4)
    .map(f => f.year as number);
  if (uploadedGrades.length === 0) return [1, 2, 3, 4]; // fallback
  const min = Math.min(...uploadedGrades);
  const max = Math.max(...uploadedGrades);
  return Array.from({ length: max - min + 1 }, (_, i) => min + i);
}
```

- [ ] **Step 3: Update DevelopmentChartSection data computation**

Replace `[1, 2, 3, 4].map(grade => {` with:
```ts
const gradesToShow = computeGradesToShow(files);
const developmentData: ChartDataPoint[] = gradesToShow.map(grade => {
```

- [ ] **Step 4: Update MainCriteriaCharts**

Copy the same `computeGradesToShow` function into `MainCriteriaCharts.tsx` (or extract to a shared util file `frontend/src/utils/chartGrades.ts` and import in both).

In `aggregateCriterion`, replace `return [1, 2, 3, 4].map(grade => {` with:
```ts
const gradesToShow = computeGradesToShow(files);
return gradesToShow.map(grade => {
```

Pass `files` into `aggregateCriterion` so it can compute grades (it already receives `files`).

- [ ] **Step 5: Update InattentionSubCharts**

Read `InattentionSubCharts.tsx`. Apply the same pattern — replace hardcoded `[1,2,3,4]` with `computeGradesToShow(files)`. Import or duplicate the helper.

- [ ] **Step 6: Extract to shared util (preferred)**

Create `frontend/src/utils/chartGrades.ts`:
```ts
import { AnalysisFile } from '../types';

export function computeGradesToShow(files: AnalysisFile[]): number[] {
  const uploadedGrades = files
    .filter(f => f.year && f.year >= 1 && f.year <= 4)
    .map(f => f.year as number);
  if (uploadedGrades.length === 0) return [1, 2, 3, 4];
  const min = Math.min(...uploadedGrades);
  const max = Math.max(...uploadedGrades);
  return Array.from({ length: max - min + 1 }, (_, i) => min + i);
}
```

Import this in all three chart files and remove the duplicated inline versions.

- [ ] **Step 7: Build and verify**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation/frontend
npm run build 2>&1 | tail -20
```

- [ ] **Step 8: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add frontend/src/utils/chartGrades.ts
git add frontend/src/components/Result_page/result_components/statistics/charts/DevelopmentChartSection.tsx
git add frontend/src/components/Result_page/result_components/statistics/charts/MainCriteriaCharts.tsx
git add frontend/src/components/Result_page/result_components/statistics/charts/InattentionSubCharts.tsx
git commit -m "feat: x-axis shows only uploaded grades with gap-fill"
```

---

## Task 7: Batch 2 — Unlimited uploads + duplicate class repeating marker

**Files:**
- Modify: `frontend/src/types.ts`
- Modify: `frontend/src/components/Upload.tsx`
- Modify: `frontend/src/components/Review_page/AnnotationReview.tsx` (sidebar badge)
- Modify: `frontend/src/components/Result_page/result_components/ResultSidebar.tsx` (sidebar badge)

**Interfaces:**
- `UploadFileItem.isRepeating?: boolean` — new field
- `AnalysisFile.isRepeating?: boolean` — new field
- Upload.tsx: no 8-file cap; when year+halbjahr collision detected for newly added item, show "Als Wiederholung markieren" checkbox
- Repeating files shown with "(Wdh.)" badge in sidebars

- [ ] **Step 1: Add isRepeating to types.ts**

Read `frontend/src/types.ts`. Add `isRepeating?: boolean` to `UploadFileItem` interface (after `isHalfYear`). Add `isRepeating?: boolean` to `AnalysisFile` interface (after `isHalfYear`).

- [ ] **Step 2: Remove 8-file cap in Upload.tsx**

Read `Upload.tsx` fully. Find:
```ts
if (selectedItems.length + files.length > 8) {
  alert("Maximal 8 Dateien erlaubt...");
  return;
}
```
Delete these 4 lines entirely.

- [ ] **Step 3: Add collision detection + repeating checkbox in Upload.tsx**

In the grade selection step (step 2 of Upload.tsx), for each item being configured, check if any OTHER item in `selectedItems` already has the same `year` and `isHalfYear`. If so, show a checkbox:

```tsx
{/* Inside the per-item grade-selection card */}
{(() => {
  const collision = selectedItems.some(
    other => other.id !== item.id && other.year === item.year && item.year !== 0 && other.isHalfYear === item.isHalfYear
  );
  return collision ? (
    <div className="flex items-center gap-2 mt-2">
      <input
        type="checkbox"
        id={`repeat-${item.id}`}
        checked={item.isRepeating ?? false}
        onChange={e => updateItem(item.id, { isRepeating: e.target.checked })}
        className="w-4 h-4"
      />
      <label htmlFor={`repeat-${item.id}`} className="text-sm text-amber-700 font-medium">
        Als Wiederholung markieren
      </label>
    </div>
  ) : null;
})()}
```

Add `updateItem` helper in Upload.tsx:
```ts
const updateItem = (id: string, updates: Partial<UploadFileItem>) => {
  setSelectedItems(prev => prev.map(item => item.id === id ? { ...item, ...updates } : item));
};
```

- [ ] **Step 4: Pass isRepeating through to onUpload**

The `onUpload(items)` call already passes the full `UploadFileItem[]`. Since we added `isRepeating` to the type, it will be included. Verify `useAnalysisPipeline` and the upload API call propagate `isRepeating` into `AnalysisFile`.

Read `frontend/src/hooks/useAnalysisPipeline.ts` to find where `AnalysisFile` objects are constructed from upload items. Add `isRepeating: item.isRepeating` to the mapping.

- [ ] **Step 5: Add "(Wdh.)" badge in AnnotationReview.tsx sidebar**

Read `AnnotationReview.tsx` lines 380-419. In the file list button, after the filename span, add:
```tsx
{file.isRepeating && (
  <span className="text-xs font-bold text-amber-700 bg-amber-100 rounded px-1">Wdh.</span>
)}
```

- [ ] **Step 6: Add "(Wdh.)" badge in ResultSidebar.tsx**

Read `ResultSidebar.tsx` fully. Find where file names/years are listed. Add the same badge where a repeating file is displayed.

- [ ] **Step 7: Build and verify**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation/frontend
npm run build 2>&1 | tail -20
```

- [ ] **Step 8: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add frontend/src/types.ts
git add frontend/src/components/Upload.tsx
git add frontend/src/components/Review_page/AnnotationReview.tsx
git add frontend/src/components/Result_page/result_components/ResultSidebar.tsx
git add frontend/src/hooks/useAnalysisPipeline.ts
git commit -m "feat: remove 8-file upload cap, add repeating class marker"
```

---

## Task 8: Batch 2 — Text selection floating popover + annotation split

**Files:**
- Modify: `frontend/src/components/Result_page/result_components/details/DetailsTab.tsx`
- Modify: `frontend/src/App.tsx` (ensure onCreateAnnotation prop flows)

**Interfaces:**
- Produces: After text selection in annotated text, a floating popover appears below selection with "Erstelle neue Annotation" button + category/severity selectors. On click: calls `onCreateAnnotation`; if selection is within an existing annotation, also calls `onUpdateAnnotation` to trim the parent's text_segment (removing the selected sub-span). If parent annotation text_segment becomes empty after removal, the parent annotation is deleted via a new `onDeleteAnnotation` prop or by setting category to a sentinel.

Note: The backend split endpoint (Task 9) is ideal but complex. For this task, implement the frontend-only version: create new annotation, update parent annotation's `text_segment` to remove the selected text. The backend `onUpdateAnnotation` already accepts arbitrary fields — pass `text_segment` in the update. If the backend doesn't support `text_segment` update yet (Task 9 handles that), still implement the frontend flow; it will work fully once Task 9 is done.

- [ ] **Step 1: Read DetailsTab.tsx fully**

Read `frontend/src/components/Result_page/result_components/details/DetailsTab.tsx` fully.

- [ ] **Step 2: Add floating popover state**

Add state for popover position:
```ts
const [popoverPos, setPopoverPos] = useState<{ x: number; y: number } | null>(null);
```

- [ ] **Step 3: Update text selection handler**

When `onTextSelect` is called, also capture the selection bounding rect to position the popover:

In `renderAnnotatedText`, the `onMouseUp` handler currently calls `onTextSelect(start, end, text)`. Add a second callback `onTextSelectWithPos` that also passes the bounding rect:

Change the function signature:
```ts
function renderAnnotatedText(
  fileResult, selectedId, onSelect, isVisible,
  onTextSelect?: (start: number, end: number, text: string, rect: DOMRect) => void
)
```

In `onMouseUp`:
```ts
const range = selection?.rangeCount ? selection.getRangeAt(0) : null;
const rect = range?.getBoundingClientRect();
if (end > start && rect) onTextSelect(start, end, text.substring(start, end), rect);
```

In DetailsTab, update the call site to capture the rect and set popover position:
```ts
(start, end, text, rect) => {
  setSelectedText({ start, end, text });
  setPopoverPos({ x: rect.left + rect.width / 2, y: rect.bottom + window.scrollY + 8 });
}
```

- [ ] **Step 4: Render floating popover**

Replace the existing bottom-of-text-box panel with a fixed-position popover:

```tsx
{selectedText && onCreateAnnotation && popoverPos && (
  <div
    className="fixed z-50 bg-white border border-slate-200 rounded-xl shadow-xl p-4 w-80"
    style={{ left: popoverPos.x - 160, top: popoverPos.y }}
  >
    <p className="text-xs font-semibold text-slate-500 mb-2 uppercase tracking-wide">Neue Annotation erstellen</p>
    <p className="text-sm text-slate-700 mb-3 line-clamp-2">„{selectedText.text}"</p>
    <div className="flex flex-col gap-2">
      <select value={newCategory} onChange={e => setNewCategory(e.target.value as AnalysisCategory)}
        className="rounded border border-slate-200 bg-white px-2 py-1 text-sm">
        <option value={AnalysisCategory.SYMPTOM}>Symptom</option>
        <option value={AnalysisCategory.COMPETENCE}>Kompetenz</option>
        <option value={AnalysisCategory.IRRELEVANT}>Kein Symptom/Kompetenz</option>
      </select>
      {newCategory === AnalysisCategory.SYMPTOM && (
        <select value={newSeverity} onChange={e => setNewSeverity(Number(e.target.value))}
          className="rounded border border-slate-200 bg-white px-2 py-1 text-sm">
          <option value={1}>Subklinisch</option>
          <option value={2}>Klinisch</option>
        </select>
      )}
      {newCategory === AnalysisCategory.SYMPTOM && (
        <select value={newSubcategory} onChange={e => setNewSubcategory(e.target.value)}
          className="rounded border border-slate-200 bg-white px-2 py-1 text-sm">
          <option value="Unaufmerksamkeit">Unaufmerksamkeit</option>
          <option value="Hyperaktivität">Hyperaktivität</option>
          <option value="Impulsivität">Impulsivität</option>
          <option value="Flüchtigkeitsfehler">Flüchtigkeitsfehler</option>
          <option value="Ablenkung">Ablenkung</option>
          <option value="Vergesslichkeit">Vergesslichkeit</option>
        </select>
      )}
      <button
        onClick={async () => {
          // Find parent annotation that contains this selection
          const parentAnn = file?.result?.content.annotations.find(
            a => a.start_offset <= selectedText.start && a.end_offset >= selectedText.end
          );
          // Create new annotation
          await onCreateAnnotation(file!.file_id, {
            start_offset: selectedText.start,
            end_offset: selectedText.end,
            text_segment: selectedText.text,
            category: newCategory,
            subcategory: newCategory === AnalysisCategory.SYMPTOM ? newSubcategory : '-',
            type: newCategory === AnalysisCategory.SYMPTOM ? ValenceType.SYMPTOM
              : newCategory === AnalysisCategory.COMPETENCE ? ValenceType.COMPETENCE
              : ValenceType.IRRELEVANT,
            severity: newCategory === AnalysisCategory.COMPETENCE ? 1
              : newCategory === AnalysisCategory.IRRELEVANT ? 0 : newSeverity,
          });
          // Trim parent annotation if selection was inside one
          if (parentAnn && onUpdateAnnotation) {
            const newText = parentAnn.text_segment.replace(selectedText.text, '').trim();
            if (newText.length > 0) {
              await onUpdateAnnotation(file!.file_id, parentAnn.id, { text_segment: newText } as any);
            }
            // If parent text_segment is now empty, mark as irrelevant (backend will handle cleanup)
          }
          setSelectedText(null);
          setPopoverPos(null);
        }}
        className="rounded bg-slate-800 px-3 py-2 text-white hover:bg-slate-700 text-sm font-semibold"
      >
        Erstelle neue Annotation
      </button>
      <button onClick={() => { setSelectedText(null); setPopoverPos(null); }}
        className="px-2 py-1 text-slate-500 text-sm text-center">Abbrechen</button>
    </div>
  </div>
)}
```

Close popover on click outside (add `useEffect` with mousedown listener that sets both to null if click is outside popover).

- [ ] **Step 5: Build and verify**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation/frontend
npm run build 2>&1 | tail -20
```

- [ ] **Step 6: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add frontend/src/components/Result_page/result_components/details/DetailsTab.tsx
git commit -m "feat: floating popover for text selection → new annotation with parent split"
```

---

## Task 9: Batch 3 — Backend OCR extraction endpoint

**Files:**
- Read: `backend/app/api/` directory structure
- Modify or create: `backend/app/api/upload.py` (or equivalent upload router)
- Modify: `backend/app/services/` (split OCR from annotation pipeline)

**Interfaces:**
- `POST /api/upload-and-extract` accepts multipart form with files + metadata JSON, returns `{ extraction_session_id: str, files: [{ file_id: str, filename: str, extracted_text: str }] }`
- `POST /api/start-analysis` accepts `{ extraction_session_id: str, files: [{ file_id: str, text: str, year: int, is_half_year: bool, is_repeating: bool }] }`, starts annotation job, returns `{ upload_session_id: str, file_ids: [str] }` — same shape as current upload response

- [ ] **Step 1: Explore backend structure**

Read `backend/app/api/` and `backend/app/services/` directories. Read the current upload endpoint (likely `backend/app/api/upload.py` or `backend/app/main.py`). Understand how OCR and annotation are currently chained.

- [ ] **Step 2: Add in-memory session store**

In `backend/app/core/` or as a module-level dict in the upload router, add a simple session store:
```python
import uuid
from typing import Dict, List
from dataclasses import dataclass

@dataclass
class OcrSession:
    files: List[dict]  # [{ file_id, filename, extracted_text }]

_ocr_sessions: Dict[str, OcrSession] = {}
```

- [ ] **Step 3: Implement upload-and-extract endpoint**

```python
@router.post("/upload-and-extract")
async def upload_and_extract(
    files: List[UploadFile] = File(...),
    metadata: str = Form(...),  # JSON string: [{ year, is_half_year, is_repeating }]
):
    meta_list = json.loads(metadata)
    session_id = str(uuid.uuid4())
    result_files = []
    
    for i, file in enumerate(files):
        file_id = str(uuid.uuid4())
        content = await file.read()
        # Call existing OCR service function
        extracted_text = await ocr_service.extract_text(content, file.content_type)
        result_files.append({
            "file_id": file_id,
            "filename": file.filename,
            "extracted_text": extracted_text,
            "year": meta_list[i].get("year", 0),
            "is_half_year": meta_list[i].get("is_half_year", False),
            "is_repeating": meta_list[i].get("is_repeating", False),
        })
    
    _ocr_sessions[session_id] = OcrSession(files=result_files)
    return { "extraction_session_id": session_id, "files": result_files }
```

- [ ] **Step 4: Implement start-analysis endpoint**

```python
@router.post("/start-analysis")
async def start_analysis(body: StartAnalysisRequest):
    # body.extraction_session_id, body.files (with possibly edited text)
    session = _ocr_sessions.get(body.extraction_session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    
    upload_session_id = str(uuid.uuid4())
    # Build file list using edited texts from body, metadata from session
    files_to_analyze = []
    for file_input in body.files:
        orig = next((f for f in session.files if f["file_id"] == file_input.file_id), None)
        if orig:
            files_to_analyze.append({
                **orig,
                "text": file_input.text,  # use edited text
            })
    
    # Kick off existing annotation pipeline (background task)
    background_tasks.add_task(run_annotation_pipeline, upload_session_id, files_to_analyze)
    
    # Clean up session
    del _ocr_sessions[body.extraction_session_id]
    
    file_ids = [f["file_id"] for f in files_to_analyze]
    return { "upload_session_id": upload_session_id, "file_ids": file_ids }
```

Define `StartAnalysisRequest` Pydantic model:
```python
from pydantic import BaseModel
class FileTextInput(BaseModel):
    file_id: str
    text: str
class StartAnalysisRequest(BaseModel):
    extraction_session_id: str
    files: List[FileTextInput]
```

- [ ] **Step 5: Register new routes**

Add the new router endpoints to `backend/app/main.py` (or wherever the router is registered). Ensure CORS allows the new paths if needed.

- [ ] **Step 6: Test endpoints manually**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
docker-compose -f docker-compose.dev.yml up -d backend
# Wait for backend to start
curl -X POST http://localhost:8000/api/upload-and-extract \
  -F "files=@beispiele/test.pdf" \
  -F 'metadata=[{"year":1,"is_half_year":false,"is_repeating":false}]'
```

Expected: JSON with `extraction_session_id` and `files[0].extracted_text`.

- [ ] **Step 7: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add backend/
git commit -m "feat: backend OCR extraction endpoint + start-analysis endpoint"
```

---

## Task 10: Batch 3 — Frontend OCR text editor component + pipeline integration

**Files:**
- Create: `frontend/src/components/OcrTextEditor.tsx`
- Modify: `frontend/src/hooks/useAnalysisPipeline.ts`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/types.ts`
- Modify: `frontend/src/api/` (add new API calls)

**Interfaces:**
- `OcrTextEditorProps`: `{ files: OcrExtractedFile[], onSave: (editedFiles: {file_id: string, text: string}[]) => void, onCancel: () => void }`
- `OcrExtractedFile`: `{ file_id: string, filename: string, extracted_text: string, year?: number, is_half_year?: boolean }`
- ViewState adds `'OCR_REVIEW'`
- `useAnalysisPipeline`: `startOcrExtraction(items)` transitions to OCR_REVIEW; `startAnnotationAnalysis(editedFiles)` transitions to PROCESSING

- [ ] **Step 1: Add types**

In `frontend/src/types.ts`, add:
```ts
export interface OcrExtractedFile {
  file_id: string;
  filename: string;
  extracted_text: string;
  year?: number;
  is_half_year?: boolean;
  is_repeating?: boolean;
}
```

- [ ] **Step 2: Add API functions**

Read `frontend/src/api/` to understand existing API patterns. In the relevant API file (likely `frontend/src/api/index.ts` or similar), add:

```ts
export async function uploadAndExtract(items: UploadFileItem[]): Promise<{ extraction_session_id: string, files: OcrExtractedFile[] }> {
  const formData = new FormData();
  items.forEach(item => formData.append('files', item.file));
  const metadata = items.map(item => ({
    year: item.year,
    is_half_year: item.isHalfYear,
    is_repeating: item.isRepeating ?? false,
  }));
  formData.append('metadata', JSON.stringify(metadata));
  const res = await fetch('/api/upload-and-extract', { method: 'POST', body: formData });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function startAnalysis(extraction_session_id: string, files: { file_id: string, text: string }[]): Promise<{ upload_session_id: string, file_ids: string[] }> {
  const res = await fetch('/api/start-analysis', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ extraction_session_id, files }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}
```

- [ ] **Step 3: Create OcrTextEditor.tsx**

```tsx
import { useState } from 'react';
import { OcrExtractedFile } from '../types';

interface OcrTextEditorProps {
  files: OcrExtractedFile[];
  onSave: (editedFiles: { file_id: string; text: string }[]) => void;
  onCancel: () => void;
}

export default function OcrTextEditor({ files, onSave, onCancel }: OcrTextEditorProps) {
  const [texts, setTexts] = useState<Record<string, string>>(
    Object.fromEntries(files.map(f => [f.file_id, f.extracted_text]))
  );
  const [activeFileId, setActiveFileId] = useState(files[0]?.file_id ?? '');

  const activeFile = files.find(f => f.file_id === activeFileId);

  return (
    <div className="flex flex-col h-screen bg-slate-50">
      {/* Header */}
      <div className="bg-white border-b border-slate-200 px-6 py-4">
        <h1 className="text-xl font-bold text-slate-900">Zeugnistext prüfen und bearbeiten</h1>
        <p className="text-sm text-slate-500 mt-1">
          Prüfen Sie den extrahierten Text und korrigieren Sie ggf. OCR-Fehler, bevor die Analyse startet.
        </p>
      </div>

      {/* File Tabs (only if multiple files) */}
      {files.length > 1 && (
        <div className="bg-white border-b border-slate-200 px-6 flex gap-2 overflow-x-auto">
          {files.map(f => (
            <button
              key={f.file_id}
              onClick={() => setActiveFileId(f.file_id)}
              className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap ${
                f.file_id === activeFileId
                  ? 'border-slate-800 text-slate-900'
                  : 'border-transparent text-slate-500 hover:text-slate-700'
              }`}
            >
              {f.year ? `Klasse ${f.year}${f.is_half_year ? ' (HJ)' : ''}` : f.filename}
            </button>
          ))}
        </div>
      )}

      {/* Text Editor Area */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        {activeFile && (
          <div className="max-w-4xl mx-auto">
            <p className="text-xs text-slate-400 mb-2">{activeFile.filename}</p>
            <textarea
              value={texts[activeFileId] ?? ''}
              onChange={e => setTexts(prev => ({ ...prev, [activeFileId]: e.target.value }))}
              className="w-full min-h-[60vh] p-4 border border-slate-200 rounded-xl font-serif text-slate-800 text-sm leading-relaxed resize-y focus:outline-none focus:ring-2 focus:ring-slate-400 bg-white shadow-sm"
              placeholder="Extrahierter Text erscheint hier..."
              spellCheck={false}
            />
          </div>
        )}
      </div>

      {/* Sticky Footer */}
      <div className="sticky bottom-0 bg-white border-t border-slate-200 px-6 py-4 flex items-center justify-between shadow-lg">
        <button
          onClick={onCancel}
          className="px-6 py-2.5 rounded-full border border-slate-300 text-slate-600 font-semibold hover:bg-slate-50 transition-colors"
        >
          Abbrechen
        </button>
        <button
          onClick={() => onSave(files.map(f => ({ file_id: f.file_id, text: texts[f.file_id] ?? f.extracted_text })))}
          className="px-8 py-2.5 rounded-full bg-slate-800 text-white font-bold hover:bg-slate-900 transition-colors shadow-md"
        >
          Speichern und analysieren
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Update useAnalysisPipeline**

Read `frontend/src/hooks/useAnalysisPipeline.ts` fully. Add:
- `'OCR_REVIEW'` to the `ViewState` type (also update in `types.ts` if defined there)
- State: `const [ocrFiles, setOcrFiles] = useState<OcrExtractedFile[]>([])`
- `startOcrExtraction(items: UploadFileItem[])`: calls `uploadAndExtract(items)`, stores result in `ocrFiles`, sets viewState to `'OCR_REVIEW'`
- `startAnnotationAnalysis(editedFiles)`: calls `startAnalysis(extractionSessionId, editedFiles)`, transitions to `'PROCESSING'` (then existing polling logic takes over with the returned `upload_session_id`)
- Expose `ocrFiles`, `startOcrExtraction`, `startAnnotationAnalysis` from the hook

Replace the existing `startAnalysis` (upload+analyze in one shot) call path: `App.tsx` calls `startOcrExtraction` on file upload instead.

- [ ] **Step 5: Update App.tsx**

Read `App.tsx`. Add:
```tsx
{viewState === 'OCR_REVIEW' && (
  <OcrTextEditor
    files={ocrFiles}
    onSave={startAnnotationAnalysis}
    onCancel={() => reset()}
  />
)}
```

Change the `onUpload` prop of `<Upload>` to call `startOcrExtraction` instead of the old `startAnalysis`.

- [ ] **Step 6: Build and verify**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation/frontend
npm run build 2>&1 | tail -20
```

- [ ] **Step 7: Commit**

```bash
cd /Users/I570146/Desktop/Uni/Master/seminar-sose-26-adhd-zebra/Implementation
git add frontend/src/components/OcrTextEditor.tsx
git add frontend/src/hooks/useAnalysisPipeline.ts
git add frontend/src/App.tsx
git add frontend/src/types.ts
git add frontend/src/api/
git commit -m "feat: OCR text editor before analysis - new view state and component"
```

---

## Self-Review Checklist

After all tasks:

1. **Item 1a** (Upload sticky footer) → Task 1 ✓
2. **Item 1b** (Charts fit screen) → Task 2 ✓
3. **Item 1c** (Details sticky panel) → Task 3 ✓
4. **Item 3** (Remove Tutorial button) → Task 1 ✓
5. **Item 4** (Text selection popover) → Task 8 ✓
6. **Item 5** (Expand hint text) → Task 5 ✓
7. **Item 6** (Zebra GIF + text) → Task 5 ✓
8. **Item 7** (Unlimited uploads + repeating) → Task 7 ✓
9. **Item 8** (OCR editor) → Tasks 9+10 ✓
10. **Item 9** (X-axis grades) → Task 6 ✓
11. **Item 10** (Cut-off tooltip) → Task 5 ✓
12. **Item 11** (Rename irrelevant) → Task 4 ✓
13. **Item 12** (Color coherence) → Task 4 ✓
14. **Item 13** (Disable quick review) → Task 5 ✓
