# Settings

Noether has two sets of settings: Document settings, which are saved with the document, and Handheld setup, which belongs to your device. This page also covers the spare engine, Turn with the phone, Appearance and About, which CASSim apps share.

## Document settings

**Doc ▸ Settings & status ▸ Document settings…**. These apply to every Problem in the document and are saved with it.

| Setting | What it controls |
|---|---|
| Angle | Radian, Degree or Gradian |
| Calculation mode | Auto, Exact or Approximate |
| Real or complex | Real, Rectangular or Polar |
| Display digits | Float, Float 1 to 12, or Fix 0 to 12 |
| Exponential format | Normal, Scientific or Engineering |
| Vector format | Rectangular, Cylindrical or Spherical: whether `[1,1]` is shown by its parts or as `[√2 ∠π/4]` |
| Base | Decimal, Hex or Binary: how whole-number results are shown. 255 is `0hFF` in hexadecimal and `0b11111111` in binary |
| Unit system | SI (metres and kilograms) or Eng/US (feet and pounds): the units a quantity such as `3_m` is shown in |
| Letter case | How letters are typed |
| Results as keyboard text | Show results with plain keyboard spellings |
| Join conditions with | Write `and` and `or` as words, or as ∧ and ∨ |
| Pseudocode and Python | On, or Off to stop functions in these languages running, as the handheld can't run them (see [[Noether]]) |

On the handheld, VCE Methods usually uses Radian, Auto, Real; Specialist uses Radian, Auto, Rectangular; and General Mathematics usually uses Degree, Approximate, Real. Set the document up first, as you would on the handheld, because these settings change how answers look.

In any Base, a number you type is decimal unless it starts with `0h` (hexadecimal) or `0b` (binary): zero, not the letter O. A negative number is shown as its 64-bit two's complement, so −1 in hexadecimal is `0h` followed by sixteen Fs. To convert one number and leave the setting alone, put `▶Base2`, `▶Base10` or `▶Base16` after it. `and`, `or`, `xor`, `nand`, `nor` and `not` work bit by bit on whole numbers, and `shift(` and `rotate(` move their bits.

## Handheld setup

**Doc ▸ Settings & status ▸ Handheld setup…**, or **CASSim ▸ Settings…**. These belong to your device, not the document.

| Setting | What it controls |
|---|---|
| Start in | The view CASSim opens in: By window size (Tablet on a larger screen, Handheld on a phone; the first choice), Handheld, Tablet or Computer ([[The views|The two views]]) |
| Maths size | How large the maths is drawn |
| Keypad letters | ABC or QWERTY |
| Centre key pointer | Joystick or Touchpad: how the round key in the middle of the arrows moves the pointer ([[Keys and shortcuts]]) |
| Drag graphs to change their functions | On (the default): on a Graphs page a drag on a curve, with a mouse, the keypad's pointer or a finger after a hold, moves or stretches it and rewrites its function. Off: a drag on a curve moves the plane; labels, points and text still move |
| Column headers and buttons (Computer view only) | Gives each column a header you can drag to move it, and makes the column arrows and resize buttons reachable with Tab. It changes nothing in Handheld or Tablet view |
| Spare engine | Near the bottom of the dialog, before Turn with the phone: see Spare engine below |

The dialog also has an **Appearance…** button, and ends with **Turn with the phone** (below).

## Turn with the phone

At the bottom of **CASSim ▸ Settings…** in every app, after Spare engine in Noether and Cauchy (Cauchy's Settings… has only these two). It is one choice for every CASSim app on this device, and it takes effect as soon as you press OK (Save in Pseudocode & Python, Apply in Scientific).

- **Off** (the default): on a phone, the installed app, and a tab you have made full screen, stay upright in Handheld view however you hold the phone.
- **On**: they turn with the phone, and Tablet view shows when the phone is on its side.

In an ordinary browser tab a phone always turns, whatever this says (Chrome does not let a page stop it), and Tablet view shows on its side. Tablets, Chromebooks and computers turn as they always have, and a foldable counts as a phone only when it is folded; there, and in the desktop app, the switch is greyed. iPhones and iPads always turn: Safari cannot keep a page upright.

## Spare engine

**CASSim ▸ Settings… ▸ Spare engine**, near the bottom of the dialog, just before Turn with the phone, in Noether and Cauchy. In the browser, calculations run in a separate engine so that **Cancel** can stop them at once. A spare engine is a second one, kept ready, so that the next calculation after Cancel starts at once; without it, the next calculation waits a few seconds while a new engine starts. The spare uses more memory, so:

| Choice | What it does |
|---|---|
| Automatic (the default) | Keeps a spare if the browser reports at least 6 GB of memory (Chrome, Edge and Android report it). If the browser does not say (Safari, Firefox), keeps one on a computer but not on a phone or tablet. The choice shows what it does on your device: *Automatic (on here)* or *Automatic (off here)* |
| On | Always keeps a spare |
| Off | Never keeps a spare: uses less memory, and Cancel's next calculation waits for a new engine |

The choice is shared by every CASSim app in this browser and takes effect as soon as you press OK. In the desktop app the engine runs inside the app, so the choice is greyed.

## Appearance

**CASSim ▸ Appearance…** chooses Dark, Light or High contrast. The choice is shared by Home and every CASSim app. You see a theme as soon as you choose it; **Save** keeps it and **Cancel** goes back.

**Text size**, under the theme, makes text larger or smaller, from 50% to 200%, in every CASSim app (up to 150% in the calculators: a larger size chosen in Pseudocode & Python shows as 150% in Noether, Cauchy and Scientific, and their slider stops at 150%): in Noether, what is on the calculator's screen and in the tutorials in Handheld and Tablet view (the screen and keypad stay the size that fits the window, so the screen shows less), and everything in Computer view (it was Noether's Zoom setting, and a zoom you had set there carries over); Computer view's work area in Cauchy (Handheld and Tablet already fill the window); the tutorials in Scientific; the code, console and trace table in Pseudocode & Python. You see the new size when you let go of the slider.

**Calculator screen** chooses how the calculators' screens look in Noether, Cauchy and Scientific. **Match the theme**, the default, draws them in the theme's colours: dark in Dark, white in Light and black in High contrast. **Like the calculator** keeps the light screen of the real calculator. Pseudocode & Python has no calculator screen, so the choice is greyed there.

Open **Customise colours** to change colours: tap a colour swatch to choose from the palette, or enter a six-digit `#RRGGBB` value. Each change shows in the app at once. Start with the **key colours** at the top (Background, Text, Accent, Error, Calculator screen, Screen text and Keys): the other colours are worked out from them and follow when they change, and text is kept easy to read. **Graph and plot colours** and **Every colour** are folded below them. Under each colour it says where it comes from, such as *From Accent*, or *Custom* for one you set yourself. A custom colour no longer follows the key colours; its ↺ button puts it back. **Show only custom colours** lists just the ones you have changed. In Pseudocode & Python, **Code colours** above it has just the code's colours: keywords, functions, numbers, strings, comments and operators. Edits are remembered separately for each preset on this device. **Reset preset** restores the selected preset's defaults; **Cancel** discards the edits made in that dialog. Custom colours can reduce contrast, so check that text and controls remain easy to see.

## About

**CASSim ▸ About CASSim…** shows which version this is (the released one, the testing beta, or a single-app copy), the disclaimer, privacy statement, licence, help link, third-party notices and version numbers.
