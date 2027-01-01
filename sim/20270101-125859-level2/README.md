# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book. An optional `"tags"` list gives it tags, and an optional `"isbn"` gives it an ISBN.
- `GET /tags`: the tags in use, with how many books have each.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `books --tag WORD` lists only the books with that tag.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags, with how many books have each.
- `add-book TITLE AUTHOR [--tag WORD ...] [--isbn NUMBER]`: add a book. Each `--tag WORD` adds a tag.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
