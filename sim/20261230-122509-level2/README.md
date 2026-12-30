# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book, with an optional `"tags"` list of words.
- `GET /books?tag=WORD`: the books with that tag, ignoring case.
- `GET /tags`: the tags in use, each with the number of books that have it.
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
- `tags`: list the tags, each with the number of books that have it.
- `add-book TITLE AUTHOR`: add a book. `--tag WORD` (repeatable) gives it a tag.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
