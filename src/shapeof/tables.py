"""Sortable tables (SPEC FR-4.6, FR-4.10): written in the data's order, which the first column's
aria-sort (or the one named) states; the page's script adds a button to each header that sorts by
that column, by click or keyboard, ties broken by the first column. Without the script the table
stays as written. A numeric column's cells carry their value in data-value (and the class num), so
sorting never parses what is shown. Cell contents are HTML the caller has already escaped."""


def sortable(css_class: str, columns: list[tuple[str, str]], rows: list[tuple[str | None, list]],
             sorted_by: tuple[int, str] = (0, "ascending"), empty: str = "None.") -> str:
    """columns: (label, "text" or "number"); rows: (row id or None, cells), each cell (html,
    value or None); sorted_by: the column the rows are already in order of, and the direction."""
    head = "".join(
        f'<th scope="col" data-type="{kind}"'
        + (f' aria-sort="{sorted_by[1]}"' if i == sorted_by[0] else "")
        + f">{label}</th>"
        for i, (label, kind) in enumerate(columns)
    )
    lines = []
    for row_id, cells in rows:
        tds = "".join(
            f'<td class="num" data-value="{value!r}">{html}</td>' if value is not None else f"<td>{html}</td>"
            for html, value in cells
        )
        lines.append(f'<tr id="{row_id}">{tds}</tr>' if row_id else f"<tr>{tds}</tr>")
    body = "\n".join(lines) if lines else f'<tr><td colspan="{len(columns)}">{empty}</td></tr>'
    return (f'<div class="table-wrap"><table class="{css_class} sortable">\n<thead><tr>{head}</tr></thead>\n'
            f"<tbody>\n{body}\n</tbody>\n</table></div>")
