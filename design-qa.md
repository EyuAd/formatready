# FormatReady Figma redesign QA

final result: passed

Date: 21 October 2026.

## Source and scope
- Visual source: https://butter-heart-22251467.figma.site/ (the user's FormatReady Figma Make design).
- Replaced the application shell and student/operations screens using the supplied CSS, source icons, and brand component. Existing Django processing, ownership, CSRF, retention, payment verification, and private storage remain integrated.
- Canonical source: qa/figma-overview.jpg; implementation: qa/implementation-overview-final.jpg. Both are 1440 × 1000 pixels at a 1440 × 1000 CSS viewport. No density scaling was needed for this pair.
- Additional source captures: qa/figma-upload.jpg, qa/figma-headings.jpg, qa/figma-review.jpg, qa/figma-payments.jpg. These desktop captures exclude approximately 15 pixels of scrollbar width. Comparison boards pad/crop to a 1440 × 1000 content frame; scrollbar/capture differences are not design findings.
- First implementation captures: qa/implementation-overview-full.jpg, qa/implementation-upload.jpg, qa/implementation-headings.jpg, qa/implementation-review.jpg, qa/implementation-payments.jpg.
- Post-fix evidence: qa/implementation-upload-final.jpg, qa/implementation-payments-final.jpg, qa/mobile-overview-final.jpg, qa/mobile-upload-final.jpg, qa/mobile-menu-final.jpg, qa/mobile-review-final.jpg.
- Preview verified: https://formatready-mxgfq7a5q-eyu-builds.vercel.app/. All evidence uses synthetic documents and accounts. The app was tested using the in-app browser, as requested.

## Findings and iteration
1. [P2, resolved] The upload footer initially hid the primary action until a file was chosen. The supplied design keeps the action visible. The button now remains visible and disabled until a valid DOCX is selected. Desktop/mobile captures show it; choosing the synthetic file enabled it and the browser upload completed.
2. [P2, resolved] The payment grid required horizontal scrolling to see its status column at 1440 pixels. Adjusted column minima/gaps. The revised desktop capture shows the status column. Browser measurements confirm table clientWidth and scrollWidth are both 742 pixels.
3. [P1, resolved] A permission-bearing account without the staff flag could reach approval controls and trigger an uncaught PermissionError. The view now rejects non-staff accounts with 403 before mutation, and the form is hidden for them. Regression coverage verifies both permission and staff requirements. A staff demonstration approval was exercised and appeared in the audit history.
4. [P2, resolved] Ready/download badges used reversed semantic colors compared with the design. Restored green ready, blue downloadable, amber input-needed states; see the final focused table comparison.
5. [P2, resolved] Mobile document actions had small tap targets. Increased them to 44 pixels while preserving the compact card layout. Mobile drawer traps focus, closes with Escape, and restores the trigger state.
6. [P2, resolved] Draft templates linked to a public detail route that returned 404. Added a permission-protected draft detail route, marked unavailable templates accurately, and filtered operations navigation by permission.

No remaining actionable P0/P1/P2 issues in the inspected states.

## Comparison evidence
- Full-view boards: qa/figma-comparison-overview.jpg, qa/figma-comparison-upload.jpg, qa/figma-comparison-headings.jpg, qa/figma-comparison-payments.jpg; final boards use the revised implementation where applicable.
- Focused typography/card comparison: qa/figma-focus-header.jpg.
- Focused table/status comparison: qa/figma-focus-table.jpg.
- Focused final upload/payment comparisons: qa/figma-focus-upload-final.jpg, qa/figma-focus-payments-final.jpg.
- Mobile tested at 390 × 844 CSS pixels. Overview and upload document widths equal 390 pixels; the preview with zoom remains within its scroll container. Drawer, heading/cover navigation, upload, and page controls work.
- Some final desktop viewport screenshots were downsampled by the in-app browser renderer. Crisp full-page initial captures and mobile captures supplement these; this is a capture limitation, not a claim of pixel-level fidelity.

## Required fidelity surfaces
- Typography: local Inter matches the reference family, weights, heading scale, small labels, and line-height. Document text is the actual rendered output rather than a mock preview.
- Layout: navy 256-pixel sidebar, 72-pixel desktop header, warm canvas, continuation card, tables, vertical upload cards, split heading editor, page thumbnails/report sidebar, and payment detail panel follow the supplied source. Desktop/mobile full views and focused crops were compared together.
- Colors/tokens: original navy, cobalt, warm neutral surfaces, subtle borders/shadows, and semantic status colors are retained.
- Assets: reused source SVG icons and the supplied brand component; no generated imagery or approximated illustrations were needed. Actual PDF-page images load at 849 pixels wide.
- Copy/content: real usernames, reviewed sample templates, prices, dates, payment statuses, and processing reports replace Figma fixture data. Retention correctly says after upload; unofficial sample templates and demonstration payments remain explicit.

## Intentional product adaptations
The real application includes cover fields, a fourth download step, an explicit review confirmation, server-backed filters with an Apply fallback, actual processing warnings, and role-restricted administration. The Figma's fictional institutional approvals, median review time, automatic-save claim, and retention-after-download claim were not presented as real capabilities. Supporting routes use the same visual system.

## Verification
- 25 existing Django tests passed; all six new workspace regression tests passed, including the added non-staff approval case.
- Strict TypeScript build passed; both signed-file-grant tests passed. No pending model migrations.
- Hosted sample and 5,333,629-byte direct-upload acceptance checks passed queue inspection, heading confirmation, DOCX/PDF generation, PNG preview, and anonymous/unpaid access guards.
- Browser flow passed native file selection → TypeScript private upload → inspection → headings/cover → formatting → actual five-page preview. Page switching showed Page 2 of 5; 125% zoom stayed inside the preview container.
- Demonstration approval recorded a paid audit event. No real money was transferred.
- Final browser console check found no application errors or warnings on the corrected preview.

## Follow-up polish
- [P3] A few icon strokes inside links render darker than the source's blue-tinted glyphs.
- Native Microsoft Word pagination and field refresh still require the manual checks documented in docs/verification.md.
