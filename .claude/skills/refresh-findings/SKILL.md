---
name: refresh-findings
description: Regenerate every analysis output (EDA, weight sensitivity, Q1-Q7 query results, ask-twice) after the gold tables change, and update CONCLUSIONS.md only with numbers those outputs print. Use after a gold rerun or a rules/weights change.
---

# Refresh findings

1. **Rebuild gold.** Run `./run.sh spark/gold.py` locally, or run `uwi-batch` in the cloud with the
   cloud-pipeline-run skill.
2. **Regenerate the outputs, in order.**
   ```bash
   ./run.sh eda/eda.py
   ./run.sh eda/sensitivity.py
   ./run.sh queries/run_sql.py
   ./run.sh mongo/load.py --nta-only     # refresh the nta collection only
   ./run.sh queries/run_mql.py
   ./run.sh mongo/ask_twice.py
   ```
   The last two need this machine's IP on the Atlas access list.
3. **Diff before editing prose.** Compare the new `eda/eda_results.md`, `eda/sensitivity.md` and
   `queries/RESULTS_*.md` with the previous versions, and list which headline numbers moved.
4. **Update `CONCLUSIONS.md`.**
   - Only numbers that appear in those files. Keep each claim linked to its source query.
   - If a tier, a top-10 member or a conclusion changes, tell the user explicitly rather than silently rewording.
5. **Update the slides.** `slides/build_deck.py` reads live numbers and asserts them. Rebuild the deck and check
   that its assertions still pass.
