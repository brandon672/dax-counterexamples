# Releases

[v1.7.0 — DAX Counterexample Lab, English edition](https://github.com/brandon672/dax-counterexamples/releases/tag/v1.7.0) includes the benchmark, date-axis, six-cell and closing balance papers. To cite a result, use the release tag or the original study's freeze commit. A checkout of `main` also contains changes made after earlier tags.

[v1.6.0](https://github.com/brandon672/dax-counterexamples/releases/tag/v1.6.0) contains the frozen four-ledger date-axis study at `883b1f9`. Its original release notes and attachment are in Chinese.

## Updating the demo

Run `python studies/matrix-context/frozen/showcase.py --check`. Push the verified HTML to the default branch, then run **Publish the Huai Street case** in GitHub Actions. The workflow publishes the checked standalone HTML at the site root. [Pages workflow](../../.github/workflows/pages.yml) · [Live case](https://brandon672.github.io/dax-counterexamples/)
