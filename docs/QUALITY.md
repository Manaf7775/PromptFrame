# Quality checks

What the studio checks before a film counts as finished, how to answer its findings, and what no program here can decide.

## The order
Claude gets these steps one by one from [the Production Director](DIRECTOR.md). By hand they are:

1. **Look.** `studio look <project>` photographs a few poses per scene (first frame, opening, named moments, middle, end) and measures the scenes. Seconds instead of a whole preview. Whether the picture tells the right thing is easiest to correct here.
2. **Preview.** `studio produce <project> --preview-only` measures the scenes, lists what the program found, and builds a fast draft when nothing stops it.
3. **Review of the preview.** `studio review <project> --preview`, look at every sheet, write `production/REVIEW.md`, then `studio stage <project> review done`.
4. **Final.** `studio produce <project>` renders to `exports/`. Without an accepted review of exactly this preview it stops with exit code 4 and says what is missing.
5. **Review of the final.** `studio review <project>`, then `studio stage <project> qa done` and `studio stage <project> delivered done`.

An approval belongs to one file and to the scenes, script, sources, specification and `meta.json` it was made from. It also belongs to the text of the review itself: when a verdict changes, a P0 is added, or the review or the independent review it rested on is edited or removed, the approval is gone and the stage is open again. `REVIEW.md` holds one record for the preview and one for the final, each starting with its `Video:` line, so adding the second one leaves the first one valid. After a small change the next review shows only the changed scenes and the cuts beside them; `--all` shows everything.

For trying things out: `studio produce <project> --dev`. Development, sample and test renders carry their purpose in the file name, go to `previews/` and cannot be delivered.

## Findings
| Level | Meaning |
| --- | --- |
| stop | fix it; no final render before that |
| judge | the program cannot decide; the reviewer writes one sentence about it |
| note | for the report only |

`production/QA.md` holds the whole report: findings, waivers, measurements, who reviewed, and what nobody verified. `studio qa <project>` writes it again, `--json` prints it for other programs.

Found by measuring: text covered by shapes, artwork behind text with weak contrast, text over text, text outside the picture or the safe area, leftover template text, scenes that differ from their specification, statements without fitting evidence, damaged or incomplete files, unexpected black, silence, length, size, frame rate, loudness and clipping, captions that do not fit the voice.

Each finding has an id that stays the same while the problem does, and says scene, element, time, expected and measured value, tolerance, what to do, and whether it takes a new render. `studio qa <project> --json` prints these fields.

## What a viewer can see
The film is photographed twice every half second, with and without its letters, and each object of the specification with and without that object. The difference is what can really be seen, whatever the style sheet says. More looks are taken around each cut, at caption lines that are shorter than the half second, and around a caption word that seems unreadable, at most 48.

| Measured | stop | judge |
| --- | --- | --- |
| caption words, each for itself and over time | below 3:1 for 0.4 s in a row, or 0.5 s together in one scene, or a word that is never readable | a shorter dip; only a note when the looks within 0.2 s before and after it are fine, as in a scene change |
| other text | below 2:1, also when it is one word of a line | below the WCAG value (3:1 for large text, 4.5:1 below about 37 px in a 1080 px wide film), or one word below 2:1 for a second |
| objects and arrows of the specification | in half of the moments less than 12% of it differs from what is behind it | in a third of the moments less than 35% |
| other arrows (`marker-end`, or "arrow" in the name) | - | the same limits |
| a thin line behind letters | - | 2 to 15% of the middle of a word, twice |
| something that grows and leaves its place | - | 1.6 times as large, and moved by more than its own size |
| planned light (`Light: s1 dark`) | - | mean luminance outside dark 0 to 0.25, dim 0.05 to 0.5, bright 0.35 to 1 |

3:1 and 4.5:1 are the contrast ratios of WCAG 2. The other numbers were set with two real films that had such mistakes and twelve that had not; they are experience, not a standard. An object counts as visible as soon as 0.15% of the picture shows it clearly.

An intended exception, such as a word that comes out of the fog, gets `data-visibility-exempt="<reason>"`. It is listed as a waiver. For captions and for objects of the specification it is critical.

**Not measured:** whether a picture is clear, beautiful, frightening or well composed, whether an empty area is meant, and most of what happens between two looks. A caption highlight that lasts less than half a second may be missed when no other word is affected. Letters with a gradient or a picture as fill are left out. The review asks about these things.

## Is it still the same file?
The studio records the SHA-256 of each preview and final when it makes them, and compares it before it uses, copies or reports the file. A film that was replaced, cut, damaged or removed is no longer the current one: its review, QA and delivery are open again, the state is "Blocked" ("Draft" when the file is gone), and `studio next` says which file it is. The changed file stays: a new export gets the next free name, a changed preview is kept as `..._preview_kept.mp4`. When the recorded file comes back, nothing is rendered again, but the approvals have to be given again.

The scenes and assets have a fingerprint of names, folders and contents. Moving a picture to another folder counts as a change; moving or copying the whole project does not. A linked folder counts with the files it leads to.

Projects of earlier versions have no such records. Every step is checked again once, and a preview or final without a checksum is made again. No file is deleted.

## Sources
`production/SOURCES.md` explains its own format. The column *Checked* keeps apart what is often mixed up:

| Checked | Meaning |
| --- | --- |
| `opened <date>` | somebody opened the page and read the passage |
| `supplied` | the user said so; not looked up |
| `abstract only`, `summary only` | somebody read a summary, not the document. The reviewer decides whether that is enough |
| `search only` | seen in search results. Does not count as checked |
| `calculation`, `file` | worked out, or read from a file of the project |

A row is a claim with its source, not a source of its own. The report counts both: how many claims, and on how many different documents they rest. Two addresses of one page (http or https, www, a mark within the page, tracking) and all spellings of a DOI are one document; whether two different addresses hold the same text cannot be seen. `delivery.json` lists each document with the claims that rest on it. "Opened" is the creator's own note and is reported as such. No rule asks for a certain number of sources.

The program compares words and numbers: it notices "always" where the source says "usually", an opposite statement, a figure that the source does not contain, and evidence that was rewritten after it was refused. It **cannot** tell whether a source is right, whether it was understood, or whether a sentence is true. Text shown on screen counts like spoken text.

Figures are compared with their units: 12 km agrees with 12,000 m and with about 7.5 miles, and does not agree with 12 m or 12 km/h. The program asks a reviewer instead of deciding when
- a unit is missing or has several meanings ("tons", "degrees"),
- the source gives the figure for something else than the sentence that fits best,
- the source uses the same words in another order ("A beats B", "B beats A"). Both can mean the same, so somebody has to read them.

The first and the last are often nothing but another way to say the same. The creator may settle them with a line that names the source, quotes its words and explains why both mean the same:

`Read both: s3 - https://example.org/page - "the words of the source" - both say that ...`

The line is checked for its source and quote, appears in the report and in the packet, and is not an independent review. Exchanged sides with nothing to explain it ("A beats B" where the source says "B beats A") count as a contradiction: the author cannot settle that.

| Basis of a finding | Without somebody independent |
| --- | --- |
| contradiction, unsupported figure or absolute word, missing evidence | no final film |
| ambiguous hint, or a lowered specification with its reason | a final file named `..._REVIEW-REQUIRED.mp4`, state "Review required" |
| settled by the creator | normal export; the state of a film with facts stays "Review required" |

`studio next` and the preview say which of these are open before the slow steps begin. When sentence and source share no word at all, for example because they are in different languages, the creator may confirm that they mean the same. What the program did not notice is **not** thereby supported.

Lines for special cases, all visible in the report: `Uncertain:`, `Checker is wrong:`, `Evidence changed:`, `Invented:` (fiction), `Screen, no claim:`.

## Scene specifications
A film that explains something needs `production/scene_specs.json`, written **before** the animation, from the sources. The studio then measures the real animation against it. Stories and adverts may have one.

```json
{"scenes": [{
  "id": "gears",
  "purpose": "Show that meshed gears turn in opposite directions",
  "meaning": "The small gear drives the large one, which turns half as fast the other way",
  "claims": ["s2"],
  "objects": {"small gear": "#g-small", "large gear": "#g-large"},
  "labels": [{"text": "driver", "selector": "#g-t1", "names": "small gear"}],
  "motion": [{"object": "small gear", "rotates": "clockwise", "by": 180}, {"opposite": ["small gear", "large gear"]}],
  "arrows": [{"selector": "#g-arc", "follows": "small gear", "around": "small gear"}],
  "positions": [{"object": "small gear", "left_of": "large gear", "at": 1.5}],
  "values": [{"ratio": ["large gear", "small gear"], "is": 2, "side": "height"}],
  "flows": [{"shown_by": "#g-push", "from": "small gear", "to": "large gear"}],
  "mechanism": {"initiates": "small gear", "affects": "large gear", "before": "both stand still", "after": "both turn, the large one more slowly", "source": "s2",
                "keep_visible": ["small gear", "large gear"], "by_eye": ["the teeth mesh"], "uncertain": ""}
}]}
```

| Part | Fields |
| --- | --- |
| `objects` | a name for each thing and its CSS selector |
| `labels` | `text`, `selector`, `names` (the object it belongs to), `at`, `leader` (selector of the line that joins them) |
| `motion` | `rotates` clockwise, counterclockwise or none, with `by` (degrees) and `tolerance`; `moves` up, down, left or right, with `by` (part of the picture height; at least 70% of it has to be reached); `opposite` two objects; `from`, `to` in seconds of the scene |
| `arrows` | `selector` of an SVG path; `follows` an object that turns; `direction`; `around` an object; `points` up, down, left or right |
| `positions` | `left_of`, `right_of`, `above`, `below`; `x`, `y`, `rotation` as `[from, to]`; `visible`; `at` a second, `start` or `end` |
| `values` | `ratio` of two objects, `is`, `side` width or height, `tolerance` |
| `flows` | the way of something that goes from one thing to another. `shown_by`: the selector of a drawn arrow (its head counts as its end), or an object that moves (`since`, `until` in seconds). `from`, `to`: where it starts and ends; `stops_at`: a barrier that it reaches and does not pass; `through`, `not_through`: lists of objects that it has to cross or must not touch |
| `mechanism` | cause and effect in this scene: `initiates`, `affects`, `before`, `after`, `source` (the segment whose evidence shows it). Optional: `keep_visible` (measured), `by_eye` (what no program can measure; the reviewer gets it as a question), `uncertain` |
| `no_checks` | why nothing in the scene can be measured; the reviewer then compares by eye |

A flow is measured against the real outlines of SVG shapes, and against boxes for other elements and for moving things. Draw a wall that an arrow must not touch as a shape of its own, not as one large shape behind everything. An arrow starts and ends "at" a thing when the gap is at most 3% of the picture height. In a technical film one scene needs a `mechanism`; other films may have one. The studio measures that an arrow goes from A through B to C. **That A really does this to C is a question for the sources**, and geometry never answers it.

When picture and specification differ, correct the picture. Change the specification only when the sources show that it is wrong.

`production/spec_history.json` keeps every version since the first measurement: before, after, what is demanded less, which measurement had failed, the reason, the evidence, and which reviews no longer count. Each change is one of these:

| Change | Result |
| --- | --- |
| stricter; the same words in another form; a label that is now simply the name of its object; another selector or name for the same thing | recorded, nothing to do |
| a check moved to a layer that is on screen at the same time, or to the scene that took over the claim | recorded; for a layer it is measured again at the old time |
| a label or name with words left out or added | the reviewer looks |
| other words ("wheel" for "rotor") | the reviewer decides; for facts somebody who did not make the film |
| another number, a lost "not" or "almost", the opposite word, another object or selector while the old one is still drawn | changed: demands less |
| a wider tolerance, a removed check, object or claim | demands less |

An unchanged name or selector never hides a changed meaning, and many small steps are compared with the first version. If a scene demands **less** than it did, the film waits for a reason in `scene_specs.json`:

`"changes": [{"scene": "gears", "why": "the source gives no angle, only the direction", "source": "s2"}]`

The recorded words of that source have to speak about what was lowered; any other source leaves the film stopped. For a scene that carries claims, or after a failed measurement, somebody who did not make the film also has to agree. Every change ends the approvals that rested on the old version.

Limits: only geometry is measured. A turn drawn by mirroring or by swapping pictures counts as "does not turn". Content of a canvas, a video or a 3D scene cannot be measured. A wrong specification passes, so somebody has to compare it with the sources.

## Sound effects
The storyboard decides, `meta.json` carries it out, and the template only fills silence.

| The line `Sound:` | Result |
| --- | --- |
| says nothing about effects | the template's `sfx_on_cuts`, reported as automatic |
| "effects none", "music and voice only" | no effect is mixed; a cue in `meta.json` is refused and reported |
| "no transition sounds" | nothing on scene changes; every other effect stays as planned |
| "no whooshes" | that sound is refused, also as a cue, unless a scene asks for it |
| "a whoosh on scene changes" | one per cut |
| names effects at events, for the film or in a scene | exactly the cues in `meta.json`; the template adds nothing |

A scene may differ from the film. The program turns the words into one record (`policy` in `sound_plan.json`): `film` is `none`, `explicit`, `automatic` or `open` (not said), `transitions` is `on`, `off` or `open`. It knows common wordings only; when in doubt use one from this table. `studio soundtrack` writes `production/sound_plan.json`: every cue with scene, event, time, sound, level and whether it is needed or `optional`, what became of it, and the list that the mixer really received. Findings: missing, moved, substituted (only by the `fallback` that the cue names), unintended, duplicated, contradicting. An effect that the storyboard names and no cue provides is a question for the reviewer, because words can be misread; it is settled by a cue, a cue with `"for"`, or a line in `sfx_left_out` with the reason. A sound that does not exist is never replaced by another one on its own.

This compares lists and times. Loudness and peaks are measured apart from it. Whether the sounds fit and the mix is good needs somebody who listens.

## Waivers
| Rule | How | 
| --- | --- |
| something may cross in front of text | `data-layout-allow-occlusion="<reason>"` on that one element |
| something is meant to be hard to see | `data-visibility-exempt="<reason>"` on that one element |
| a template phrase stays | `{"text": "...", "reason": "..."}` in `keep_text` of `meta.json` |
| intended silence or black | `"validation": {"allow_silence": [{"from": 12, "to": 16, "reason": "..."}]}` in `meta.json`, also `allow_black` |
| other severity | `"validation": {"black": "warn"}` for `black`, `silence`, `duration`, `captions`, `clipping`, `loudness` |

Each needs a reason and appears in the report. A waiver for a whole scene is refused. Hiding most of a text for half a second or longer is critical: an independent reviewer has to confirm it. Damage, wrong size, wrong frame rate and missing sound cannot be waived.

## What the film may be called
`studio status <project>` and `QA.md` give one honest word for the present state. It is worked out from the files each time.

| State | Meaning |
| --- | --- |
| Draft | no finished film of the current scenes yet |
| Technically validated | the file is sound; nobody has recorded a look at it |
| Creator reviewed | whoever made it has looked at it |
| Review required | usable for yourself. It explains or relies on facts, and nobody independent has checked it |
| Independently reviewed | somebody who did not make it has accepted exactly this film |
| Blocked | open problems, a failed validation, an open P0 or a rejection |

None of them means that a film is right, or that it is ready to be published. That stays your decision.

`QA.md` and `production/delivery.json` are written again after each review, at delivery and when `studio status` finds another state. They name the export with its SHA-256. When the film changes, both say that they are outdated until the next check. Measured loudness and somebody listening are two separate lines.

## Who reviewed
| Kind | Who |
| --- | --- |
| machine | the measurements above |
| creator | whoever made the film: `REVIEW.md` |
| independent | somebody who did not make it, another Claude session or a person: `INDEPENDENT_REVIEW.md` |
| human | an independent review signed as `Kind: human` |

Films that explain, or rely on facts from outside, are *higher risk* and need an independent review. `studio review <project> --packet` writes a small folder for it: script, evidence, specifications, measurements and a few frames, without the history of the production. The answer must name the packet. If nobody is available, `REVIEW.md` may say `No independent review: <why>`; the report then says that there was none. After a rejection, a contradiction or a critical waiver this is not enough.

An independent review uses more of your Claude plan. The studio cannot check who wrote a review file; it only reports what the file says.
