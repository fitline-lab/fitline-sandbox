# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book, with optional `isbn` and `tags` (a list of words).
- `GET /books?tag=WORD`: the books with that tag.
- `GET /books?reference=yes|no`: only the reference books, or only the others.
- `GET /tags`: the tags in use, with how many books have each.
- `POST /books/reference`: mark or unmark a book as reference-only.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books [--tag WORD]`: list the books, or only those with the tag.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags in use and how many books have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.

## Tests

    python3 -m unittest discover -s tests -t .
