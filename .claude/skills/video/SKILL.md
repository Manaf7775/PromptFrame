---
name: video
description: "Make a complete video from a plain request, or continue one: the Production Director picks template, engine, skills, reviews and budget, then gives one job at a time until the MP4 is validated. Use for every request to create, change or continue a video."
---

# /video: from a request to a finished MP4

The Director (`studio plan`, `studio next`) decides the route and the order. You do the creative work, the research and the judging.

## 1. Plan
Turn the request into fields. Several kinds may apply: an educational podcast is `--kind podcast --kind educational`.

`studio plan <project> --prompt "<the user's words>" --kind <K> [--platform reels|tiktok|shorts|youtube|feed] [--format F] [--seconds N] [--lang de] [--style "…"] [--risk R] [--need N] [--without N] [--budget fast|standard|high]`

| Kind | For |
| --- | --- |
| `educational` | explains or teaches something real |
| `story`, `interactive` | fiction with characters; the audience votes |
| `podcast` | two hosts talk |
| `product` | advertisement, launch |
| `motion-graphics` | type, shapes, titles |
| `footage` | cut from recordings |
| `general` | none of these |

- Risk: `creative` for fiction, opinion or claims of the user about their product; `factual` when it states facts; `technical` for mechanisms, science, health, safety, money or law. The studio may raise it, never lower it.
- Needs beyond the usual ones: `diagrams`, `maths`, `images`, `product-3d`, `characters-3d`, `cutouts`, `footage-analysis`.
- Leave out what the user did not say; the defaults are vertical, English, captions, generated music, `standard`. State the choices in one line and go on. Ask only when the answer changes the film.
- `ASK` in the answer: put the question to the user, with the sizes it names. Then install, or repeat the command with the `--accept-fallback` it names. Never decide that yourself.
- `CONFLICT`: the request contradicts itself, or cannot be done here. Say so and offer the nearest thing that works.

## 2. Work through the jobs
`studio next <project>` prints one card. Read only the files it lists (`follow`, `read`; `look_up` only when the card is not enough), write what it names, check `accept`, run its `command`. After writing a creative stage: `studio next <project> --done <stage>` records it and prints the next card.

- Run each `studio` command alone, without `cd`, `&&` or pipes; anything else is refused by the permission rules, and repeating it does not help.
- `before_delivery` says early what the film will need, such as an independent review.
- `blocking` is a question for the user, or a limit. Stop there.
- `--done` is refused when the result does not exist or has open problems. Make the missing thing, never a stand-in.
- A stage that you leave out: `studio stage <project> <stage> skipped "<reason>"`. A stage that fails: `failed "<reason>"`, and tell the user.
- After an interruption, or in a new session, `studio next <project>` continues. `studio status` lists the projects.

## 3. Finished
Only when the card says `finished`. Report the film with the state it gives, and what nobody verified.

## Change an existing film
`studio plan <project> --revise "<what the user wants>"`, with new fields if they changed, then `studio next`. Projects from before the Director work without a plan; `studio plan <project>` with a kind adds one, and nothing else in the project changes.

If a tool is missing, tell the user its size and licence and ask before installing. Never upload or publish the result.
