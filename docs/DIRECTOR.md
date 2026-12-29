# The Production Director

You describe a video; Claude Code asks the Director for the route and works through it job by job. You need no commands. This page explains what happens, and what to change if you develop the studio.

```
your words ─► Claude: kind, platform, length, risk … ─► studio plan ─► route, or a question for you
                                                              │
        ┌──────────────── studio next: one job card ◄─────────┘
        ▼                          ▲
   Claude does the job ─► files ───┘   the card is worked out from the files each time
```

The Director is a small program inside `studio`, without a model, a server, an account or an extra agent. The same request on the same computer always gives the same route. It decides **what comes next and what it needs**. Ideas, texts, research, drawing and judging stay with Claude and you. It never marks a judgement as passed: only the checks in [Quality checks](QUALITY.md) and the review files do.

## The plan
`production/plan.json` keeps these apart: intent, category (one or more), platform, format, length, language, style, capabilities, risk, template, engines, required and optional skills, review, dependencies, fallbacks and budget. An educational podcast for TikTok gets the shape of a podcast, the duties of an explainer and the limits of a vertical film.

| Status | Meaning |
| --- | --- |
| `ready` | the project is created |
| `ask` (exit code 3) | something is missing. The plan names the size, the licence, the command that installs it and what a substitute would look like. Nothing was created or installed |
| `impossible` (exit code 2) | the request contradicts itself or cannot be done here; the plan says why |

**Missing tools.** The Director first asks whether the film needs the part at all, then takes an installed substitute. If the substitute changes the film noticeably, for example drawn figures instead of 3D hosts, it asks you. It never downloads anything.

## Risk
| Class | For | Consequence |
| --- | --- | --- |
| creative | fiction, opinion, claims you make about your own product | no extra stages; the concept is part of the brief |
| factual | states facts that can be wrong | claims with sources and scene specifications before the animation; an independent review is recommended |
| technical | mechanisms, science, health, safety, money, law | the same, and the Director asks you whether somebody else should check claims and specifications before anything is animated |

The words of the request, the kind of film and the template can raise the class. It never drops silently: that needs `--lower-risk "<why>"` and stays in the history of the plan.

**Independent reviews are your decision.** The studio never starts another Claude session. It writes a small packet and asks you. Without such a review the film is called "Review required" or "Creator reviewed", never "Independently reviewed".

## The job card
A card holds the objective, what to read and write, constraints, acceptance criteria, the command, what to do when it fails, and what the film will need before delivery. What a stage needs from the skills for narration, review, platform and sound stands in the card itself; the skill is only listed under `look_up`. Other skills are listed under `follow`.

`waits_for` says who has to act:

| `waits_for` | Meaning |
| --- | --- |
| `command` | the command in the card makes it and records it itself; no `--done` afterwards |
| `work` | Claude writes, draws or repairs something |
| `evidence` | a claim has no fitting source yet |
| `review` | the creator looks at the drawn film |
| `independent review` | somebody else has the packet |
| `user` | a question for you |
| `budget` | the limits are used up; you decide whether to go on |
| `nothing` | finished |

`already_done` lists the finished stages, those of a command apart from those of Claude. `studio next --done` for a stage that is already on record changes nothing and gives the next card; for a stage that a command has to make, it names that command. A problem in a card has the failed condition, the expected and the measured value, the scene and element, the smallest repair, and says when no new preview is needed.

Whether a skill was opened says nothing about the result, so it is not asked. The Director checks **outcomes** instead: narration, captions, soundtrack, effects, length and closing question that the plan promises, the creative plan, and the answers of the review.

Before anything is drawn, the card also names promises that nothing in the project keeps yet: an effect in the storyboard without a cue, a cue without a sound file, a technical film in which no scene plans its cause and effect.

**Without narration.** `--without narration` leaves out script and voice. The film then keeps the scene times that are written in `index.html`; music, effects, checks and reviews stay the same. If a film had a voice before, its files go to `production/unused-voice` and are not deleted.

**Creative plan.** Before anything is animated, one line each decides audience, hook, emotion, hierarchy, composition, expressions, light, camera, sound, continuity and ending, and for films with facts the scene in which the mechanism is seen happening. The program checks that the decisions exist and whether the light of a scene fits. Whether they are good is judged by whoever looks at the film.

## Budget
| Profile | Repair rounds | Full previews | Looks |
| --- | --- | --- | --- |
| `fast` | 1 | 2 | 2 |
| `standard` | 2 | 3 | 3 |
| `high` | 3 | 4 | 5 |

- A **full preview** is one drawing of the whole film before it is accepted. `--dev` renders count too. A preview that is still up to date is not drawn again and does not count. The final render of an accepted preview does not count.
- **Nothing is drawn while a problem can be measured.** The scenes are measured first. If something stops the film, the command lists it and ends; no preview is used up. `--draw-anyway` draws the draft all the same, and it counts.
- A **repair round** is a new try after one that was wanting: a finding that stops the film, whether measured before or after drawing, an open P0 or a rejection. So measuring first saves previews, and gives nobody more rounds. A change that you asked for is not a repair.
- A **look** is `studio look <project>`: a few poses of each scene on one or two sheets, before the first preview. It has its own small limit, because every sheet is read by Claude. Unchanged scenes are not photographed again. It is the creator's own look: it approves nothing and is never reported as a review.

When a limit is reached, no further preview is made (exit code 5). Everything stays as it is, the open problems are named, and nothing is approved. If you want to go on, `studio budget <project> --extend "<your words>"` allows one more round; `QA.md` shows it. A change to a finished film (`studio plan <project> --revise "…"`) starts a new budget.

These limits count renders and rounds. The studio cannot see how much of your Claude plan a production uses, so it says nothing about it.

## What the studio remembers
`production/events.jsonl` has one line per event: step, seconds, reused or not, numbers of findings, exit codes. No texts, prompts, paths or keys, and it is never sent anywhere. `studio events <project>` adds it up.

## Older projects
Projects without a plan keep working with all commands, and `studio next` reads their next job from the stage table. They have no budget. Nothing is converted by itself. `studio plan <project> --kind <K>` adds a plan; template, format and finished stages stay.

Reviews accepted by an earlier version stay accepted, but their text is checked again before a render or delivery.

## For developers
- All rules are in `config/director.json`: kinds, platforms, templates, capabilities with their components and substitutes, languages, risk classes, budgets, jobs. Skills and docs should not repeat them; a test checks that every name exists.
- `core/capabilities.py` reports what is there. "Installed" means recorded by the installer with the pinned version. A folder that somebody copied into the workspace is listed as found, never as usable.
- `core/director.py`: `resolve()` turns a request into a plan, `next_job()` reads the state. `core/events.py` is the log.
- How each stage is done is written once, in `.claude/skills/video/stages/`. The job card points to it.
- New kind of film: an entry under `kinds`, a skill, and a test in `tests/test_unit_director.py`.

The tests show that requests are routed correctly and that limits hold. They do not measure how good the films are that Claude makes with it.
