# FinAI interface design

Rules the app follows, drawn from the design skills supplied for this project (unslop, Emil Kowalski's animation and native-feel skills, Jakub Krehel's better-* skills). Tokens live in `app/src/ui/theme.ts`.

## Direction

- **Product**: shows Pakistani students and families where their rupees went and what is coming, from SMS, statements and voice.
- **Character**: calm, exact, a little warm.
- **World**: the khata, the ruled ledger notebook of a Pakistani shop. Warm paper, dark ink.
- **Moments**: the month's spending figure with its category bars on Home; the import check screen that turns pasted SMS into ledger rows.
- **Signature**: a thin red margin rule on every list of money movements, like a khata page. Used only there.

## Rules

- Warm neutral ramp for every surface; one accent, ledger green, used for the primary action, the selection and money coming in. Spending is shown in ink, not red: spending is not an error.
- Two weights (400, 500) of DM Sans; IBM Plex Mono with tabular figures for every amount, so columns line up.
- Spacing on a 4px grid; cards 20 padding, page edges 20, groups 24 apart.
- No emoji, gradients, glows, uppercase tracked labels or sparkles. Copy is plain and specific: "Spent so far", "12% more than November", never "Welcome back!".
- Changes always name what they compare against.
- Charts: one series means one hue and no legend; values are text in text colours; bars share a baseline; the smallest categories fold into "N more categories".
- Motion: tab switches never animate. Press feedback is a 0.98 scale and a surface step, under 150ms. Sheets and screens use the platform's native transitions. Reanimated is installed for gesture work later; anything animated ships with reduced-motion handling.
- Touch targets at least 44 tall; every control has an accessibility role and label.
- Dark mode is a later step: it gets its own validated ramp, not an automatic flip.
