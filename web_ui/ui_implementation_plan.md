# UI Implementation Plan

This plan outlines the steps to generate the `index.html` and `style.css` files for the Voice Recognition Web UI, based on the provided component specifications.

## 1. Goal
Create a static UI with a "Neo-Brutalism" design style, integrating a 3D recording spinner, a task list, and a hidden dashboard overlay with topographic background.

## 2. File Structure
- `web_ui/index.html`: The main HTML structure.
- `web_ui/style.css`: The global styles and component styles.

## 3. Implementation Details

### 3.1. Global Styles (`style.css`)
- **Variables**: Extract from `base_theme.md`.
  - `--bg-color: #111`
  - `--main-color: #fefefe`
  - `--font-color: #fefefe`
  - `--border-style: 2px solid var(--main-color)`
  - `--shadow-style: 4px 4px var(--main-color)`
- **Reset**: Basic box-sizing and body centering.
- **Neo-Brutalism Class**: Create a utility class (e.g., `.neo-box`) or apply directly to components:
  - Border: 2px solid.
  - Shadow: 4px 4px (no blur).
  - Active/Click: Translate 3px, shadow 0px.

### 3.2. Main Interface (`index.html` & `style.css`)
- **Container**:
  - Class: `.main-interface`
  - Width: `380px`
  - Min-Height: `600px` (or auto)
  - Style: Background color `#111`, Border, Shadow (Neo-Brutalism).
- **Status Bar**:
  - Height: `60px`
  - Border-bottom: 2px solid white.
  - Content: Flex container. Left side holds the **Spinner**.
- **Task List**:
  - Container padding.
  - **Task Items**:
    - Style: Neo-Brutalism box.
    - Layout: Flex row (Checkbox + Text).
    - Interaction: Hover effects, Active click effects.

### 3.3. Components

#### A. Recording Spinner (from `recording_spinner.md`)
- **HTML**: Insert the 6-div structure into the Status Bar.
- **CSS**: Copy animation and 3D transform logic.
- **Adjustment**: Scale down using `transform: scale(0.6)` to fit within the 60px header comfortably.

#### B. Dashboard Background (from `dashboard_background.md`)
- **HTML**:
  - Container: `.dashboard-overlay` (initially `display: none`).
  - SVG: Embed the `<svg>` filter definitions hidden in the DOM.
  - Layers: `.island`, `.islandt` divs inside the overlay.
- **CSS**:
  - Fullscreen positioning (`fixed`).
  - Z-index: Low (background).
  - Filter application: Reference the SVG IDs.

### 3.4. Verification
- Open `web_ui/index.html` in browser.
- Check:
  - Dark theme and hard borders/shadows are present.
  - Spinner is rotating in the top left.
  - Task items react to clicks (movement).
  - Overlay code is present (inspect element to unhide and verify background).

## 4. Execution Steps
1.  Create `web_ui/style.css` with variable definitions, global resets, and component styles (Spinner, Background, Neo-Brutalism classes).
2.  Create `web_ui/index.html` with the structure: SVG filters, Main Interface (Status Bar + Task List), and Hidden Overlay.
