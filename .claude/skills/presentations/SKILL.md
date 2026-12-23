---
name: presentations
description: Make client presentations and other slide decks as editable PowerPoint files in the company standard, such as concept, moodboard, render, option, site condition and proposal decks. Use for any PPT, slides, deck or presentation request.
---

# Presentations

1. Ask for or find the project name, who will see the deck, what they must decide, and the pictures. Put the pictures
   in one folder with the deck file.
2. Choose slides in the order given in `design-language`. See the layouts:
   ```
   python .claude/skills/presentations/scripts/build_deck.py --layouts
   ```
3. Write a JSON file like `examples/client_presentation.json`. Picture paths start from that file's folder. An empty
   picture (`""`) leaves a marked space.
4. Build it:
   ```
   python .claude/skills/presentations/scripts/build_deck.py deck.json out.pptx --profile company/profile.json
   ```
5. Look at every slide as an image before giving it to anyone. Check crops, captions and names.
6. Give the person the file and say what is still missing. Before it is shown, it passes `approval-gate`.

The file opens in PowerPoint and Google Slides, and everything can be edited. The font is Helvetica. Macs have
it; Windows shows Arial instead, which has the same letter widths, so the layout stays the same.

- Look at each picture before writing its caption. Describe only what is there.
- Mark pictures that are not our own work with the label "Reference". Never present a render as a finished site.
- Do not bring slides from another client's deck. Rebuild them, so no other name, price or drawing comes along.
- If the script says there is too much text, shorten it or split the slide. Do not reduce the text size.

## Adding a layout

Add one method to `build_deck.py` with the layout's name, a line in `LAYOUTS`, and a slide in the example. The tests
build every layout.
