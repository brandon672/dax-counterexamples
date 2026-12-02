# Independent ledger pilot

Can a zero replacement that helped on the project's transactions also help on ledgers written by independent report users? Each participant writes two ledgers and records their expected values before seeing either result. Each task uses one archived Qwen draft and one archived Phi draft. The candidate formulas and three treatments were fixed before collection. The v1.5 archive contains **zero external participants and zero external ledgers**. [Frozen cohort](cohort.json) · [Original protocol in Chinese](PROTOCOL.md)

**Writing a ledger for the pilot?** Start with the participant guide or the blank worksheet. The rest of this page discusses the public demonstration and is for organizers and readers of the results. [Participant guide](AUTHOR.md) · [English worksheet](worksheet.txt)

## Results from the two internal calibration ledgers

The project used two synthetic ledgers to check the scoring pipeline. Their seven filters included four eligible for scoring. Of the other three, one hand calculation disagreed with both references, one marked the information insufficient and one was unanswered. Each of the four eligible filters was paired with two drafts, giving eight paired formula-cell observations.

| Treatment | Correct formula-cell results | Wrong to right | Right to wrong |
| --- | ---: | ---: | ---: |
| Original formula | 4/8 | — | — |
| Always replace BLANK with 0 | 4/8 | 2 | 2 |
| Apply the frozen rule | 5/8 | 1 | 0 |

The 4/8 score hides two fixes and two new errors under unconditional replacement. One project-generated source supplied both ledgers. The pilot has no estimate of the effect on independent authors. [English worked examples](../../examples/ledgers/README.md#two-recorded-examples) · [Cell-by-cell calibration report](calibration.html) · [Native results and expected values](internal-check.json)

From the repository root, run the two commands below to reproduce the calibration and then replay the resulting archive. Python 3.11 or newer is sufficient. Use a fresh output directory for each command. For a fresh native calibration, add `--live` to the first command on 64-bit Windows with Power BI Desktop and Windows PowerShell 5.1. The formulas are already archived.

```console
python lab.py pilot calibrate --out runs/pilot-calibration
python lab.py pilot replay runs/pilot-calibration --out runs/pilot-replay
```

## Receive independent submissions

1. Record the time and time zone of the first actual invitation, the end of the 14-day collection window and invitation order. Invite two or three independent report users, admitting at most three in registered order. Close early if all three submit both ledgers. Record what arrived by the deadline.
2. Give each participant the guide and two blank templates or the worksheet. If someone transcribes the worksheet, ask the participant to verify both locked versions before either result is revealed. Record research consent, permission for a public ledger and approval of the specific material proposed for display separately. [Blank receipts template](../../examples/ledgers/template-05.json) · [Blank margin template](../../examples/ledgers/template-07.json)
3. Initialize a private workspace outside the repository. Import files only after explicit consent for research use. Substitute the paths to the two locked files actually received. Keep the original UTF-8 header, column order and two-digit task IDs in `INTAKE.csv`. The collector accepts English answers for the fields below.

```console
python lab.py pilot init --out ../pilot-private
python lab.py pilot receive ../pilot-incoming/A01-05.json --workspace ../pilot-private
python lab.py pilot receive ../pilot-incoming/A01-07.json --workspace ../pilot-private
```

| Columns in the supplied register, in order | What to enter |
| --- | --- |
| 1–3 · Participant, task, first receipt time | Use the same private code for both tasks. Use `05` or `07` and the actual ISO timestamp with UTC offset. |
| 4–5 · Root digest, frozen digest | Copy the first revision's digest and the digest chosen for primary scoring from `receive`. |
| 6 · Source | `external`, `project`, `tool` or `unspecified`. |
| 7–9 · Independent, saw examples, confirmed both before reveal | Enter `yes`, `no` or `unknown` separately. A participant who had never seen examples has `no` in column 8. |
| 10 · Entry mode | Use `direct` for self-entry or `confirmed_transcription` for transcription checked by the author. Record any other situation as it occurred. |
| 11–13 · Research consent, raw-ledger permission, final display approval | Record each decision separately. An empty field means unknown. Scoring skips files without positive research consent. |
| 14–15 · Organizer's note, later digests | Leave blank for a routine submission. Record deviations under the protocol and list subsequent revision digests, separated by spaces or commas. See the original protocol and intake parser for classification directives. |

The register retains its original Chinese column names for compatibility with the frozen intake format. Use `--version DIGEST` with `receive` to pin an earlier revision in a submitted chain. Copy that digest into the original receipt row. If a later revision arrives, add its digest to the same row and keep the frozen receipt time and version. [Register header](INTAKE.csv) · [Collector and accepted values](../../src/pilot_intake.py)

## Score and audit

The main group requires both tasks from one external author, independently written without prior exposure, confirmed before reveal, with verifiable entry mode and research consent. Consented incomplete pairs or uncertain exposure can enter the supplementary group. Project and tool examples count as internal controls. Repeated submissions stay traceable to their original chain. Selection uses the first receipt by author and task, with register order breaking time ties.

```console
python lab.py pilot run ../pilot-private --out ../pilot-results
python lab.py pilot replay ../pilot-results --out ../pilot-rechecked
```

A number or an explicit BLANK is eligible only if the Python and native DAX references both agree with the author's expectation. Repeated selections of the same month and store are counted once. Conflicting expectations for a repeated selection go to review. A formula execution error fails an eligible cell. A rate with no eligible denominator is undefined.

The output includes the offline `report.html`, cell results in `evaluation.json`, a digest manifest, the consented intake files and engine recordings. Keep real submissions and their archives private. Locked histories may contain earlier names, transactions and written explanations. Confirm any proposed public excerpt with its author.
