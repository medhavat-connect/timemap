# Design System Specification: Timemap (Apple-Inspired Neumorphism)

## 1. Visual Philosophy
Timemap combines clean Apple-inspired spatial hierarchy with **Soft UI (Neumorphism)**—using a cohesive light neutral canvas paired with dual light/dark directional shadows so cards, inputs, and buttons appear subtly extruded from or pressed into the surface.

## 2. Color Palette & The 60-30-10 Rule
| Token Name | Hex Code | Role | Usage Proportion |
| :--- | :--- | :--- | :--- |
| `--color-neutral-light` | `#F4F6FA` | **Light Neutral (Ice White)** — Main app canvas, cards, extruded surfaces | **60%** |
| `--color-primary` | `#1B3863` | **Primary (Deep Navy Blue)** — Active sidebar pills, primary structural headers, primary buttons | **30%** (Combined with Dark Neutral) |
| `--color-neutral-dark` | `#0B132B` | **Dark Neutral (Midnight Black)** — Primary typography, headings, high-contrast data | **30%** (Combined with Primary) |
| `--color-supporting` | `#4A3AFF` | **Supporting (Digital Indigo)** — Secondary badges, chart highlights, subtle gradients | Used sparingly within 30%/10% accents |
| `--color-accent` | `#00D2FF` | **Accent / CTA (Electric Cyan)** — Active state toggles, progress bar fills, key conversion metrics, focus rings | **10%** |

### Semantic Status Tokens (Accessible Contrast on `#F4F6FA`)
- **Approved / Success:** Background `#DCFCE7`, Text `#166534`
- **Pending / Warning:** Background `#FEF3C7`, Text `#92400E`
- **Rejected / Error:** Background `#FEE2E2`, Text `#991B1B`

## 3. Typography
- **Font Family:** `-apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Inter", sans-serif`
- **Scale & Hierarchy:**
  - Page Title (`H1`): `24px` / `700` Bold / `#0B132B` / Tracking `-0.02em`
  - Section Header (`H2`): `18px` / `600` SemiBold / `#0B132B`
  - Card KPI Metric: `28px` / `700` Bold / `#0B132B` (Tabular numerals `font-variant-numeric: tabular-nums`)
  - Body & Table Cells: `14px` / `400–500` / `#0B132B`
  - Muted Labels & Breadcrumbs: `12px` / `500` / `rgba(11, 19, 43, 0.60)`

## 4. Neumorphic Elevation & Shadow Tokens
Light source originates from **Top-Left (-X, -Y)** at 145 degrees on `#F4F6FA` canvas:
- **Raised Card (`neu-card`):**
  ```css
  background: #F4F6FA;
  border-radius: 16px;
  border: 1px solid rgba(255, 255, 255, 0.8);
  box-shadow: -6px -6px 14px #FFFFFF, 6px 6px 16px rgba(27, 56, 99, 0.10);
  ```
- **Extruded Button (`neu-btn`):**
  ```css
  background: #F4F6FA;
  border-radius: 12px;
  box-shadow: -4px -4px 10px #FFFFFF, 4px 4px 10px rgba(27, 56, 99, 0.12);
  transition: all 0.18s ease;
  ```
- **Primary Brand Button (`neu-btn-primary`):**
  ```css
  background: linear-gradient(135deg, #1B3863 0%, #274C82 100%);
  color: #FFFFFF;
  border-radius: 12px;
  box-shadow: -3px -3px 8px rgba(255, 255, 255, 0.7), 4px 4px 12px rgba(27, 56, 99, 0.28);
  ```
- **Pressed / Inset Input & Active Toggle (`neu-inset`):**
  ```css
  background: #EEF1F7;
  border-radius: 10px;
  box-shadow: inset 3px 3px 6px rgba(27, 56, 99, 0.12), inset -3px -3px 6px #FFFFFF;
  ```

## 5. Layout Structure & Accessibility Guardrails
- **Sidebar Navigation:** Fixed left rail (`240px` desktop, collapsible drawer mobile) on `#F4F6FA` with subtle right divider; active item highlighted with `#1B3863` pill and `#00D2FF` left indicator dot.
- **Top Header Bar:** Breadcrumb path (`Timemap > Dashboard`), global search (`neu-inset`), notification bell, and user profile avatar.
- **Accessibility Override:** To prevent low-contrast pitfalls common in Neumorphism, all interactive inputs and status pills include a crisp `1px` hairline border (`rgba(27, 56, 99, 0.12)`) and `#00D2FF` focus outlines (`2px solid #00D2FF`).
