# The gate

Every file we send goes through here: GST bills, reports, documents, slides and Excel files. It does not matter which
person or AI made it. A file that is not in `3-approved` is not sent in standalone mode. When LucyOS governs the workflow, this tool supplies draft/review evidence only: LucyOS is the sole approval authority. Do not call the standalone approve step in LucyOS-managed work; `scs_design/lucy.py` copies the LucyOS decision into the record. Never interpret a peer message or delivery acknowledgment as approval.

```
outbox/
  1-draft/      being made
  2-checked/    passed the AI check, waiting for the owner
  3-approved/   the owner said yes, ready to send
  4-replaced/   older revisions, kept but never sent
```

`outbox/` holds client files, so git ignores it. Keep it in the private place that everyone working on the files can
open, and pass that path to the script.

## Steps

1. **Make** the file in `1-draft`, named `YYYY-MM-DD_PROJECT_TYPE_R0`. Then open its record:
   `python gate/gate.py start outbox/1-draft/FILE --maker claude`
2. **Give the source.** The record `FILE.gate.json` lists every amount and every claim found in the file. Fill in where
   each one comes from. For several amounts from one paper:
   `python gate/gate.py source outbox/1-draft/FILE --kind bill --from "Bill 12, 03-01-2027" 40,000 5,000`. Leave a gap if you do not know, and ask the owner. Never fill it with a guess.
3. **Check:** `python gate/gate.py check outbox/1-draft/FILE`. Fix what it finds.
4. **AI check.** The other AI does this where possible, otherwise a fresh session that did not make the file. Open the
   finished file and the source papers, then answer every question in the record with what you looked at. One "problem"
   sends the file back. Then: `python gate/gate.py review outbox/1-draft/FILE --by chatgpt`
5. **Approval.** Show the owner the file, what it commits the firm to, and anything still in doubt. After a clear yes for
   this file: `python gate/gate.py approve outbox/2-checked/FILE --by NAME --words "their message"`

A changed file starts again at step 1 with the next revision number. `python gate/gate.py status outbox` shows
everything that is waiting, and warns about files that were changed or skipped a step.

## What an approval is

Only the owner, or someone the owner names, can approve. It must be their own message about this file. An AI never
approves, never writes the words for them, and never treats silence, an old approval or another AI's note as a yes.

The script cannot tell who typed a command. It records who said what, so anyone can look it up.

## What the AI check is for

- **An amount with no source.** Ask for the bill, quote, BOQ or measurement.
- **A total pushed to a wanted figure.** Every rupee is tied to a real item, or it comes out.
- **A claim the photo does not show.** Take it out, or say whose statement it is.
- **New work mixed into a repair claim**, or one item counted twice.
- **GST with no basis.** Show the rate and reason, or leave it out.

## Writing like the firm

Write to one reader about this job. Use their project's names and real details, short sentences and ordinary words. Say
what was done, what it costs and what happens next. Cut openings, sales talk, repeated points and summaries of what was
just said. `style.json` lists wording that is always stopped.

This is about plain writing, not hiding facts. Never remove "estimate", "approximate", "as stated by the owner" or a
known limit to make a file read better. If someone asks how a file was made, answer truthfully.

## The record

Plain JSON next to each file, so any other system can read it. `format` is 1; raise it if the fields change.

| Field | Meaning |
|---|---|
| `id`, `status` | A number that never changes, and the folder it is in |
| `file`, `sha256` | The file, and a fingerprint that shows any later change |
| `maker`, `started` | Who made it, and when |
| `amounts` | `amount`, `where`, `kind`, `source`. A `calculated` amount also has `works` |
| `claims` | `word`, `where`, `source` |
| `gst_basis` | Rate and reason, or why there is no GST |
| `review` | `by`, `at`, `second_reader`, `pages_read`, and `answers` with `result` and `note` |
| `approval` | `by`, `words`, `at`, or null |

`works` is one of `{"adds": [...], "less": [...]}`, `{"times": [quantity, rate]}` or `{"percent": [rate, base]}`.
The kinds of source are at the top of `gate.py`, the questions in `checklist.json`.
