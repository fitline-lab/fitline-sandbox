# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values, which combine:
  `q=TEXT` (title or author contains TEXT, ignoring case), `sort=title` or
  `sort=author`, `available=yes` or `available=no`, `per_page=N` (1 to 50).
- `POST /books`: add a book.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `GET /authors`: the authors, with their number of books.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available`.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors with their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
