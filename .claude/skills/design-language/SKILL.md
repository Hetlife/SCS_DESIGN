---
name: design-language
description: The company standard for A4 documents and slides, covering colours, font, layout, wording, numbering and file names. Use whenever making or restyling a PDF, Word file, Excel sheet, slide deck or drawing sheet for the company, or when changing the standard itself.
---

# Design language

The one standard for everything we send, taken from the company's letterhead, invoice format and project
presentations. The scripts apply it to bills, documents, slides and Excel files. Follow it by hand for anything else.

## Look

| Part | Rule |
|---|---|
| Page | White, with generous empty space. No coloured panels, gradients, shadows or page borders |
| Colour | Black type, one brick-red accent, grey for small print. No other colours outside the logo, drawings and photos |
| Accent | Only for numbered squares, the right-hand rule, the total line, marks on a photo and warnings |
| Font | Helvetica, Regular and Bold only. No italics or underlines |
| Headings | Bold capitals, on the left |
| Tables | Black rule under the headings, thin grey rule between rows, no filled cells or vertical lines. Numbers on the right |
| Logo | Original colours, never stretched or redrawn, with clear space around it |

## A4 documents

| Part | Rule |
|---|---|
| Size | A4 upright. Drawings may use A3 |
| First page | Letterhead strip across the top, then company name, address, GSTIN and date |
| Later pages | No strip, so the text starts at the top |
| Title | Large bold capitals, with the document number under it |
| Parties | Two columns: the other party on a black rule, details on a red rule |
| Sections | White number in a red square, then the heading |
| End | Signature blocks with the company stamp. The owner signs |
| Footer | Document name, page number, company number and address |

## Slides

| Part | Rule |
|---|---|
| Size | Widescreen 16:9, always the same size |
| Cover | White, with the logo, a black vertical line and the project name in bold with one line under it |
| Footer | Slide number and label such as "Option 1" on the left, logo and project name on the right. The project name is set once for the whole deck, so another client's name is not left behind |
| Title | Bold capitals, top left, one line. It says what the slide shows |
| Photos and renders | Large, edges lined up, equal gaps, short caption below. Cropped to fit, never stretched |
| Drawings | Shown whole, never cropped, with north and scale when they matter |
| Views | One render, with a small key plan showing where the view is taken from |
| Text | One idea on a slide, six short points at most. Extra text goes on another slide |
| Reference images | Labelled "Reference", with the source, so nobody takes them for our own work |

Order for a client presentation: cover, site, plan, idea and references, materials, views, options compared, cost or
scope, decisions and next steps. Leave out what does not apply.

## Words and numbers

- Short sentences and plain words. The reader should find the point in the first two lines.
- Say who does what by when. "Contractor to submit samples by 05-01-2027", not "samples to be submitted soon".
- Money: `₹1,50,000.00`, and in words on bills, orders and receipts. Say whether GST is included.
- Dates: `DD-MM-YYYY`. Sizes: feet and inches or millimetres, one system in each document.
- One name for one thing all through the document: "Client", "Contractor", "Site".
- No claim of approval, certificate, test or completion without the paper that proves it.

## Numbers and file names

- A document has a title, date, number, the other party's name and address, and the project.
- Document number: `TYPE/YY-YY/NNN`, such as `WO/26-27/004`. Numbers are never reused.
- File name: `YYYY-MM-DD_PROJECT_TYPE_R0`, such as `2027-01-05_LAKE-HOUSE_CONCEPT_R1`.
- A changed document gets a new revision (`R1`, `R2`) and says what changed. Old ones are kept.
- Private figures such as our cost, margin or another client's details never go in a client document.
- It passes the gate in `gate/README.md` before it is sent.

## Changing the standard

- Change colours, sizes and margins in `tokens.json`. Change the rules in this file.
- Raise `version` and `updated` in `tokens.json`: 1.1 for a small change, 2.0 for a new look.
- Run the tests, then rebuild the standard as a PDF for the team with `scripts/build_standard.py`.
- Helvetica is a licensed font, so its files never go in this repo. PDFs carry a free copy of its design, TeX Gyre Heros,
  and take ₹ from Inter. Slides and Excel files ask for Helvetica; Windows shows Arial instead.
- New documents follow at once. Documents already sent stay as they are.
- A second brand gets its own copy of this skill.
