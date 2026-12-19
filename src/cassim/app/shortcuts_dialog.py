"""CASSim > Keyboard shortcuts…: one dialog for every app that has shortcuts (SDD-15 section
11): each shortcut's keys in bold beside what it does, a note under them, and Close."""

from collections.abc import Sequence

import flet as ft


def show_shortcuts(
    page: ft.Page, rows: Sequence[tuple[str, str]], note: str, width: float
) -> ft.AlertDialog:
    """Show the shortcuts `rows` (keys, what they do) with `note` under them."""
    lines = [
        ft.Row(
            [
                ft.Container(
                    ft.Text(keys, weight=ft.FontWeight.BOLD, size=13), width=min(170, width * 0.4)
                ),
                ft.Text(what, size=13, expand=True),
            ],
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        for keys, what in rows
    ]
    dialog = ft.AlertDialog(
        title=ft.Text("Keyboard shortcuts"),
        content=ft.Column(
            [*lines, ft.Text(note, size=12)],
            tight=True,
            spacing=4,
            scroll=ft.ScrollMode.AUTO,
            width=width,
        ),
        actions=[ft.TextButton("Close", on_click=lambda _: page.pop_dialog())],
    )
    page.show_dialog(dialog)
    return dialog
