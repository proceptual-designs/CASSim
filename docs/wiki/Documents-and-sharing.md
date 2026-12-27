# Documents and sharing

This page covers Noether's documents: Problems and pages, moving between pages, saving, files and share links. The other apps save in the same way; their own pages say what they keep.

## Problems and pages

A **document** holds Problems; a Problem holds pages. Variables belong to a Problem, so a new Problem starts clean, and all the pages of a Problem share its variables. [[Noether]] says what each kind of page does.

- **Doc ▸ File ▸ New document** (Ctrl+N) opens on the **Add a page** list. The application you choose becomes page 1.1; closing the list leaves a blank Calculator page.
- Add a page with Ctrl+I (on the keypad: ctrl then **doc**), or **Doc ▸ Insert**.
- Add a Problem with Ctrl+Alt+I (on the keypad: shift then **doc**), or **Doc ▸ Insert ▸ Problem**. Choose the type of its first page from the list.
- Move between pages with Alt+Left and Alt+Right (Ctrl+Left and Ctrl+Right do the same when nothing is being typed), or click the page list.
- Delete the current page with **Doc ▸ Page layout ▸ Delete page**.

## Several applications on one page

A page can show up to four applications at once, such as a graph beside a Calculator. They share the Problem's variables, so a change in one shows in the others.

1. Choose **Doc ▸ Page layout ▸ Select layout**, then a layout. There are eight: one application; two side by side or one above the other; three in four arrangements; and four, two by two. What the page has keeps its place, and the new parts say **Press menu**.
2. Click or tap an empty part and choose its application from the list. (Or go to it with the keys and press **menu**.)

The part with the coloured border is the one in use: the keys and **Menu** are its. Click or tap another to use it, or press ctrl then **tab** on the keypad, which goes clockwise. On a computer, Ctrl+K marks the one in use, and Ctrl+K again goes to the next.

The rest of **Doc ▸ Page layout** changes the page:

| Item | What it does |
|---|---|
| Custom split | Moves the dividing lines: press the arrows, or drag anywhere on the page. + and − go through the layouts. Enter, or a tap, ends it |
| Select app | Marks the application in use, as Ctrl+K does. Backspace then takes it off the page, Ctrl+K goes to the next, and any other key carries on in it |
| Swap applications | Marks another application; Enter swaps it with the one in use. With three or four, the arrows choose which, or tap one |
| Delete application | Takes the one in use off the page, and the one beside it fills the space |
| Group | Puts the next page's applications beside this one's, on one page, if there are no more than four (Ctrl+4) |
| Ungroup | Gives each application a page of its own again (Ctrl+6) |

Undo takes a layout change back.

## The page sorter

The **page sorter** (Ctrl+Up, or click the problem.page number at the top left of the screen) shows the pages as tiles on the calculator's screen, a row per Problem, so the keypad still works.

- The arrow keys move the highlight: left and right through the pages, up and down between Problems.
- Enter or Esc opens the highlighted page, and Delete (or **del**) removes it.
- Tap a tile to highlight it and tap it again to open it.
- The buttons above the tiles move the page earlier or later, delete it, undo, redo and close the sorter.

Spreadsheet tiles show named columns; Data & Statistics tiles show the selected variables and plot type. Long previews are shortened to fit.

## Saving

CASSim **autosaves** what you are working on, so a reload or crash loses nothing. The autosave keeps your work in progress, not a named copy.

**Doc ▸ File ▸ Save** (Ctrl+S) keeps the document in this browser under a name. The first time, it asks for the name; **Save as…** saves under a new one. The name shows in the middle of the screen's title bar, with a `*` in front while there are changes you have not saved. **Doc ▸ File ▸ Open document** (Ctrl+O) lists your saved documents, newest first; the bin icon deletes one. New document and Open document ask before throwing away unsaved changes.

Saved documents live on this device and browser only, and clearing the site's data removes them. To keep a copy elsewhere, or move it to another computer, use **Doc ▸ File ▸ Export file…**: it downloads a `.cassim` file, named with a letter for its app: `homework.n.cassim` for Noether, `.c.cassim` for Cauchy and `.s.cassim` for Scientific. **Import file…** opens one again (and older `.cassim.json` files too) and recalculates every entry, so the answers match your current settings.

## Sharing

**Doc ▸ File ▸ Copy share link** puts the document in a web link. When someone opens the link, CASSim asks first, then replaces what is open with the shared document. Nothing is sent to a server: the document is part of the link itself. Very large documents are too long for a link, so export a file and send that instead.

Opening a shared link or file never runs anything by itself.

## Privacy

CASSim has no server, no account, no telemetry and no analytics.
