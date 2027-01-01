# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `GET /tags`: the tags in use, with how many books have each. A book's tags are the optional `"tags"` list given to `POST /books`.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `books --tag WORD` lists only the books with that tag.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.
- `tags`: list the tags and how many books have each. `add-book` and `books` take `--tag WORD`.

## Tests

    python3 -m unittest discover -s tests -t .
