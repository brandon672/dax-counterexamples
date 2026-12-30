"""First-screen examples shared by the two command-line entry points."""

QUICK_START = """Check a measure on Windows with Power BI Desktop
  python lab.py probe --task 03 --formula examples/empty-paid-set.dax

Open the local workbench
  python lab.py studio

Replay the paper experiments offline
  python lab.py replay"""

PROBE_HELP = QUICK_START + """

Use your own tables
  python lab.py probe --from-model report.pbit --list-measures
  python lab.py probe --from-model model.bim --model-report graph.json
  python lab.py probe --from-model model.bim --audit-model audit.zip --rules rules.json
  python lab.py probe --replay-model audit.zip
  python lab.py probe --from-model model.bim --extract-measure "Sales" --measure-out measure.dax
  python lab.py probe --init-schema model.json --from-model report.pbit
  python lab.py probe --init-schema model.json
  python lab.py probe --init-schema shop.json --from-csv Sales=sales.csv
  python lab.py probe --schema model.json --formula measure.dax

  Save one Name = expression or a bare expression in a UTF-8 file.
  Custom probes target recognized filters. Use --generator baseline
  to compare the original inputs, then check which rows actually matched.
  In the model, use additive_partition@entity to sum across sites only.
  Add "query_axioms": ["grouping_invariance"] to compare slicers with
  native grouped cells when your measure should be independent of grouping.
  Use --out run.zip and --html run.html to replace local exports on reruns.
  See 'probe search --help' for budgets and 'probe init --help' for templates.

Replay a saved check without Power BI
  python lab.py probe --replay-custom examples/custom-schema/sample.zip --html runs/support.html

Research archives
  replay / verify    Rebuild the lab or check the sealed study
  search / priors    Compare search policies or inspect static risks
  pool / axioms      Inspect the case pool or validate law contracts
  seal / capture     Record a new study or reproduce the historical pilot"""
