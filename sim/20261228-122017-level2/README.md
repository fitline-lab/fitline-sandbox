# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values: `q=TEXT` (title or author contains TEXT, ignoring case), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50, default `PAGE_SIZE`). Each book has `available`.
- `GET /authors`: the authors, by name ignoring case, with their number of books.
- `POST /books`: add a book.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available` (only books not lent). A lent book ends with ` (out)`.
- `search WORDS...`: find books whose title or author contains the words, or print `no books found`.
- `authors`: list the authors with their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
