# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book, with an optional `"isbn"` and an optional `"tags"` list of words.
- `GET /tags`: each tag in use with the number of books that have it.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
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
- `tags`: list each tag in use with the number of books that have it.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book. Takes any number of `--tag WORD` options.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
