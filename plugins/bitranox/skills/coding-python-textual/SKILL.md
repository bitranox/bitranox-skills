---
name: coding-python-textual
description: Use when building terminal or web UIs in Python with Textual - App, compose(), widgets (DataTable, Button, Input, Tree), reactive attributes, Textual CSS (TCSS) styling, screens, workers, events, or testing with Pilot.
---

# Textual Framework Documentation

Textual is a Python framework for building terminal and web UIs by [Textualize.io](https://www.textualize.io). See [index.md](index.md) for the landing page.

Tables and lists below map topics to markdown files; Styles, Events, API Reference and Examples
name their entries here and point at the index page that lists them with a description. Use the
Read tool to load referenced files identified as relevant for full details.
Start with the most specific section: Widgets for widget docs, Styles for CSS properties,
Events for event handlers, API Reference for module-level API, Examples for runnable code.
Documents are cross-referenced: each page has a "See also" section linking to related pages.
CSS type pages have "Used by" sections listing all style properties that accept that type.
API stubs link to their corresponding guide pages for in-depth explanations.
In the examples index (references/examples.md), entries marked (+tcss) have a companion .tcss
stylesheet.

---

## Names that behave the opposite way from how they read

Measured on textual 8.2.8. Three of these four cost a real defect in one session, and none of them
announces itself - the code runs, and the wrong behaviour looks like a styling or data problem
somewhere else. Check them before debugging outward.

| Name | What it reads as | What it actually does |
|---|---|---|
| `App.display` | "the thing my app displays" | `display` is `DOMNode`'s show/hide PROPERTY. Assigning a settings object, a renderable or any model to `self.display` does not set content - it sets visibility, and rendering breaks in a way that points nowhere near the assignment. Name your own attribute anything else. |
| `Widget.check_action()` | one boolean: may this action run | THREE-valued, and the two falsey answers differ: `False` HIDES the binding from the footer and the palette, `None` shows it GREYED OUT, `True` allows it. Returning `False` where you meant "visible but disabled" makes the key silently vanish from the UI. |
| `DataTable.add_column(width=N)` | a column that wraps or ellipsizes at N | A HARD CLIP at N with no ellipsis. `text-overflow` never reaches the cell either, because cells render through Rich rather than through the CSS box - so the usual fix is inert and the text simply disappears at the boundary. Truncate in your own cell text if you want a marker. |
| `DataTable.RowHighlighted` | "my table's row changed" | Fires for EVERY `DataTable` on screen, in composition order at mount, so a screen with two tables gets both handlers on startup before the user touches anything. Gate on `event.data_table` (or `event.control`) being the table you mean; an `if` on the row index will not do it. |

A green suite sees none of the four, so assert on rendered state, never on a handler having been
called. Read a binding back from `app.screen.active_bindings`, the map the Footer draws from: key ->
`ActiveBinding` with the fields `node`, `binding`, `enabled`, `tooltip`. A `check_action` that
returns `False` leaves the key out of that map, `None` keeps it with `enabled` false. The map
consults `check_action` each time it is read, but the Footer redraws when bindings are refreshed,
for example on a focus change, a screen push or pop, a `reactive(..., bindings=True)` change, or an
explicit `refresh_bindings()`. When the state `check_action` reads is a plain attribute, call
`refresh_bindings()` after changing it, or the footer keeps the old answer. With fixed `add_column`
widths that fit, the table's own horizontal scrollbar stays away too, because its `virtual_size` is
the sum of the column widths, so a clipped value has no scrollbar to hint at it.

And the one that works exactly as documented, recorded because it is the natural thing to distrust
once the four above have burned you: `overflow-x: auto` resolves to `virtual_size.width > width`,
so a fixed-width scroll strip gates its own scrollbar correctly with no length comparison in user
code. The bar costs one row while shown and none while hidden, so pin the strip's height to
reserve that row; assert on `show_horizontal_scrollbar`.

### Generated key bindings share one namespace with `BINDINGS`

When keys are generated per item (page N gets the digit `N` and `fN`), they and the hand-written
`BINDINGS` are two sources for ONE key namespace, and each looks complete on its own. Adding an
item grows the generated range into the hand range - a ninth page takes `f9`, which may already
be a hand-bound action - and nothing refuses it. Textual keeps a LIST of bindings per key
(`BindingsMap.key_to_bindings`), so a key bound twice in one `BINDINGS` is accepted without a
word, and a subclass's binding for a key silently replaces its base class's. The base `App`
already holds `ctrl+q` (priority) and `ctrl+c`, and the command palette takes `ctrl+p`
(`COMMAND_PALETTE_BINDING`). So when you add an item, list every key the app holds, generated
and hand-written, and check the new ones are free; and keep a test that fails on any key bound
twice, built from the app's OWN generator (a copy of its formula drifts), so the next item cannot
collide unseen. `Binding.make_bindings` splits a compound key like `"r,f10"` into two:

```python
from collections import Counter
from textual.binding import Binding

def test_no_key_bound_twice():
    # page_bindings is the app's own generator; MyApp and PAGES are yours
    hand = [b for cls in MyApp.__mro__ for b in vars(cls).get("BINDINGS", [])]  # App included
    bindings = [*hand, *page_bindings(PAGES)]
    keys = [b.key for b in Binding.make_bindings(bindings)] + [MyApp.COMMAND_PALETTE_BINDING]
    overrides = set()  # keys a subclass rebinds ON PURPOSE, e.g. {"ctrl+c"}
    twice = sorted(k for k, n in Counter(keys).items() if n > 1 and k not in overrides)
    assert not twice, f"bound twice: {twice}"
```

Walking `__mro__` catches a key held by an intermediate base class, which `App.BINDINGS` plus
`MyApp.BINDINGS` misses. A screen or widget that is focused while the generated keys are live
adds its own `BINDINGS` to the same namespace: add those classes' bindings the same way. Measured
on textual 8.2.8: with a hand binding `"r,f9"` and nine generated pages the test fails
`bound twice: ['f9']`, and with eight pages it passes.

### A mixin that supplies App behaviour: type it against `App`, never reuse `App`'s names

A mixin that adds methods to an `App` (often because the `App` subclass is built in a factory that
imports Textual lazily) calls `self.notify`, `self.query_one`, `self.exit` - and with `object` as
its base, pyright strict reports every one as an unknown attribute, so the usual reaction is a
per-file rule-off or an `exclude` that hides real errors too. Give it `App[None]` as its base under
`TYPE_CHECKING` only, so the module still imports without Textual at run time:

```python
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from textual.app import App

    _AppMixinBase = App[None]
else:
    _AppMixinBase = object


class StatusMixin(_AppMixinBase):
    def show_status(self, text: str) -> None:
        self.notify(text)  # checked against App.notify's real signature
```

Never name a mixin attribute after an `App` internal. `App` has private attributes that Textual
itself calls, and a mixin earlier in the MRO silently replaces them. Example: `App._log` is the
method Textual's logger writes through, and the logger returns before calling it unless devtools
is connected. A mixin's own `_log` helper therefore costs nothing until someone runs the app under
`textual console`, and then every `self.log(...)` raises. The typed base catches this too, which
is a second reason to use it. Measured (textual 8.2.8, pyright 1.1.414 strict): with an `object`
base, `self.notify(text)` reports *Cannot access attribute "notify"*; with the `TYPE_CHECKING` base
it type-checks and `self.notify(42, severity="loud")` reports both wrong arguments; assigning
`self._log: list[str] = []` reports *"_log" overrides method of same name in class "App" with
incompatible type "list[str]"*; at run time the mixin's base is `object` and `textual.app` is not
imported. A mixin defining `def _log(self, line)` became the app logger's write target
(`app._logger._log` was the mixin's method), and the call the logger makes once devtools is
connected raised `TypeError: ... takes 2 positional arguments but 5 were given`.

### `call_from_thread` refuses the app's own thread

`App.call_from_thread` raises `RuntimeError` (*The `call_from_thread` method must run in a
different thread from the app*) when it is called ON the app thread. So a callback that can fire
on either thread - a library hook fired inline from a handler and also from a worker thread, a
logging handler, a progress callback - cannot route everything through it. Record the app thread's id when
the app starts and branch on it:

```python
import threading

from textual.app import App


class Monitor(App[None]):
    def on_mount(self) -> None:
        self._app_thread_id = threading.get_ident()

    def on_library_event(self, event: str) -> None:  # the library calls this from any thread
        if threading.get_ident() == self._app_thread_id:
            self._show(event)
        else:
            self.call_from_thread(self._show, event)

    def _show(self, event: str) -> None:
        self.notify(event)
```

When the calling library swallows exceptions from its callbacks, the `RuntimeError` produces no
traceback at all: the events raised on the app thread are simply missing, and a test asserting the
history it observed pins the loss as expected behaviour. Test the callback from BOTH threads.
Measured (textual 8.2.8): `call_from_thread` from `on_mount` raised the error above; from a
`threading.Thread` it returned the callable's result.

### A scroll, a refit and a picture that come out differently than asked

Measured on textual 8.2.8.

- `scroll_to(..., animate=False)` still waits for the next refresh: `scroll_y` read right after it
  is the old value, and a rewind beside a text update can paint one frame of the new text still
  scrolled. Pass `immediate=True` (also on `scroll_home` and `scroll_end`) to apply it at once.
- A disabled `OptionList` option draws at 38% alpha (`$text-disabled`), so a header row made
  `disabled=True` to keep the cursor off it is dimmed too. Style `option-list--option` and
  `option-list--option-disabled` alike when it must not be.
- `App.export_screenshot()` and `save_screenshot()` lay the SVG out at a fixed 20px font: every x
  position is computed from it, so editing `font-size` or the font family in the file misplaces the
  text. Scale the whole picture instead.
- A test that calls `pilot.resize_terminal(...)` and one `pilot.pause()` can read a view that refits
  in its resize handler at the OLD width, on a slow machine only. Have the view expose the width it
  was last fitted to and pause in a bounded loop until it equals the widget's `size.width` (already
  new after that one pause), failing with both numbers. To reproduce the race delay the refit with
  `set_timer(0.3, ...)`: `pause()` already drains `call_later`, so that one stays green.

### The vendored docs carry one local fix

`widgets/progress_bar.md` diverges from upstream by two lines, deliberately. Its reactive-attributes
table wrote the type as `` `float | None` `` with the pipe unescaped, so GFM split the cell there
and the DEFAULT column was consumed by the second half of the type - the table rendered with a
column's worth of content gone while still looking well formed. The pipes are now escaped and the
two Default cells restored to `None`, read off the installed library (textual 8.2.8) rather than
inferred, matching the `progress` row that was never broken.

Re-apply this if these files are ever re-synced from upstream. Every other vendored file is an
untouched mirror.

---

## Getting Started

| Page                                  | Description                                            |
|---------------------------------------|--------------------------------------------------------|
| [Getting Started](getting_started.md) | Installation and first steps with Textual              |
| [Tutorial](tutorial.md)               | Step-by-step tutorial building a stopwatch application |
| [FAQ](FAQ.md)                         | Frequently asked questions                             |
| [Help](help.md)                       | Getting help and reporting issues                      |
| [Roadmap](roadmap.md)                 | Project roadmap and planned features                   |
| [Linux Console](linux-console.md)     | Notes on running Textual in the Linux console          |

---

## Guide

The Textual guide covers core concepts for building terminal applications. Each guide page links to related guides, widgets, styles, and events. See [guide/index.md](guide/index.md).

| Page                                        | Description                                                          |
|---------------------------------------------|----------------------------------------------------------------------|
| [App Basics](guide/app.md)                  | Creating and running Textual applications                            |
| [Textual CSS](guide/CSS.md)                 | Styling with Textual CSS, the DOM, and selectors                     |
| [Actions](guide/actions.md)                 | Allow-listed functions with string syntax for links and key bindings |
| [Animation](guide/animation.md)             | Visual effects such as movement, blending, and fading                |
| [Command Palette](guide/command_palette.md) | Built-in command palette for quick access to app functionality       |
| [Content](guide/content.md)                 | Specifying and formatting widget content                             |
| [Themes](guide/design.md)                   | Built-in themes and creating custom themes                           |
| [Devtools](guide/devtools.md)               | Development tools for debugging Textual apps                         |
| [Events and Messages](guide/events.md)      | Event handling and the message system                                |
| [Input](guide/input.md)                     | Responding to key presses and mouse actions                          |
| [Layout](guide/layout.md)                   | Arranging widgets with vertical, horizontal, grid, and dock layouts  |
| [DOM Queries](guide/queries.md)             | Finding and updating widgets using CSS selectors in Python           |
| [Reactivity](guide/reactivity.md)           | Reactive attributes for simplified app state management              |
| [Screens](guide/screens.md)                 | Creating screens and switching between them                          |
| [Styles](guide/styles.md)                   | Applying styles to create user interfaces                            |
| [Testing](guide/testing.md)                 | Writing tests for Textual applications                               |
| [Widgets](guide/widgets.md)                 | Exploring widgets and creating custom widgets                        |
| [Workers](guide/workers.md)                 | Concurrency and the Worker API                                       |

---

## Widgets

Reference documentation for all built-in widgets. Each widget page includes a "See also" section linking to related widgets, events, and guide pages. See [widgets/index.md](widgets/index.md) or the [Widget Gallery](widget_gallery.md) for an overview.

| Page                                             | Description                                                                  |
|--------------------------------------------------|------------------------------------------------------------------------------|
| [Button](widgets/button.md)                      | A simple button with a variety of semantic styles                            |
| [Checkbox](widgets/checkbox.md)                  | A classic checkbox control                                                   |
| [Collapsible](widgets/collapsible.md)            | Content that may be toggled on and off by clicking a title                   |
| [ContentSwitcher](widgets/content_switcher.md)   | A widget for containing and switching display between multiple child widgets |
| [DataTable](widgets/data_table.md)               | A powerful data table with configurable cursors                              |
| [Digits](widgets/digits.md)                      | Display numbers in tall characters                                           |
| [DirectoryTree](widgets/directory_tree.md)       | A tree view of files and folders                                             |
| [Footer](widgets/footer.md)                      | A footer to display and interact with key bindings                           |
| [Header](widgets/header.md)                      | A header to display the app's title and subtitle                             |
| [Input](widgets/input.md)                        | A control to enter text                                                      |
| [Label](widgets/label.md)                        | A simple text label                                                          |
| [Link](widgets/link.md)                          | A clickable link that opens a URL                                            |
| [ListItem](widgets/list_item.md)                 | An item within a ListView                                                    |
| [ListView](widgets/list_view.md)                 | Display a list of items (items may be other widgets)                         |
| [LoadingIndicator](widgets/loading_indicator.md) | Display an animation while data is loading                                   |
| [Log](widgets/log.md)                            | Display and update lines of text (such as from a file)                       |
| [Markdown](widgets/markdown.md)                  | Display a Markdown document                                                  |
| [MarkdownViewer](widgets/markdown_viewer.md)     | Display and interact with a Markdown document with navigation                |
| [MaskedInput](widgets/masked_input.md)           | A control to enter input according to a template mask                        |
| [OptionList](widgets/option_list.md)             | Display a vertical list of options                                           |
| [Placeholder](widgets/placeholder.md)            | Display placeholder content while designing a UI                             |
| [Pretty](widgets/pretty.md)                      | Display a pretty-formatted Rich renderable                                   |
| [ProgressBar](widgets/progress_bar.md)           | A configurable progress bar with ETA and percentage complete                 |
| [RadioButton](widgets/radiobutton.md)            | A simple radio button                                                        |
| [RadioSet](widgets/radioset.md)                  | A collection of radio buttons that enforces uniqueness                       |
| [RichLog](widgets/rich_log.md)                   | Display and update text in a scrolling panel                                 |
| [Rule](widgets/rule.md)                          | A rule widget to separate content, similar to an HTML `<hr>` tag             |
| [Select](widgets/select.md)                      | Select from a number of possible options                                     |
| [SelectionList](widgets/selection_list.md)       | Select multiple values from a list of options                                |
| [Sparkline](widgets/sparkline.md)                | Display numerical data as a sparkline                                        |
| [Static](widgets/static.md)                      | Displays simple static content; typically used as a base class               |
| [Switch](widgets/switch.md)                      | An on/off control, inspired by toggle buttons                                |
| [TabbedContent](widgets/tabbed_content.md)       | A combination of Tabs and ContentSwitcher to navigate static content         |
| [Tabs](widgets/tabs.md)                          | A row of tabs you can select with the mouse or navigate with keys            |
| [TextArea](widgets/text_area.md)                 | A multi-line text area with syntax highlighting                              |
| [Toast](widgets/toast.md)                        | A notification message widget used by the built-in notify system             |
| [Tree](widgets/tree.md)                          | A tree control with expandable nodes                                         |

---

## Styles

CSS styles for customizing appearance and layout. Each style page links to related properties and CSS types. See [styles/index.md](styles/index.md).

Every property has its own page, named after the property in snake_case and placed in the
directory of the index that lists it (`text-overflow` is `styles/text_overflow.md`, `column-span`
is `styles/grid/column_span.md`); the index pages list them with a one-line description each.

The index pages, and the properties each one lists:

- [styles/index.md](styles/index.md): Align, Background, Background-tint, Border,
  Border-subtitle-align, Border-subtitle-background, Border-subtitle-color, Border-subtitle-style,
  Border-title-align, Border-title-background, Border-title-color, Border-title-style, Box-sizing,
  Color, Content-align, Display, Dock, Hatch, Height, Keyline, Layer, Layers, Layout, Margin,
  Max-height, Max-width, Min-height, Min-width, Offset, Opacity, Outline, Overflow, Padding,
  Pointer, Position, Scrollbar-gutter, Scrollbar-size, Scrollbar-visibility, Text-align,
  Text-opacity, Text-overflow, Text-style, Text-wrap, Tint, Visibility, Width
- [styles/grid/index.md](styles/grid/index.md): Grid layout: Column-span, Grid-columns, Grid-gutter,
  Grid-rows, Grid-size, Row-span
- [styles/links/index.md](styles/links/index.md): Link styling: Link-background,
  Link-background-hover, Link-color, Link-color-hover, Link-style, Link-style-hover
- [styles/scrollbar_colors/index.md](styles/scrollbar_colors/index.md): Scrollbar colors:
  Scrollbar-background, Scrollbar-background-active, Scrollbar-background-hover, Scrollbar-color,
  Scrollbar-color-active, Scrollbar-color-hover, Scrollbar-corner-color

---

## Events

Reference for all built-in events. Each event page links to complementary events, related widgets, and the events guide. See [events/index.md](events/index.md) or the [Events guide](guide/events.md).

Each event has its own page in `events/`, named in snake_case (`MouseScrollDown` is
`events/mouse_scroll_down.md`), listed with a one-line description in
[events/index.md](events/index.md): AppBlur, AppFocus, Blur, Click, DescendantBlur, DescendantFocus,
Enter, Focus, Hide, Key, Leave, Load, Mount, MouseCapture, MouseDown, MouseMove, MouseRelease,
MouseScrollDown, MouseScrollLeft, MouseScrollRight, MouseScrollUp, MouseUp, Paste, Print, Resize,
ScreenResume, ScreenSuspend, Show, Unmount.

---

## CSS Types

CSS types define the values that Textual CSS styles accept. Each type page includes a "Used by" section listing all style properties that accept it. See [css_types/index.md](css_types/index.md).

| Page                                    | Description                                                                                                                         |
|-----------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------|
| [<border>](css_types/border.md)         | Border style type  -  used by border, outline                                                                                       |
| [<color>](css_types/color.md)           | Color type  -  used by 23 style properties (background, color, tint, border colors, link colors, scrollbar colors)                  |
| [<hatch>](css_types/hatch.md)           | Hatch character type  -  used by hatch                                                                                              |
| [<horizontal>](css_types/horizontal.md) | Horizontal position  -  used by align, content-align, border-title-align, border-subtitle-align                                     |
| [<integer>](css_types/integer.md)       | Integer type  -  used by column-span, row-span, grid-size, grid-gutter, margin, padding, scrollbar-size                             |
| [<keyline>](css_types/keyline.md)       | Keyline style type  -  used by keyline                                                                                              |
| [<name>](css_types/name.md)             | Name identifier type  -  used by layer, layers                                                                                      |
| [<number>](css_types/number.md)         | Number type (int or decimal)  -  used by opacity, text-opacity                                                                      |
| [<overflow>](css_types/overflow.md)     | Overflow mode type  -  used by overflow                                                                                             |
| [<percentage>](css_types/percentage.md) | Percentage type  -  used by 22 style properties (color alphas, opacity, background, tint)                                           |
| [<pointer>](css_types/pointer.md)       | Mouse cursor shape type  -  used by pointer                                                                                         |
| [<position>](css_types/position.md)     | Offset application mode  -  used by position                                                                                        |
| [<scalar>](css_types/scalar.md)         | Length type (number + unit or auto)  -  used by width, height, min/max dimensions, margin, padding, offset, grid-columns, grid-rows |
| [<text-align>](css_types/text_align.md) | Text alignment type  -  used by text-align                                                                                          |
| [<text-style>](css_types/text_style.md) | Text style type  -  used by text-style, border-title-style, border-subtitle-style, link-style, link-style-hover                     |
| [<vertical>](css_types/vertical.md)     | Vertical position  -  used by align, content-align                                                                                  |

---

## API Reference

Module-level API reference. Each API stub links to its corresponding guide page for in-depth coverage. See [api/index.md](api/index.md).

One page per module in `api/` (`textual.worker_manager` is `api/worker_manager.md`), listed with a
one-line description in [api/index.md](api/index.md): textual.app, textual.await_complete,
textual.await_remove, textual.binding, textual.cache, textual.color, textual.command,
textual.compose, textual.constants, textual.containers, textual.content, textual.coordinate,
textual.dom, textual.errors, textual.events, textual.filter, textual.fuzzy, textual.geometry,
textual.getters, textual.highlight, textual.layout, textual.lazy, textual (logger), textual.logging,
textual.map_geometry, textual.markup, textual.message, textual.message_pump, textual.on,
textual.pilot, textual.css.query, textual.reactive, textual.renderables, textual.screen,
textual.scroll_view, textual.scrollbar, textual.signal, textual.strip, textual.style,
textual.suggester, textual.system_commands, textual.timer, textual.types, textual.validation,
textual.walk, textual.widget, textual.work, textual.worker, textual.worker_manager.

---

## How-To Guides

Practical articles covering various Textual topics. Each guide links to relevant reference pages and guide sections. See [how-to/index.md](how-to/index.md).

| Guide                                                  | Description                                                 |
|--------------------------------------------------------|-------------------------------------------------------------|
| [Center Things](how-to/center-things.md)               | Different ways to center widgets, text, and content         |
| [Design a Layout](how-to/design-a-layout.md)           | Tips for designing your application layout from scratch     |
| [Package with Hatch](how-to/package-with-hatch.md)     | How to package and publish a Textual app using Hatch        |
| [Render and Compose](how-to/render-and-compose.md)     | Understanding the difference between render() and compose() |
| [Style Inline Apps](how-to/style-inline-apps.md)       | Customizing the appearance of inline-mode apps              |
| [Work with Containers](how-to/work-with-containers.md) | Using container widgets to arrange layout                   |

---

## Examples

310 example programs (companion `.tcss` stylesheets folded in via the *(+tcss)* marker). Files marked *(+tcss)* have a companion `.tcss` stylesheet with the same base name.

The full index, one row per file with what it demonstrates, is
[references/examples.md](references/examples.md), grouped as: App, Events, Getting Started, Guide
(root), Guide: Actions, Guide: Animation, Guide: Command Palette, Guide: Compound Widgets, Guide:
Content, Guide: CSS, Guide: Input, Guide: Layout, Guide: Reactivity, Guide: Screens, Guide: Styles,
Guide: Testing, Guide: Widgets, Guide: Workers, How-To, Styles, Themes, Tutorial, Widgets.

---

## Reference

Cross-cutting reference material. See [reference/index.md](reference/index.md).
