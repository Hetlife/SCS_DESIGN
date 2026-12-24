---
name: social-media
description: Plan and prepare the company's social media, such as a launch, a monthly content calendar, reel scripts, captions, shot lists for a shoot, replies to comments, and a review of results. Use for Instagram, Facebook, LinkedIn or YouTube work, or when the media team needs something to shoot, edit or post.
---

# Social media

One JSON file holds the plan. The script turns it into an Excel file the media team works from, works out the due
dates, and lists what stops each post from going out.

## Make a calendar

1. Ask in one message for what is missing: launch or start date, accounts, language, who does which job, how many posts
   the team can manage in a week, and what work can be shown.
2. Choose real subjects first. A good month mixes the kinds in the table below.
3. Write the JSON like `examples/calendar.json`. Keep it in the private project folder, never in this repo.
4. Build it:
   ```
   python .claude/skills/social-media/scripts/build_calendar.py calendar.json out.xlsx [--as-of YYYY-MM-DD]
   ```
5. Fix what it lists as blocked, or tell the owner who has to clear it. Do not clear a permission yourself.
6. The calendar passes `approval-gate`. The owner then sees each finished reel or picture before it is posted, because
   a yes to the script is not a yes to the edit.

| Kind | Shows | Example |
|---|---|---|
| Work | A project, with permission | Three facade options for one house |
| Process | How drawings become a building | Marking a wall on site |
| Advice | One thing a client can use | What to check in a BOQ |
| People | Who does the work | The site engineer's morning |

## Write a post

- **Hook:** the first two seconds say what the viewer will learn or see. No logo opening.
- **Shots:** number them. Say what is in the frame, how long, and whether it is upright.
- **Words:** spoken lines short enough to say in one breath. Put the same words on screen for people without sound.
- **Caption:** the point first, then one detail, then one question or next step. Hashtags within the limit in
  `config.json`, naming the place and the subject.
- **Alt text:** one sentence on what the picture shows.
- Copy nothing from another account. Use music the platform clears for business accounts.

## What a post must declare

| Field | When | The script then wants |
|---|---|---|
| `project` | A client's site, drawing, render or home appears | `permission`: where the client's written yes is kept |
| `people` | A face or voice can be recognised | `people_consent`: where their yes is kept |
| `image` | Always: `photo`, `render`, `ai` or `reference` | The caption says render, AI or the source's name |
| `paid` | Money, a gift or a barter was given or taken | One of the allowed labels in the caption |
| `property` | A plot, flat, shop or scheme is promoted | `rera`: the project's registration number |
| `boost` | Money will be spent to show the post | `boost_cleared`: who cleared it |

Read `references/posting-rules.md` before a launch, a paid promotion, a property post or a post naming an architect.
Recheck it if `checked` in `config.json` is over three months old.

## Shoot day

Group posts by place, so one visit gives several posts. The Shoots sheet lists the shots for each visit. Get site
permission first, wear safety gear, and keep house numbers, vehicle plates, documents, screens and children out of frame.
Never film unsafe work to make a better shot. Keep the original files in the private folder, one folder for each shoot.

## Comments and messages

Draft the reply; the team sends it. Answer the question first. Never give a price, a date, structural advice or anything
about another client in public. Ask for the city, type of space and time frame, then pass a real enquiry to the owner the
same day. A complaint goes to the owner before anyone replies.

## Monthly review

The team fills the Numbers sheet from the app seven days after each post. Compare like with like: reels with reels. Say
which subjects brought sends, saves and real enquiries, repeat two of them, and stop one thing. A few posts are not
proof, so say so. Never estimate a missing number.
