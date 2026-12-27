# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values: `q=TEXT` (title or author contains it), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50).
- `POST /books`: add a book.
- `GET /authors`: each author with the number of books.
- `POST /books/reference`: make a book reference-only or lendable.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent).
- `search WORDS...`: find books whose title or author contains the words.
- `authors`: list the authors and how many books each has.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `references`: list the reference books.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a reference book lendable.

## Tests

    python3 -m unittest discover -s tests -t .
