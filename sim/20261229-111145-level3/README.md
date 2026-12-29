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
- `GET /authors`: the authors, with the number of books of each.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books, with `--sort title|author` and `--available`.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
