# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book, with optional `tags` (a list of words).
- `GET /books?tag=WORD`: the books with that tag, ignoring case.
- `GET /tags`: the tags in use, with the number of books that have each.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books [--tag WORD]`: list the books, or only those with a tag.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags with the number of books that have each.
- `add-book TITLE AUTHOR [--tag WORD ...]`: add a book, with tags.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
