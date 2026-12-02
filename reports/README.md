# Business reports

The documents the sales team actually reads, built from the Snowflake marts and the model results. All data is simulated.

| Report | For | What it covers |
| --- | --- | --- |
| [Weekly review](weekly_review_2026-11-29.md) | Sales managers, Monday morning | Last week's orders against target, by province; the top and bottom five account managers for the month so far; three actions |
| [Monthly review pack](monthly_review_2026-11.pdf) ([PowerPoint](monthly_review_2026-11.pptx)) | Sales leadership meeting | Four slides: headline KPIs, the hierarchy view, the Fibre Upgrade campaign result, and the risks for next month |
| [Campaign update email](campaign_update_email.md) | Senior management | What the Fibre Upgrade campaign achieved, what it cost, and what to do next |
| [Ad-hoc request log](../adhoc/request_log.md) | Anyone who asked a question | Fourteen questions from sales and finance, each with its answer and the SQL behind it |

## Rebuilding

The weekly review and the monthly pack are produced by a script, so every figure in them comes from the data:

```bash
python -m scripts.build_reports                  # both
python -m scripts.build_reports --only weekly
python -m scripts.build_reports --only monthly
```

The pack's charts are native PowerPoint charts, so their numbers can be edited in PowerPoint. When LibreOffice is installed, the script also saves a PDF copy for reading on GitHub. The email and the request log are written by hand from the same figures.

Monthly targets are spread evenly over the days of the month, so a week's target is 7/30 of November's.
