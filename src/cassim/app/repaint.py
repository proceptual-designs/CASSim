"""Keeping one part of the screen's repaints to itself."""

import flet as ft


def repaint_boundary(content: ft.Control) -> ft.Screenshot:
    """`content` in a repaint boundary: when it changes, Flutter repaints it and not the rest of
    the screen, and when the rest changes, it is not repainted.

    Without one, every change repaints everything drawn with it: a graph being moved repainted
    the keypad's sixty keys on each frame, and a key press repainted the whole screen page
    (measured on a phone-sized page, 2026-11-29). Flet has no control named for this; its
    `Screenshot` control is exactly a repaint boundary round its content, and nothing is
    captured here.
    """
    return ft.Screenshot(content=content)
