# Running company work through LucyOS

LucyOS owns the queue, the retries and the approvals. This repo makes and checks the files. `scs_design/lucy.py` joins
the two using LucyOS commands that already exist (`plan apply`, `approval-add`, `task-done`, `why`), so LucyOS needs no
change. Tested against LucyOS commit `bc5d923`, on a throwaway copy of its state.

```
job folder ──submit──> 1 make the file      LucyOS runs it, no AI used
                       2 AI check           waits for a strong AI that did not make the file
                       3 owner's yes        LucyOS approval card: reply APPROVE A-101 or DENY A-101
                       4 release            LucyOS moves the file to 3-approved. Nothing is sent
```

The tasks and the approval show in LucyOS under the project `scs-<project>`.

## What runs today

| `kind` | Makes | Still to come |
|---|---|---|
| `schedule` | Excel project plan | Weekly repeat from site progress |
| `boq` | Excel BOQ | |

Bills, documents, slides and GST papers are not connected. Unattended, their builders may only make SAMPLE files, which
the gate stops. Each needs its own reviewed step here, such as invoice numbers that can never be used twice.

## A job

Keep jobs in a private folder outside git, on the computer that runs LucyOS:

```
PRIVATE/jobs/site-a-plan/job.json     what to make
PRIVATE/jobs/site-a-plan/input.json   the skill's normal input, as in its examples/ folder
PRIVATE/outbox/                       made by the job; the folders are explained in gate/README.md
```

```json
{"job": "site-a-plan", "kind": "schedule", "project": "site-a", "date": "2027-01-04", "revision": 0, "maker": "claude"}
```

`job` and `project` show on the owner's phone, so use codes and not client names. Optional fields: `as_of`, and for the
gate `gst_basis`, `claims` (`{"word": "proof"}`) and `sources`
(`[{"kind": "quote", "from": "Rate list, 03-01-2027", "amounts": ["7000"]}]`). A BOQ needs a source for every rate.

```sh
python3 -m scs_design.lucy check    PRIVATE/jobs/site-a-plan                      # trial, queues nothing
python3 -m scs_design.lucy submit   PRIVATE/jobs/site-a-plan --aion LUCYOS/aion
python3 -m scs_design.lucy reviewed PRIVATE/jobs/site-a-plan --aion LUCYOS/aion --by chatgpt
```

`submit` runs the trial first, so a job with a missing source never reaches the queue. Before `reviewed`, the checking AI
answers the questions in the gate record (gate/README.md, step 4). Set `AION_HOME` as LucyOS itself has it. Use a Python
that has `requirements.txt` installed; the queued steps use that same Python.

## What keeps it safe

- The inputs are fingerprinted when queued. A later change stops the build; raise `revision` and submit again.
- The approval names the file and its fingerprint. A changed file, or a yes for another file, is refused.
- Running a step twice makes no second file, task or approval card.
- Release only records the decision LucyOS holds. It cannot approve, send, file or pay.

## Limits

- The builder has a time limit and gets no passwords from the environment, but it is not in a sandbox and its network is
  not blocked. Add that before running code or inputs from outside the firm.
- LucyOS decides who may approve. Anyone who can use its command line on that computer can.
- After a "no", correct the job, raise `revision` and submit it again.
