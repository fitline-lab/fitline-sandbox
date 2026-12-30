# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values, which combine:
  `q=TEXT` (title or author contains TEXT), `sort=title|author`,
  `available=yes|no`, `per_page=N` (1 to 50), `page=N`.
- `POST /books`: add a book.
- `GET /authors`: the authors and their book counts.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `--sort title|author` sorts them, `--available`
  lists only the books that are not lent. A lent book ends with ` (out)`.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their book counts.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
