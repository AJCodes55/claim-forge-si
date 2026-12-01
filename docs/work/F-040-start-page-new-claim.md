# F-040 New claim section on the start page

Branch `feature/app-updates`. Rollback point `aeb1f6c`.

The start page puts **Start a new claim** in its own section above **Review
a sample claim**. The sample section includes **More examples**. Both entry
points use the existing intake handlers.

Nine focused tests passed. Chromium verified the section order at desktop and
mobile widths, sample selection, blank intake, and keyboard focus after
**Start over**.
