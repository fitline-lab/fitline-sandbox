# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## Commands

Run `python3 -m shelf.cli <command>`. The commands:

- `books`: list the books.
- `members`: list the members.

## Tests

    python3 -m unittest discover -s tests -t .
