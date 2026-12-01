# F-040 New claim section on the start page

Branch `feature/app-updates`. Rollback point `aeb1f6c`.

The start page puts **Start a new claim** in its own section above **Review
a sample claim**. The **Sample case** dropdown is visible in the sample section. Both entry
points use the existing intake handlers.

After removing the expander, nine focused tests passed and Chromium opened
DEV-012 directly from the visible dropdown.

Nine focused tests passed. Chromium verified the section order at desktop and
mobile widths, sample selection, blank intake, and keyboard focus after
**Start over**.
