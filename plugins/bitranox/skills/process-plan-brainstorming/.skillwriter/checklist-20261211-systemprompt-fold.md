# Review: an item that decides the outcome is counted (systemprompt fold)

Change: the memory bullet's "keeps the first N plus a total" gains "and an item that must still
decide the outcome is counted, never dropped".

- Decisions: d-20261211-8dac0db0
- [x] Step 0b: rejected d-20261108-6638c093 (rule not placed in the Python skill) respected; the
      rule d-20261108-1c917d46 keeps its anchor.
- [x] RED test: `test_brainstorming_counts_an_item_that_decides_the_outcome` fails on 12.7.1.
- [x] RED probe (12.7.1 text, opus and haiku): with error 51 the only fatal one past a cap of
      50, both said the text does not say how to keep it.
- [x] GREEN probe (edited text, opus and haiku): both quoted the new clause.
- [x] Gap declined: whether the fatal item's text must also be stored (counting it is what lets
      it decide the outcome; storage is the design's choice under the byte limit).
- [x] On-invoke size ~2.7k before, ~2.8k after.
