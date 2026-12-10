# [Burn2288 #8 | MASTER #25 | AD-02] — A1 graphic requests — FUNCTIONAL_TEST

Status: production artwork BLOCKED, existing inline SVG illustrations explicitly PROVISIONAL. No original private reference or production artwork copied into runtime or Git. Reference images are a design source, not approved distributable cutouts. No generation of substitute branding attempted.

| Asset | Private reference source | Requested output | Transparency | Use | Readiness / budget |
|---|---|---|---|---|---|
| Original FLOW symbol | 00-master.webp header, consistent 01-home.png | SVG owner master, or 256×256 lossless WebP/PNG | Yes, clean edges | Header 27–60 CSS px | Requested; ≤30 KiB target |
| Layered photo cards | 00-master.webp / 01-home.png hero and 02-studio.png | 640×480 WebP/PNG | Yes, retain soft purple glow without rectangle | Home hero / photo studio | Requested; ≤150 KiB target |
| Branded coin stack | 00-master.webp / 01-home.png wallet | 640×480 WebP/PNG | Yes | Home/account wallet | Requested; ≤150 KiB target |
| Clapperboard | 02-studio.png | 640×480 WebP/PNG | Yes | Video hub/composer | Requested; ≤150 KiB target |
| Microphone | 02-studio.png | 640×480 WebP/PNG | Yes | Voice hub/composer | Requested; ≤150 KiB target |
| Headphones | 02-studio.png | 640×480 WebP/PNG | Yes | Music hub/composer | Requested; ≤150 KiB target |
| Editing graphic | 02-studio.png workshop | 640×480 WebP/PNG | Yes | Unavailable workshop panel | Requested; ≤150 KiB target |
| Futuristic INFO banner | 05-info.png | 960×480 WebP plus 480×240 responsive source | No; text separate | INFO introductory banner | Requested; ≤200 KiB target |
| Light waves | 00-master.webp / 10-viewers-light.png | Owner SVG or 640×120 WebP/PNG | Yes | Quiet decorative accents | Requested; ≤40 KiB target |

Targets are proposed budgets, not measured output sizes; no approved files exist yet. First screen only requires brand/photo/coins (~330 KiB target, below 1 MiB guideline). Others lazy-loaded when supplied. Must verify actual perspective, transparency, clipping, sizes and light/dark behavior against private reference before readiness.

Technical seam (read-only inspection): miniapp/backend/web.py asset handler has explicit filename map (lines near 824), currently scripts/style plus the existing darkflow-banner.png asset. CSP allows img-src 'self' blob: and style-src 'self'. New local artwork requires separately owner-approved minimal explicit filename entries with image MIME types; no CSP relaxation/CDN needed. A1 made no backend changes. Once owner-approved cutouts are available, ROOT can coordinate asset allowlist and revision within authorized scope.
