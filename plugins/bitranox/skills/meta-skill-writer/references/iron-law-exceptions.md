# The two exceptions to the Iron Law

Reference page of `bitranox:meta-skill-writer`, read from its SKILL.md ("The Iron Law").
SKILL.md holds the procedure; this page holds the detail it points at.

**The first named exception, defined by a mechanical proof rather than by judgement: a SYNTAX-ONLY
FRONT-MATTER REPAIR.** A change that makes the front matter parse while altering nothing a reader
or the router sees is tested by a parser and the derived artifacts, not by a pressure scenario.
There is no behaviour to watch an agent get wrong, so a RED run has nothing to fail on - the RED
step exists to show what agents naturally do before there is teaching content, and a syntax repair
adds none.

It applies ONLY when all three hold, and the review artifact must state each one - three
conditions that were true but never written down do not count, because the artifact is
where the proof lives:

- a real parser REJECTS the front matter before the change and ACCEPTS it after;
- the derived trigger artifact regenerates BYTE-IDENTICAL, so no routing keyword moved;
- the diff touches the front matter only - no body line, no `name:`, no trigger added or removed.

Fail any one of the three and the Iron Law applies unchanged. The byte-identical regeneration IS
the test; "the change is obviously inert" is not, and neither is a unit test you wrote yourself.
Rewording a description to say something DIFFERENT is never this exception, however small the edit
looks - that changes what the router matches, which is behaviour.

**The second named exception: WHITESPACE-ONLY TABLE RE-PADDING, proven cell by cell.** A change
that only re-pads markdown tables - the output of a table formatter - renders the same table and
leaves the router's input untouched, so there is again nothing for a RED run to fail on. It
applies ONLY when all four hold:

- the line count is unchanged;
- every changed line is a table row on both sides - not in the front matter, a non-markdown code
  fence or an indented code block - with the same indentation and blockquote prefix;
- every cell is equal after stripping its surrounding whitespace, and every separator cell keeps
  its alignment colons;
- the result is canonical: the formatter's own check reports nothing left to change.

Where the repository's commit gate proves all four itself and then waives the review artifact,
that proof is the record; a gate that proves only some of them is not. Anywhere else the review
artifact states each one, under the same rule
as the first exception: conditions true but never written down do not count. A re-pad that also
fixes one word, a cell whose inner spacing changed, or a table inside a code fence is not this
exception, and neither is a re-pad that leaves the table still not canonical - the Iron Law
applies unchanged, to the whole change. To keep the exception for the re-pad, commit it on its
own and make the word fix a separate, ordinary edit.
