# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `POST /books/reference`: make a book reference-only or lendable.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `add-member NAME`: add a member.
- `isbn NUMBER`: find a book by ISBN.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a reference book lendable.
- `references`: list the reference books.

## Tests

    python3 -m unittest discover -s tests -t .
