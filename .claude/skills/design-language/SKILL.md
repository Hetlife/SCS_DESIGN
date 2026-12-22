---
name: design-language
description: The company's look and writing rules for every document, covering colours, font, layout, wording and number formats. Use whenever making or restyling a PDF, Word file, Excel sheet, slide deck or drawing sheet for the company.
---

# Design language

Taken from the company's own presentation deck: white page, black type, one orange-red accent, bold capitals,
numbered squares and thin rules. Bills and company documents get this look from the scripts. Follow
these rules by hand for anything else, such as slides.

## Look

| Part | Rule |
|---|---|
| Page | White, with generous empty space. No coloured panels, gradients, shadows or borders around the page |
| Colour | Black `#111111`, accent `#E03E1A`, grey `#585858` for small print, light rule `#D7D7D7`. No other colours outside the logo and drawings |
| Accent | Only for numbered squares, the right-hand rule, the total line and a warning. If everything is orange, nothing stands out |
| Font | Inter, Regular and Bold only. No italics or underlines |
| Title | Bold capitals, left-aligned, at the top |
| Sections | Bold capitals next to a white number in an accent square |
| Two columns | Left heading on a black rule, right heading on an accent rule |
| Tables | Black rule under the headings, thin grey rule between rows, no filled cells or vertical lines. Numbers on the right |
| Steps | 1 → 2 → 3, in the order they happen |
| Logo | Top left, original colours, never stretched. Keep clear space around it |
| Drawings and photos | Large, on white, with a one-line caption |

## Words and numbers

- Short sentences and plain words. The reader should find the point in the first two lines.
- Say who does what by when. "Contractor to submit samples by 05-01-2027", not "samples to be submitted soon".
- Money: `₹1,50,000.00`, and in words on bills, orders and receipts. Say whether GST is included.
- Dates: `DD-MM-YYYY`. Sizes: feet and inches or millimetres, one system in each document.
- One name for one thing all through the document: "Client", "Contractor", "Site".
- No claim of approval, certificate, test or completion without the paper that proves it.

## Rules for every document

- It has a title, date, number, the other party's name and address, and the project.
- Number format: `TYPE/YY-YY/NNN`, such as `WO/26-27/004`. Numbers are never reused.
- A changed document gets a new revision (`R1`, `R2`) and says what changed. Old ones are kept.
- Private figures such as our cost, margin or another client's details never go in a client document.
- The owner approves before it is sent.

## Changing the look

Colours, text size and margins are in `tokens.json`; the shared blocks are in `scripts/house.py`. One change there
updates bills, company documents and Excel files. A second brand should get its own copy of this skill.
