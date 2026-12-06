# FinAI interface design

Rules the app follows, drawn from the design skills supplied for this project (unslop, Emil Kowalski's animation and native-feel skills, Jakub Krehel's better-* skills). Tokens live in `web/src/styles.css` (`@theme`). FinAI is a desktop web app: see ADR 0005.

## Direction

- **Product**: shows Pakistani students and families where their rupees went and what is coming, from SMS, statements and voice.
- **Character**: calm, exact, a little warm.
- **World**: the khata, the ruled ledger notebook of a Pakistani shop. Warm paper, dark ink.
- **Moments**: the Overview dashboard (month figures, spending pace against last month, where it went); the import check screen that turns pasted SMS into ledger rows.
- **Signature**: a thin red margin rule on every list of money movements, like a khata page. Used only there.

## Rules

- Warm neutral ramp for every surface; one accent, ledger green, used for the primary action, the selection and money coming in. Spending is shown in ink, not red: spending is not an error.
- Two weights (400, 500) of Geist; Geist Mono for every amount, date and figure, so columns line up.
- Desktop layout: 248px sidebar on the warm desk colour, main panel as a raised page with 32px edges. Wide dashboards on a 3-column grid, tables for lists, hover states on every row, keyboard first (Ctrl+K palette, Enter opens a row, Esc closes). Spacing on a 4px grid.
- No emoji, gradients, glows, uppercase tracked labels or sparkles. Copy is plain and specific: "Spent so far", "12% more than November", never "Welcome back!".
- Changes always name what they compare against.
- Charts: one series means one hue and no legend; values are text in text colours; bars share a baseline; the smallest categories fold into "N more categories".
- Motion (Emil's rules): one easing family, `--ease-out` cubic-bezier(0.23,1,0.32,1), and `--ease-drawer` for the side sheet. Press is a 0.98 scale. Popovers grow 160ms from scale 0.96 at their trigger; dialogs 200ms; the side sheet 320ms. Pages cross-fade 160ms, opacity only. KPI cards rise in a 60ms stagger on the first load only, numbers roll with NumberFlow. Things used many times a day never animate: the command palette, tab switches, table filtering. Everything respects `prefers-reduced-motion`.
- Controls at least 32 tall (36 for primary), visible focus rings, every control has a label. Base UI gives the dialogs, selects and popovers their keyboard and screen-reader behaviour.
- Dark mode is a later step: it gets its own validated ramp, not an automatic flip.
