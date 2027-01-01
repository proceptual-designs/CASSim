"""The Graph Editor's five sheets (ClassPad check 6 AV13): their tabs over the lines, and the
dialog that names one. The lines' numbers go on from sheet to sheet, and only the sheet in front
is drawn (`graph_table.GraphTable.front`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import flet as ft

from cassim.app.theme import readable
from cassim.device.wizard import Field
from cassim.devices.classpad import graph_table
from cassim.devices.classpad.ui.statistics_view import computer_dialog

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad.ui.app import ClassPadApp

TITLE = "Sheet name"


class GraphSheets:
    """The row of tabs. The one in front, tapped, asks for its name."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.control = ft.Row(spacing=0)

    def draw(self) -> None:
        host, theme = self.host, self.host.theme
        px = host.plan.px if host.device else host.cs
        self.control.visible = not host.linked
        self.control.controls = [
            self._tab(sheet, name, sheet == host.graph.sheet, px, theme.screen_text)
            for sheet, name in enumerate(host.graph.sheet_names)
        ]

    def _tab(
        self, sheet: int, name: str, front: bool, px: Callable[[float], float], colour: str
    ) -> ft.Control:
        theme = self.host.theme
        fill = theme.screen if front else theme.chip_edge
        text = ft.Text(
            name,
            size=px(11),
            color=readable(colour, fill, 7.0),
            weight=ft.FontWeight.W_600 if front else None,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            text_align=ft.TextAlign.CENTER,
        )
        tip = f"{name}: tap to name it" if front else name
        key = ft.Container(
            text,
            expand=True,
            height=px(20),
            alignment=ft.Alignment.CENTER,
            bgcolor=fill,
            border=ft.Border.all(1, theme.chip_edge),
            tooltip=tip,
            on_click=lambda _: self.tap(sheet),
            ink=True,
        )
        return ft.Semantics(content=key, button=True, selected=front, label=tip, expand=True)

    def tap(self, sheet: int) -> None:
        if sheet == self.host.graph.sheet:
            self.open_name()
        else:
            self.host.show_sheet(sheet)

    def open_name(self) -> object:
        """The dialog that names the sheet in front; an empty name puts its own back."""
        host, sheet = self.host, self.host.graph.sheet
        fields = (Field("name", "Name", host.graph.sheet_names[sheet]),)

        def check(entered: dict[str, str]) -> str | Callable[[], object]:
            return lambda: self.name(sheet, entered["name"])

        if host.device:
            return host.open_screen(TITLE, fields, check, elsewhere=lambda _: self.open_name())
        return computer_dialog(host, TITLE, fields, check)

    def name(self, sheet: int, name: str) -> None:
        kept = name.strip()[: graph_table.SHEET_NAME_LENGTH]
        self.host.graph.sheet_names[sheet] = kept or graph_table.SHEET_NAMES[sheet]
        self.host.refresh()
