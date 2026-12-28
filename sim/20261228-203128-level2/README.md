# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `GET /tags`: the tags in use, with how many books have each.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `books --tag WORD` lists only the books with that tag.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book. `--tag WORD` (repeatable) gives it a tag.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `tags`: list the tags and how many books have each.

## Tests

    python3 -m unittest discover -s tests -t .
