# skill-writer checklist - meta-context-watcher (2026-12-23, the due: field)

Decisions: d-20261223-d3bd0a2f

- [x] Step 0b: `show --kind rejected,removed --full` read (it lists nothing) and the live rules read;
      none is reversed and every anchor stands.
- [x] RED, opus and haiku, six questions (file a measurement gated until an instant, what brings it
      back, the hand-written line, a wait with no known end, "what next" before and after the
      instant, a second repeat): neither tier gave the item a time field. Opus on what brings it
      back: "NONE. The text names nothing that fires when the instant passes."
- [x] GREEN on the final text, same questions, both tiers: `due: 2027-03-04T09:30Z` in the call and
      in the line, no `due:` for the open-ended wait, not recommended before the instant,
      recommended after it, and 2027-04-06 for "after 2027-04-05". Every answer quotes the text.
- [x] GREEN against RED: no baseline result is missing. `open:` still states the instant and when it
      was written, `raised` is handled the same way.
- [x] Each mechanism sentence checked against the code (`hooks/open_work.py` `due_notice`,
      `_due_start`, `_require_due`, `add_item`; `hooks/session-start.py` `_due_line`;
      `hooks/mod_bridge.py` `_backlog_list`) and the accepted and refused values run. One sentence
      was wrong (seconds are accepted too) and is corrected.
- [x] Gaps closed: a class for a time-gated item, what a repeat does to the line, "after that day",
      that `due:` is moved by hand, that the template line can carry the field.
- [x] Gaps declined:
      - `due:` with a day only is local time while `open:` holds a UTC instant: the text says "local
        time", and an exact instant takes the UTC form.
      - the notice reaches a session only at its start or on `backlog_list`: the text says so, and
        nothing else is claimed.
      - `size` has no scale, `raised` when "found by you" gives no day, no git repository, the time
        of day: properties of the question or the probe's empty directory.
      - "next action must be the top-ranked open item" beside "neither deferred nor blocked": the
        first names its exception ("or the file must say why not").
- [x] Cases decided beyond the field itself: a due item stays at its rank, it is announced and not
      moved. The skill, the tool descriptions and the session-start line all say only that.
- [x] Width and fence check over the added lines printed nothing.
- [x] The version-history finder: no added line is a hit.
- [x] Size: about 20.6k tokens on invoke, over the limit at which a skill is split, before and after
      this edit. Splitting it is a change of its own.
