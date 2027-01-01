# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `POST /books/reference`: make a book reference-only or lendable.
- `GET /books?reference=yes|no`: list reference or lendable books.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.

## Tests

    python3 -m unittest discover -s tests -t .
